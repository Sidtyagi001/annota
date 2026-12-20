"""Safety primitives for ANNOTA:
- Atomic file writes (temp file in same dir + flush + fsync + os.replace)
- Compressed, content-addressed deduplicated backup store (SQLite + zlib)
- Safe trash folder (never hard-delete)
- External edit detection (mtime + SHA-256 hash)
- Crash log writer
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import tempfile
import time
import zlib
from pathlib import Path
from typing import Optional


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class ExternalModificationError(RuntimeError):
    """Raised when a file on disk was modified externally since it was loaded."""

    def __init__(self, path: Path, message: str = ""):
        self.path = path
        super().__init__(
            message or f"File was modified externally: {path}"
        )


class BackupStore:
    """Compressed, deduplicated backup DB stored at <dataset>/.annota/backups.sqlite."""

    def __init__(self, annota_dir: Path):
        self.annota_dir = annota_dir
        self.annota_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = annota_dir / "backups.sqlite"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS blobs (
                    hash TEXT PRIMARY KEY,
                    size_raw INTEGER NOT NULL,
                    size_comp INTEGER NOT NULL,
                    data BLOB NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rel_path TEXT NOT NULL,
                    blob_hash TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (blob_hash) REFERENCES blobs(hash)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_snap_path_time ON snapshots(rel_path, created_at DESC)"
            )

    def backup_bytes(self, rel_path: str, raw: bytes, reason: str = "overwrite") -> str:
        digest = sha256_bytes(raw)
        now = time.time()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM blobs WHERE hash = ?", (digest,)
            ).fetchone()
            if row is None:
                comp = zlib.compress(raw, level=6)
                conn.execute(
                    "INSERT INTO blobs(hash, size_raw, size_comp, data, created_at) VALUES (?, ?, ?, ?, ?)",
                    (digest, len(raw), len(comp), comp, now),
                )
            conn.execute(
                "INSERT INTO snapshots(rel_path, blob_hash, reason, created_at) VALUES (?, ?, ?, ?)",
                (rel_path, digest, reason, now),
            )
        return digest

    def backup_file(self, path: Path, base_dir: Optional[Path] = None, reason: str = "overwrite") -> Optional[str]:
        if not path.exists() or not path.is_file():
            return None
        raw = path.read_bytes()
        rel = str(path.relative_to(base_dir)) if base_dir and path.is_relative_to(base_dir) else str(path)
        rel = rel.replace("\\", "/")
        return self.backup_bytes(rel, raw, reason=reason)

    def list_snapshots(self, rel_path: Optional[str] = None, limit: int = 100) -> list[dict]:
        with self._connect() as conn:
            if rel_path is not None:
                rel_path = rel_path.replace("\\", "/")
                rows = conn.execute(
                    """
                    SELECT s.id, s.rel_path, s.blob_hash, s.reason, s.created_at, b.size_raw, b.size_comp
                    FROM snapshots s
                    JOIN blobs b ON b.hash = s.blob_hash
                    WHERE s.rel_path = ?
                    ORDER BY s.id DESC
                    LIMIT ?
                    """,
                    (rel_path, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT s.id, s.rel_path, s.blob_hash, s.reason, s.created_at, b.size_raw, b.size_comp
                    FROM snapshots s
                    JOIN blobs b ON b.hash = s.blob_hash
                    ORDER BY s.id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [
            {
                "id": r[0],
                "rel_path": r[1],
                "hash": r[2],
                "reason": r[3],
                "created_at": r[4],
                "size_raw": r[5],
                "size_comp": r[6],
            }
            for r in rows
        ]

    def get_snapshot_bytes(self, snapshot_id: int) -> Optional[bytes]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT b.data FROM snapshots s
                JOIN blobs b ON b.hash = s.blob_hash
                WHERE s.id = ?
                """,
                (snapshot_id,),
            ).fetchone()
        if row is None:
            return None
        return zlib.decompress(row[0])

    def stats(self) -> dict:
        with self._connect() as conn:
            blob_count, total_raw, total_comp = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(size_raw),0), COALESCE(SUM(size_comp),0) FROM blobs"
            ).fetchone()
            snap_count = conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
        return {
            "blobs": blob_count,
            "snapshots": snap_count,
            "raw_bytes": total_raw,
            "compressed_bytes": total_comp,
        }


def atomic_write_bytes(
    target: Path,
    data: bytes,
    backup_store: Optional[BackupStore] = None,
    base_dir: Optional[Path] = None,
    expected_hash: Optional[str] = None,
    backup_reason: str = "overwrite",
) -> str:
    """Safely write bytes to `target` using temp file + fsync + os.replace.

    - If `expected_hash` is provided and target exists with a different hash,
      raises ExternalModificationError instead of overwriting.
    - If `backup_store` is provided and target exists, stores original bytes first.
    Returns the SHA-256 hash of the newly written data.
    """
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        current_hash = sha256_file(target)
        if expected_hash is not None and current_hash != expected_hash:
            raise ExternalModificationError(target)
        if backup_store is not None:
            new_hash = sha256_bytes(data)
            if current_hash != new_hash:
                backup_store.backup_file(target, base_dir=base_dir, reason=backup_reason)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(tmp_path), str(target))
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    return sha256_bytes(data)


def atomic_write_text(
    target: Path,
    text: str,
    encoding: str = "utf-8",
    **kwargs,
) -> str:
    return atomic_write_bytes(target, text.encode(encoding), **kwargs)


def move_to_trash(path: Path, annota_dir: Path, base_dir: Optional[Path] = None) -> Path:
    """Move a file to <annota_dir>/trash/<timestamp>_<name> instead of deleting."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Cannot trash missing file: {path}")
    trash_dir = annota_dir / "trash"
    trash_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    dest = trash_dir / f"{ts}_{path.name}"
    counter = 1
    while dest.exists():
        dest = trash_dir / f"{ts}_{counter}_{path.name}"
        counter += 1
    shutil.move(str(path), str(dest))
    return dest


def write_crash_log(crash_dir: Path, traceback_text: str, extra_info: str = "") -> Path:
    """Write a timestamped crash log file and return its path."""
    crash_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    log_path = crash_dir / f"crash_{ts}.log"
    content = [
        f"ANNOTA Crash Report — {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 60,
    ]
    if extra_info:
        content.append(extra_info)
        content.append("-" * 60)
    content.append(traceback_text)
    log_path.write_text("\n".join(content), encoding="utf-8")
    return log_path
