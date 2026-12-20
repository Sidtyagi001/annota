"""Local SQLite dataset index at <dataset>/.annota/index.sqlite (Qt-free).

Fast scanning: opening a 5,000-image folder stays under ~3s because metadata is
cached and thumbnails are generated lazily on demand.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

from annota.core.formats.detect import list_images
from annota.core.models import (
    AttributeDef,
    ImageEntry,
    ImageStatus,
    LabelDef,
    ProjectConfig,
)


class DatasetIndex:
    """SQLite-backed index for a single dataset folder."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.annota_dir = self.root / ".annota"
        self.annota_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.annota_dir / "index.sqlite"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS images (
                    rel_path TEXT PRIMARY KEY,
                    width INTEGER DEFAULT 0,
                    height INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'todo',
                    shape_count INTEGER DEFAULT 0,
                    labels_json TEXT DEFAULT '[]',
                    split TEXT DEFAULT '',
                    mtime REAL DEFAULT 0,
                    file_size INTEGER DEFAULT 0,
                    has_json INTEGER DEFAULT 0,
                    error TEXT DEFAULT '',
                    updated_at REAL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_images_status ON images(status);
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rel_path TEXT NOT NULL,
                    shape_uid TEXT DEFAULT '',
                    verdict TEXT DEFAULT '',
                    comment TEXT DEFAULT '',
                    author TEXT DEFAULT '',
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS issues (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rel_path TEXT NOT NULL,
                    shape_uid TEXT DEFAULT '',
                    severity TEXT NOT NULL,
                    code TEXT NOT NULL,
                    message TEXT NOT NULL,
                    score REAL DEFAULT 0,
                    fixable INTEGER DEFAULT 0,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS saved_views (
                    name TEXT PRIMARY KEY,
                    query TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS label_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    label TEXT NOT NULL,
                    area_norm REAL,
                    aspect REAL,
                    cx_norm REAL,
                    cy_norm REAL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS shape_library (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    shape_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                """
            )

    def _infer_split(self, rel_path: str) -> str:
        parts = [p.lower() for p in Path(rel_path).parts]
        for s in ("train", "val", "valid", "validation", "test"):
            if s in parts:
                return "val" if s in ("valid", "validation") else s
        return ""

    def scan(self, read_json_stats: bool = True) -> list[ImageEntry]:
        """Scan folder on disk, sync into SQLite index, and return ImageEntry list."""
        disk_images = list_images(self.root)
        now = time.time()

        with self._connect() as conn:
            existing = {
                r["rel_path"]: dict(r)
                for r in conn.execute("SELECT * FROM images").fetchall()
            }

            entries: list[ImageEntry] = []
            seen: set[str] = set()
            upserts: list[tuple] = []

            for img_path in disk_images:
                rel = str(img_path.relative_to(self.root)).replace("\\", "/")
                seen.add(rel)
                try:
                    st = img_path.stat()
                    mtime = st.st_mtime
                    fsize = st.st_size
                except OSError:
                    mtime = 0.0
                    fsize = 0

                json_path = img_path.with_suffix(".json")
                has_json = 1 if json_path.exists() else 0
                prev = existing.get(rel)

                if prev and abs(prev["mtime"] - mtime) < 1e-4 and prev["has_json"] == has_json:
                    status_str = prev["status"]
                    shape_count = prev["shape_count"]
                    labels = json.loads(prev["labels_json"] or "[]")
                    width = prev["width"]
                    height = prev["height"]
                    split = prev["split"] or self._infer_split(rel)
                    err = prev["error"] or ""
                else:
                    status_str = prev["status"] if prev else ImageStatus.TODO.value
                    shape_count = 0
                    labels = []
                    width = prev["width"] if prev else 0
                    height = prev["height"] if prev else 0
                    split = self._infer_split(rel)
                    err = ""
                    if has_json and read_json_stats:
                        try:
                            data = json.loads(json_path.read_text(encoding="utf-8"))
                            shapes = data.get("shapes") or []
                            shape_count = len(shapes)
                            labels = sorted({str(s.get("label", "")) for s in shapes if s.get("label")})
                            width = int(data.get("imageWidth") or width or 0)
                            height = int(data.get("imageHeight") or height or 0)
                            if shape_count > 0 and status_str == ImageStatus.TODO.value:
                                status_str = ImageStatus.DONE.value
                        except Exception as exc:
                            err = f"Invalid JSON: {exc}"
                    upserts.append((
                        rel, width, height, status_str, shape_count,
                        json.dumps(labels), split, mtime, fsize, has_json, err, now
                    ))

                try:
                    status = ImageStatus(status_str)
                except ValueError:
                    status = ImageStatus.TODO

                entries.append(
                    ImageEntry(
                        rel_path=rel,
                        abs_path=img_path,
                        json_path=json_path if has_json else None,
                        width=width,
                        height=height,
                        status=status,
                        shape_count=shape_count,
                        labels=labels,
                        split=split,
                        mtime=mtime,
                        file_size=fsize,
                        error=err,
                    )
                )

            if upserts:
                conn.executemany(
                    """
                    INSERT INTO images (
                        rel_path, width, height, status, shape_count,
                        labels_json, split, mtime, file_size, has_json, error, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(rel_path) DO UPDATE SET
                        width=excluded.width,
                        height=excluded.height,
                        status=excluded.status,
                        shape_count=excluded.shape_count,
                        labels_json=excluded.labels_json,
                        split=excluded.split,
                        mtime=excluded.mtime,
                        file_size=excluded.file_size,
                        has_json=excluded.has_json,
                        error=excluded.error,
                        updated_at=excluded.updated_at
                    """,
                    upserts,
                )

            # Remove stale entries whose images disappeared
            stale = set(existing.keys()) - seen
            if stale:
                conn.executemany(
                    "DELETE FROM images WHERE rel_path = ?",
                    [(s,) for s in stale],
                )

        return entries

    def update_image_entry(
        self,
        rel_path: str,
        status: Optional[ImageStatus] = None,
        shape_count: Optional[int] = None,
        labels: Optional[list[str]] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        has_json: Optional[int] = None,
        error: str = "",
    ) -> None:
        rel_path = rel_path.replace("\\", "/")
        fields: list[str] = ["updated_at = ?", "error = ?"]
        vals: list[Any] = [time.time(), error]
        if status is not None:
            fields.append("status = ?")
            vals.append(status.value)
        if shape_count is not None:
            fields.append("shape_count = ?")
            vals.append(int(shape_count))
        if labels is not None:
            fields.append("labels_json = ?")
            vals.append(json.dumps(sorted(set(labels))))
        if width is not None:
            fields.append("width = ?")
            vals.append(int(width))
        if height is not None:
            fields.append("height = ?")
            vals.append(int(height))
        if has_json is not None:
            fields.append("has_json = ?")
            vals.append(int(has_json))
        vals.append(rel_path)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE images SET {', '.join(fields)} WHERE rel_path = ?", vals
            )

    def set_status(self, rel_path: str, status: ImageStatus) -> None:
        self.update_image_entry(rel_path, status=status)

    def summary_counts(self) -> dict[str, int]:
        counts = {"total": 0, "todo": 0, "done": 0, "flagged": 0, "rejected": 0, "shapes": 0}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*), COALESCE(SUM(shape_count), 0) FROM images GROUP BY status"
            ).fetchall()
        for r in rows:
            st, cnt, shp = r[0], int(r[1]), int(r[2])
            counts["total"] += cnt
            counts["shapes"] += shp
            if st in counts:
                counts[st] = cnt
        return counts

    def all_labels(self) -> list[str]:
        found: set[str] = set()
        with self._connect() as conn:
            for r in conn.execute("SELECT labels_json FROM images").fetchall():
                try:
                    for lb in json.loads(r[0] or "[]"):
                        if lb:
                            found.add(lb)
                except Exception:
                    pass
        return sorted(found)

    # --- Project config stored in .annota/project.json ---
    def save_project_config(self, cfg: ProjectConfig) -> None:
        cfg_path = self.annota_dir / "project.json"
        data = {
            "name": cfg.name,
            "annotator": cfg.annotator,
            "embed_image_data": cfg.embed_image_data,
            "image_flags": cfg.image_flags,
            "palette": cfg.palette,
            "labels": [
                {
                    "name": lb.name,
                    "color": lb.color,
                    "hotkey": lb.hotkey,
                    "parent": lb.parent,
                    "allowed_shapes": lb.allowed_shapes,
                    "min_count": lb.min_count,
                    "max_count": lb.max_count,
                    "attributes": [
                        {
                            "name": a.name,
                            "kind": a.kind,
                            "options": a.options,
                            "default": a.default,
                            "required": a.required,
                        }
                        for a in lb.attributes
                    ],
                }
                for lb in cfg.labels
            ],
        }
        cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load_project_config(self) -> ProjectConfig:
        cfg_path = self.annota_dir / "project.json"
        cfg = ProjectConfig(name=self.root.name, root_path=str(self.root))
        if not cfg_path.exists():
            # Seed labels from discovered annotations
            for lb in self.all_labels():
                cfg.ensure_label(lb)
            return cfg
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.name = data.get("name", self.root.name)
            cfg.annotator = data.get("annotator", "default")
            cfg.embed_image_data = bool(data.get("embed_image_data", False))
            cfg.image_flags = list(data.get("image_flags") or [])
            if data.get("palette"):
                cfg.palette = list(data["palette"])
            for ld in data.get("labels") or []:
                attrs = [
                    AttributeDef(
                        name=a.get("name", ""),
                        kind=a.get("kind", "text"),
                        options=list(a.get("options") or []),
                        default=a.get("default", ""),
                        required=bool(a.get("required", False)),
                    )
                    for a in (ld.get("attributes") or [])
                ]
                cfg.labels.append(
                    LabelDef(
                        name=ld.get("name", ""),
                        color=ld.get("color", "#3B82F6"),
                        hotkey=ld.get("hotkey", ""),
                        parent=ld.get("parent", ""),
                        allowed_shapes=list(ld.get("allowed_shapes") or []),
                        min_count=ld.get("min_count"),
                        max_count=ld.get("max_count"),
                        attributes=attrs,
                    )
                )
        except Exception:
            pass
        return cfg

    # --- Reviews & Comments ---
    def add_review(
        self, rel_path: str, verdict: str, comment: str = "", shape_uid: str = "", author: str = "default"
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO reviews(rel_path, shape_uid, verdict, comment, author, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (rel_path.replace("\\", "/"), shape_uid, verdict, comment, author, time.time()),
            )

    def get_reviews(self, rel_path: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reviews WHERE rel_path = ? ORDER BY created_at DESC",
                (rel_path.replace("\\", "/"),),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Saved Views ---
    def save_view(self, name: str, query: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO saved_views(name, query, created_at) VALUES (?, ?, ?)",
                (name, query, time.time()),
            )

    def list_views(self) -> list[dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name, query FROM saved_views ORDER BY name").fetchall()
        return [{"name": r["name"], "query": r["query"]} for r in rows]

    # --- Shape Library ---
    def save_shape_template(self, name: str, shape_dict: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO shape_library(name, shape_json, created_at) VALUES (?, ?, ?)",
                (name, json.dumps(shape_dict), time.time()),
            )

    def list_shape_templates(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name, shape_json FROM shape_library ORDER BY name").fetchall()
        out = []
        for r in rows:
            try:
                out.append({"name": r["name"], "shape": json.loads(r["shape_json"])})
            except Exception:
                pass
        return out

    # --- Meta ---
    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    def get_meta(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default
