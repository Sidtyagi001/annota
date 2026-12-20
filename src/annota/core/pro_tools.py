"""Ported workflow tools from AnnotationEditorPro (100% Qt-free, atomic-write safe).

Includes:
- IoU + padding shape matching
- Frame-to-frame batch ops: Copy to All/Upcoming, Delete Matching from All/Upcoming,
  Apply Label to All Matching, Restore to Deleted Frames
- Static Annotation Continuity Check (MISSING, GAPS, REVIEW)
- Frame-to-frame Data Quality / Motion Complexity Assessment
- Label allowlist validation (from .txt)
- Dataset organization: SEGREGATE (into Images/Jsons) and MERGE (back to parent)
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from annota.core.formats.labelme import read_labelme, write_labelme
from annota.core.models import ImageEntry, Shape
from annota.core.safety import BackupStore

MIN_MATCH_IOU = 0.40


def natural_sort_key(s: str) -> list:
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", s)]


def bbox_iou(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float]) -> float:
    x1 = max(b1[0], b2[0])
    y1 = max(b1[1], b2[1])
    x2 = min(b1[2], b2[2])
    y2 = min(b1[3], b2[3])
    iw = max(0.0, x2 - x1)
    ih = max(0.0, y2 - y1)
    inter = iw * ih
    a1 = max(0.0, b1[2] - b1[0]) * max(0.0, b1[3] - b1[1])
    a2 = max(0.0, b2[2] - b2[0]) * max(0.0, b2[3] - b2[1])
    union = a1 + a2 - inter
    return (inter / union) if union > 0.0 else 0.0


def shapes_match(a: Shape, b: Shape, pad: float = 10.0, same_label: bool = True) -> bool:
    """Return True if two shapes match within `pad` pixels per edge and IoU >= 0.40."""
    if same_label and a.label != b.label:
        return False
    if len(a.points) < 2 or len(b.points) < 2:
        return False
    r1 = a.bbox()
    r2 = b.bbox()
    close = all(abs(x - y) <= pad for x, y in zip(r1, r2))
    return close and bbox_iou(r1, r2) >= MIN_MATCH_IOU


def copy_shapes_to_entries(
    targets: list[ImageEntry],
    shapes_to_add: list[Shape],
    pad: float = 10.0,
    backup_store: Optional[BackupStore] = None,
    base_dir: Optional[Path] = None,
) -> tuple[int, list[str]]:
    """Copy `shapes_to_add` into target frames where no matching shape already exists."""
    updated = 0
    affected: list[str] = []
    for entry in targets:
        jf = entry.abs_path.with_suffix(".json")
        if not jf.exists():
            continue
        try:
            doc = read_labelme(jf)
        except Exception:
            continue
        changed = False
        for sh in shapes_to_add:
            if not any(shapes_match(sh, existing, pad) for existing in doc.shapes):
                doc.shapes.append(sh.clone(new_id=True))
                changed = True
        if changed:
            write_labelme(
                doc, jf, backup_store=backup_store, base_dir=base_dir,
                check_external=False, backup_reason="pro_copy_shapes",
            )
            updated += 1
            affected.append(entry.rel_path)
    return updated, affected


def delete_matching_from_entries(
    targets: list[ImageEntry],
    match_shapes: list[Shape],
    pad: float = 10.0,
    backup_store: Optional[BackupStore] = None,
    base_dir: Optional[Path] = None,
) -> tuple[int, list[str]]:
    """Delete shapes matching `match_shapes` across target frames. Returns (count, deleted_rel_paths)."""
    updated = 0
    deleted_from: list[str] = []
    for entry in targets:
        jf = entry.abs_path.with_suffix(".json")
        if not jf.exists():
            continue
        try:
            doc = read_labelme(jf)
        except Exception:
            continue
        kept = [s for s in doc.shapes if not any(shapes_match(t, s, pad) for t in match_shapes)]
        if len(kept) != len(doc.shapes):
            doc.shapes = kept
            write_labelme(
                doc, jf, backup_store=backup_store, base_dir=base_dir,
                check_external=False, backup_reason="pro_delete_matching",
            )
            updated += 1
            deleted_from.append(entry.rel_path)
    return updated, deleted_from


def apply_label_to_matching_entries(
    targets: list[ImageEntry],
    source_shape: Shape,
    old_label: str,
    new_label: str,
    pad: float = 10.0,
    backup_store: Optional[BackupStore] = None,
    base_dir: Optional[Path] = None,
) -> tuple[int, list[str]]:
    """Relabel shapes matching `source_shape` across target frames."""
    updated = 0
    affected: list[str] = []
    for entry in targets:
        jf = entry.abs_path.with_suffix(".json")
        if not jf.exists():
            continue
        try:
            doc = read_labelme(jf)
        except Exception:
            continue
        changed = False
        for s in doc.shapes:
            if s.label == new_label:
                continue
            exact = shapes_match(source_shape, s, 0.01, same_label=False)
            loose = (s.label == old_label) and shapes_match(source_shape, s, pad, same_label=False)
            if exact or loose:
                s.label = new_label
                changed = True
        if changed:
            write_labelme(
                doc, jf, backup_store=backup_store, base_dir=base_dir,
                check_external=False, backup_reason="pro_apply_label",
            )
            updated += 1
            affected.append(entry.rel_path)
    return updated, affected


@dataclass
class ContinuityReport:
    frames_checked: int = 0
    missing_all: dict[str, list[Shape]] = field(default_factory=dict)
    gaps: dict[str, list[Shape]] = field(default_factory=dict)
    review: list[str] = field(default_factory=list)


def check_continuity(
    entries: list[ImageEntry],
    targets: list[Shape],
    pad: float = 10.0,
) -> ContinuityReport:
    """Find frames missing static annotation(s), distinguishing internal gaps from edge misses."""
    rep = ContinuityReport(frames_checked=len(entries))
    if not targets:
        return rep

    present: list[list[int]] = [[] for _ in targets]
    missing: list[list[int]] = [[] for _ in targets]

    for i, entry in enumerate(entries):
        jf = entry.abs_path.with_suffix(".json")
        if not jf.exists():
            for n in range(len(targets)):
                missing[n].append(i)
            continue
        try:
            doc = read_labelme(jf)
            shapes = doc.shapes
        except Exception:
            rep.review.append(f"{entry.rel_path}: JSON could not be read")
            continue

        for n, t in enumerate(targets):
            if any(shapes_match(t, s, pad) for s in shapes):
                present[n].append(i)
                continue
            box = t.bbox()
            near = [s for s in shapes if len(s.points) >= 2 and bbox_iou(box, s.bbox()) >= MIN_MATCH_IOU]
            if any(s.label == t.label for s in near):
                present[n].append(i)
                rep.review.append(f"{entry.rel_path}: '{t.label}' is looser than padding ({pad:.0f}px)")
            elif near:
                rep.review.append(f"{entry.rel_path}: '{t.label}' area has label '{near[0].label}'")
            else:
                missing[n].append(i)

    for n, t in enumerate(targets):
        for i in missing[n]:
            rel = entries[i].rel_path
            rep.missing_all.setdefault(rel, []).append(t)
            if present[n] and min(present[n]) < i < max(present[n]):
                rep.gaps.setdefault(rel, []).append(t)

    return rep


# ---------------------------------------------------------------------------
# Data Quality / Frame-to-Frame Motion Complexity Assessment
# ---------------------------------------------------------------------------

def count_object_level_differences(obj1, obj2) -> int:
    changes = 0
    if isinstance(obj1, list) and isinstance(obj2, list):
        max_len = max(len(obj1), len(obj2))
        for i in range(max_len):
            if i < len(obj1) and i < len(obj2):
                if obj1[i] != obj2[i]:
                    changes += 1
            else:
                changes += 1
    elif isinstance(obj1, dict) and isinstance(obj2, dict):
        for key in set(obj1.keys()) | set(obj2.keys()):
            if key in obj1 and key in obj2:
                if obj1[key] != obj2[key]:
                    changes += 1
            else:
                changes += 1
    else:
        if obj1 != obj2:
            changes += 1
    return changes


def categorize_motion(changes: int, t_basic: int = 8, t_avg: int = 25) -> str:
    if changes <= t_basic:
        return "Basic"
    if changes <= t_avg:
        return "Average"
    return "Complex"


def determine_overall_remark(basic: int, average: int, complex_cnt: int) -> str:
    total = basic + average + complex_cnt
    if total == 0:
        return "No valid comparisons"
    if complex_cnt > basic and complex_cnt > average:
        return "Highly dynamic / Many objects moving"
    if average >= basic and average >= complex_cnt:
        return "Moderate motion / Several objects moving"
    if basic >= average and basic >= complex_cnt:
        return "Mostly static / Few objects moving"
    return "Mixed data"


def get_final_verdict(basic: int, average: int, complex_cnt: int, t_comp_thresh: float = 55.0) -> str:
    total = basic + average + complex_cnt
    if total == 0:
        return "UNKNOWN (No Data)"
    pct_complex = (complex_cnt / total) * 100.0
    pct_average = (average / total) * 100.0
    combined = pct_average + pct_complex
    ratio = t_comp_thresh / 55.0
    t_avg_lower = 45.0 * ratio
    if pct_complex >= t_comp_thresh:
        return f"COMPLEX (Complex is {pct_complex:.1f}% >= {t_comp_thresh:.1f}%)"
    if combined >= t_avg_lower:
        return f"AVERAGE (Avg+Comp combined is {combined:.1f}% >= {t_avg_lower:.1f}%)"
    return f"BASIC (Avg+Comp combined is {combined:.1f}% < {t_avg_lower:.1f}%)"


def run_motion_quality_report(
    entries: list[ImageEntry],
    t_basic: int = 8,
    t_avg: int = 25,
    t_comp_thresh: float = 55.0,
) -> dict:
    import json

    basic = average = complex_cnt = errors = 0
    prev_shapes = None
    for entry in entries:
        jf = entry.abs_path.with_suffix(".json")
        if not jf.exists():
            prev_shapes = None
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            cur_shapes = data.get("shapes", [])
            if prev_shapes is not None:
                diff = count_object_level_differences(prev_shapes, cur_shapes)
                cat = categorize_motion(diff, t_basic, t_avg)
                if cat == "Basic":
                    basic += 1
                elif cat == "Average":
                    average += 1
                else:
                    complex_cnt += 1
            prev_shapes = cur_shapes
        except Exception:
            errors += 1
            prev_shapes = None

    total = basic + average + complex_cnt
    return {
        "total_transitions": total,
        "errors": errors,
        "basic": basic,
        "average": average,
        "complex": complex_cnt,
        "remark": determine_overall_remark(basic, average, complex_cnt),
        "verdict": get_final_verdict(basic, average, complex_cnt, t_comp_thresh),
    }


# ---------------------------------------------------------------------------
# Validate Labels via TXT Allowlist
# ---------------------------------------------------------------------------

def validate_labels_allowlist(entries: list[ImageEntry], allowed: set[str]) -> list[str]:
    findings: list[str] = []
    for entry in entries:
        jf = entry.abs_path.with_suffix(".json")
        if not jf.exists():
            continue
        try:
            doc = read_labelme(jf)
            for s in doc.shapes:
                if s.label not in allowed:
                    findings.append(f"{entry.rel_path}: Invalid label '{s.label}'")
        except Exception as exc:
            findings.append(f"{entry.rel_path}: Read error ({exc})")
    return findings


# ---------------------------------------------------------------------------
# Dataset Organize: SEGREGATE / MERGE Images & Jsons folders
# ---------------------------------------------------------------------------

def segregate_dataset(root: Path) -> int:
    """Separate images and JSONs into 'Images/' and 'Jsons/' subfolders per directory."""
    image_exts = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".gif", ".webp"}
    target_folders = {"Images", "Jsons"}
    moved = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        dirnames[:] = [d for d in dirnames if d not in target_folders and not d.startswith(".")]
        files_to_move = [
            f for f in filenames
            if Path(f).suffix.lower() in image_exts or f.lower().endswith(".json")
        ]
        if not files_to_move:
            continue
        img_dir = Path(dirpath) / "Images"
        json_dir = Path(dirpath) / "Jsons"
        img_dir.mkdir(exist_ok=True)
        json_dir.mkdir(exist_ok=True)
        for fname in files_to_move:
            src = Path(dirpath) / fname
            dst = (json_dir / fname) if fname.lower().endswith(".json") else (img_dir / fname)
            try:
                shutil.move(str(src), str(dst))
                moved += 1
            except Exception:
                pass
    return moved


def merge_dataset_folders(root: Path) -> int:
    """Move files from Images/Jsons subfolders back up into their parent directory."""
    source_names = {"images", "jsons", "image", "json"}
    moved = 0
    for dirpath, _, filenames in os.walk(root, topdown=False):
        name = Path(dirpath).name.lower()
        if name not in source_names:
            continue
        parent = Path(dirpath).parent
        for fname in filenames:
            src = Path(dirpath) / fname
            dst = parent / fname
            if dst.exists():
                continue
            try:
                shutil.move(str(src), str(dst))
                moved += 1
            except Exception:
                pass
        try:
            if not any(Path(dirpath).iterdir()):
                Path(dirpath).rmdir()
        except OSError:
            pass
    return moved
