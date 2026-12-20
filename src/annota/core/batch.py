"""Batch recipe engine: dry-run diff preview + undoable execution (Qt-free).

Supports recipe ops:
- rename_label: {from, to}
- delete_label: {label}
- filter_min_area: {min_area}
- strip_image_data: {}
- flatten_groups: {}
- fix_image_paths: {}
- scale_shapes: {factor}
- add_flag: {name, value}
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from annota.core.formats.detect import list_images
from annota.core.formats.labelme import read_labelme, write_labelme
from annota.core.safety import BackupStore


@dataclass
class BatchStep:
    op: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchResult:
    files_scanned: int = 0
    files_changed: int = 0
    shapes_modified: int = 0
    shapes_removed: int = 0
    dry_run: bool = True
    changes_preview: list[str] = field(default_factory=list)


def load_recipe_yaml(path: Path) -> list[BatchStep]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    steps_raw = data.get("steps") or []
    return [
        BatchStep(op=str(s["op"]), params={k: v for k, v in s.items() if k != "op"})
        for s in steps_raw
        if isinstance(s, dict) and "op" in s
    ]


def save_recipe_yaml(steps: list[BatchStep], path: Path) -> None:
    payload = {"steps": [{"op": s.op, **s.params} for s in steps]}
    Path(path).write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


def run_batch(
    folder: Path,
    steps: list[BatchStep],
    dry_run: bool = True,
    backup_store: Optional[BackupStore] = None,
) -> BatchResult:
    folder = Path(folder)
    res = BatchResult(dry_run=dry_run)
    images = list_images(folder)

    for img_path in images:
        jf = img_path.with_suffix(".json")
        if not jf.exists():
            continue
        res.files_scanned += 1
        try:
            doc = read_labelme(jf)
        except Exception:
            continue

        changed = False
        file_notes: list[str] = []

        for step in steps:
            op = step.op
            p = step.params
            if op == "rename_label":
                src = str(p.get("from", ""))
                dst = str(p.get("to", ""))
                cnt = 0
                for s in doc.shapes:
                    if s.label == src and src != dst:
                        s.label = dst
                        cnt += 1
                        changed = True
                if cnt:
                    res.shapes_modified += cnt
                    file_notes.append(f"rename {cnt}× '{src}'→'{dst}'")

            elif op == "delete_label":
                target = str(p.get("label", ""))
                before = len(doc.shapes)
                doc.shapes = [s for s in doc.shapes if s.label != target]
                removed = before - len(doc.shapes)
                if removed:
                    changed = True
                    res.shapes_removed += removed
                    file_notes.append(f"delete {removed}× '{target}'")

            elif op == "filter_min_area":
                min_a = float(p.get("min_area", 0))
                before = len(doc.shapes)
                doc.shapes = [
                    s for s in doc.shapes
                    if s.shape_type in ("line", "linestrip", "point") or s.area_approx() >= min_a
                ]
                removed = before - len(doc.shapes)
                if removed:
                    changed = True
                    res.shapes_removed += removed
                    file_notes.append(f"drop {removed} tiny shapes (<{min_a:.0f}px²)")

            elif op == "strip_image_data":
                if doc.image_data is not None:
                    doc.image_data = None
                    changed = True
                    file_notes.append("strip imageData")

            elif op == "flatten_groups":
                cnt = 0
                for s in doc.shapes:
                    if s.group_id is not None:
                        s.group_id = None
                        cnt += 1
                        changed = True
                if cnt:
                    file_notes.append(f"flatten {cnt} group_ids")

            elif op == "fix_image_paths":
                expected = img_path.name
                if doc.image_path != expected:
                    doc.image_path = expected
                    changed = True
                    file_notes.append(f"fix imagePath→{expected}")

            elif op == "scale_shapes":
                factor = float(p.get("factor", 1.0))
                if abs(factor - 1.0) > 1e-6:
                    for s in doc.shapes:
                        s.points = [[round(pt[0] * factor, 2), round(pt[1] * factor, 2)] for pt in s.points]
                        s.holes = [[[round(pt[0] * factor, 2), round(pt[1] * factor, 2)] for pt in h] for h in s.holes]
                    changed = True
                    res.shapes_modified += len(doc.shapes)
                    file_notes.append(f"scale ×{factor}")

            elif op == "add_flag":
                name = str(p.get("name", ""))
                val = p.get("value", True)
                if name and doc.flags.get(name) != val:
                    doc.flags[name] = val
                    changed = True
                    file_notes.append(f"flag {name}={val}")

        if changed:
            res.files_changed += 1
            rel = str(jf.relative_to(folder)).replace("\\", "/")
            res.changes_preview.append(f"{rel}: {', '.join(file_notes)}")
            if not dry_run:
                write_labelme(
                    doc,
                    jf,
                    backup_store=backup_store,
                    base_dir=folder,
                    check_external=False,
                    backup_reason="batch",
                )

    return res
