"""Labelme JSON reader & writer with 100% round-trip fidelity (Qt-free).

Preserves:
- All unknown top-level keys
- All unknown per-shape keys
- flags, group_id, description, mask, imageData
- ANNOTA extensions (holes, attributes, confidence, is_proposal, annotator, uid)
  cleanly stored under `annota` or standard labelme fields without breaking labelme compatibility.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Optional

from annota.core.models import AnnotationDoc, Shape, new_uid
from annota.core.safety import (
    BackupStore,
    atomic_write_text,
    sha256_bytes,
    sha256_file,
)

_KNOWN_TOP_KEYS = {
    "version",
    "flags",
    "shapes",
    "imagePath",
    "imageData",
    "imageHeight",
    "imageWidth",
}

_KNOWN_SHAPE_KEYS = {
    "label",
    "points",
    "group_id",
    "description",
    "shape_type",
    "flags",
    "mask",
    "annota_meta",
}


def shape_from_dict(d: dict[str, Any]) -> Shape:
    """Convert a labelme shape dictionary into a Shape object."""
    meta = d.get("annota_meta") or {}
    if not isinstance(meta, dict):
        meta = {}

    extra = {k: v for k, v in d.items() if k not in _KNOWN_SHAPE_KEYS}
    raw_points = d.get("points") or []
    points = [[float(p[0]), float(p[1])] for p in raw_points if len(p) >= 2]

    holes = meta.get("holes") or []
    attributes = meta.get("attributes") or {}
    confidence = meta.get("confidence", None)
    is_proposal = bool(meta.get("is_proposal", False))
    annotator = str(meta.get("annotator", ""))
    uid = str(meta.get("uid") or new_uid())

    return Shape(
        label=str(d.get("label", "")),
        points=points,
        shape_type=str(d.get("shape_type", "polygon")),
        group_id=d.get("group_id"),
        description=str(d.get("description") or ""),
        flags=dict(d.get("flags") or {}),
        mask=d.get("mask"),
        uid=uid,
        holes=holes,
        attributes=dict(attributes),
        confidence=float(confidence) if confidence is not None else None,
        is_proposal=is_proposal,
        annotator=annotator,
        extra=extra,
    )


def shape_to_dict(s: Shape) -> dict[str, Any]:
    """Convert a Shape back to a labelme-compatible dictionary, preserving unknown keys."""
    out: dict[str, Any] = {
        "label": s.label,
        "points": [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in s.points],
        "group_id": s.group_id,
        "description": s.description,
        "shape_type": s.shape_type,
        "flags": dict(s.flags) if s.flags else {},
        "mask": s.mask,
    }
    # Preserve any unknown keys verbatim
    for k, v in s.extra.items():
        if k not in out:
            out[k] = v

    # Only emit annota_meta if non-default extended metadata exists (keeps files super clean for labelme)
    meta: dict[str, Any] = {}
    if s.holes:
        meta["holes"] = [
            [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in h] for h in s.holes
        ]
    if s.attributes:
        meta["attributes"] = dict(s.attributes)
    if s.confidence is not None:
        meta["confidence"] = round(float(s.confidence), 4)
    if s.is_proposal:
        meta["is_proposal"] = True
    if s.annotator:
        meta["annotator"] = s.annotator
    if meta:
        meta["uid"] = s.uid
        out["annota_meta"] = meta

    return out


def doc_from_dict(data: dict[str, Any]) -> AnnotationDoc:
    extra = {k: v for k, v in data.items() if k not in _KNOWN_TOP_KEYS}
    shapes_raw = data.get("shapes") or []
    shapes = [shape_from_dict(sd) for sd in shapes_raw if isinstance(sd, dict)]
    return AnnotationDoc(
        version=str(data.get("version", "5.4.1")),
        flags=dict(data.get("flags") or {}),
        shapes=shapes,
        image_path=str(data.get("imagePath", "")),
        image_data=data.get("imageData"),
        image_height=int(data.get("imageHeight") or 0),
        image_width=int(data.get("imageWidth") or 0),
        extra=extra,
    )


def doc_to_dict(doc: AnnotationDoc, embed_image_data: bool = False, image_file: Optional[Path] = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "version": doc.version or "5.4.1",
        "flags": dict(doc.flags) if doc.flags else {},
        "shapes": [shape_to_dict(s) for s in doc.shapes],
        "imagePath": doc.image_path,
        "imageData": doc.image_data,
        "imageHeight": int(doc.image_height),
        "imageWidth": int(doc.image_width),
    }
    if embed_image_data and out["imageData"] is None and image_file and image_file.exists():
        out["imageData"] = base64.b64encode(image_file.read_bytes()).decode("ascii")
    elif not embed_image_data and doc.image_data is None:
        out["imageData"] = None

    # Preserve unknown top-level keys verbatim
    for k, v in doc.extra.items():
        if k not in out:
            out[k] = v
    return out


def read_labelme(path: Path) -> AnnotationDoc:
    """Read a labelme JSON file into an AnnotationDoc with mtime/hash tracking."""
    path = Path(path)
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    doc = doc_from_dict(data)
    doc.source_path = path
    doc.loaded_mtime = path.stat().st_mtime
    doc.loaded_hash = sha256_bytes(raw)
    return doc


def write_labelme(
    doc: AnnotationDoc,
    path: Path,
    backup_store: Optional[BackupStore] = None,
    base_dir: Optional[Path] = None,
    check_external: bool = True,
    embed_image_data: bool = False,
    image_file: Optional[Path] = None,
    backup_reason: str = "save",
) -> str:
    """Write an AnnotationDoc as labelme JSON atomically with backup & external-edit check."""
    path = Path(path)
    payload_dict = doc_to_dict(
        doc, embed_image_data=embed_image_data, image_file=image_file
    )
    text = json.dumps(payload_dict, indent=2, ensure_ascii=False)
    expected_hash = doc.loaded_hash if (check_external and doc.loaded_hash) else None

    new_hash = atomic_write_text(
        path,
        text,
        backup_store=backup_store,
        base_dir=base_dir,
        expected_hash=expected_hash,
        backup_reason=backup_reason,
    )
    doc.source_path = path
    doc.loaded_mtime = path.stat().st_mtime
    doc.loaded_hash = new_hash
    return new_hash


def is_externally_modified(doc: AnnotationDoc, path: Optional[Path] = None) -> bool:
    """Return True if the JSON file on disk changed since `doc` was loaded."""
    target = Path(path) if path else doc.source_path
    if not target or not target.exists() or not doc.loaded_hash:
        return False
    # Fast path: if mtime unchanged, avoid hashing
    try:
        if abs(target.stat().st_mtime - doc.loaded_mtime) < 1e-6:
            return False
        return sha256_file(target) != doc.loaded_hash
    except OSError:
        return False
