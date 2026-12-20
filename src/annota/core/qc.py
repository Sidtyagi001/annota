"""Automated Quality Control (QC) engine for ANNOTA (100% Qt-free).

Checks:
- Validation: broken JSON, missing image, out-of-bounds, <3 polygon points,
  self-intersecting polygons (auto-fixable), zero-area, tiny shapes
- Label hygiene: fuzzy near-duplicate typos (e.g. 'carr' vs 'car'), case mismatches,
  unknown labels vs project config
- Geometry conflicts: same-label duplicates (high IoU), aspect-ratio outliers
- Dataset health: unlabeled images, empty annotations, split leakage (exact SHA +
  perceptual dHash duplicates across train/val/test)
- Image quality: blur (Laplacian variance proxy), under/over-exposure, corrupt files
- Overall Dataset Health Score (0-100) + exportable HTML QC Report
"""

from __future__ import annotations

import difflib
import html
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from annota.core.formats.labelme import read_labelme
from annota.core.geometry import (
    fix_invalid_polygon,
    polygon_iou,
    polygon_is_valid,
)
from annota.core.models import ImageEntry, ProjectConfig
from annota.core.safety import sha256_file


@dataclass
class QCIssue:
    severity: str  # critical | high | medium | low
    code: str
    rel_path: str
    message: str
    shape_uid: str = ""
    fix_hint: str = ""
    fixable: bool = False
    score: float = 0.0  # higher = worse


@dataclass
class QCReport:
    health_score: int
    total_images: int
    labeled_images: int
    total_shapes: int
    label_counts: dict[str, int] = field(default_factory=dict)
    issues: list[QCIssue] = field(default_factory=list)
    typo_map: dict[str, str] = field(default_factory=dict)  # typo -> suggested canonical

    def counts_by_severity(self) -> dict[str, int]:
        c = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for it in self.issues:
            c[it.severity] = c.get(it.severity, 0) + 1
        return c


_SEV_SCORE = {"critical": 100.0, "high": 65.0, "medium": 35.0, "low": 15.0}
_SEV_PENALTY = {"critical": 8.0, "high": 3.5, "medium": 1.2, "low": 0.4}


def _dhash(img: Image.Image, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash (perceptual hash) for near-duplicate/leakage detection."""
    gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = diff.flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(b)
    return f"{val:016x}"


def _blur_score(img: Image.Image) -> float:
    """Approximate sharpness via discrete Laplacian variance (pure numpy, no cv2 required)."""
    gray = img.convert("L")
    if max(gray.size) > 480:
        gray.thumbnail((480, 480))
    arr = np.asarray(gray, dtype=np.float32)
    if arr.shape[0] < 4 or arr.shape[1] < 4:
        return 100.0
    lap = (
        arr[:-2, 1:-1]
        + arr[2:, 1:-1]
        + arr[1:-1, :-2]
        + arr[1:-1, 2:]
        - 4.0 * arr[1:-1, 1:-1]
    )
    return float(lap.var())


def run_qc(
    entries: list[ImageEntry],
    project_cfg: Optional[ProjectConfig] = None,
    tiny_area_px: float = 100.0,
    dup_iou_threshold: float = 0.85,
    blur_threshold: float = 35.0,
) -> QCReport:
    """Run all automated QC checks across `entries` and return a ranked QCReport."""
    issues: list[QCIssue] = []
    label_counts: Counter[str] = Counter()
    total_shapes = 0
    labeled_images = 0

    exact_hashes: dict[str, list[tuple[str, str]]] = defaultdict(list)  # hash -> [(rel_path, split)]
    phash_map: dict[str, list[tuple[str, str]]] = defaultdict(list)
    areas_by_label: dict[str, list[tuple[float, str, str]]] = defaultdict(list)

    known_labels = {lb.name for lb in project_cfg.labels} if project_cfg and project_cfg.labels else set()

    for entry in entries:
        # --- Image quality checks ---
        if not entry.abs_path.exists():
            issues.append(QCIssue("critical", "MISSING_IMAGE", entry.rel_path, "Image file is missing on disk", score=100))
            continue

        try:
            with Image.open(entry.abs_path) as im:
                iw, ih = im.size
                # Exposure check
                small = np.asarray(im.convert("L").resize((64, 64)), dtype=np.float32)
                mean_luma = float(small.mean())
                if mean_luma < 14.0:
                    issues.append(QCIssue("low", "DARK_IMAGE", entry.rel_path, f"Very dark image (mean luma {mean_luma:.1f})", score=14))
                elif mean_luma > 242.0:
                    issues.append(QCIssue("low", "OVEREXPOSED", entry.rel_path, f"Overexposed image (mean luma {mean_luma:.1f})", score=14))
                # Blur check
                sharp = _blur_score(im)
                if sharp < blur_threshold:
                    issues.append(QCIssue("medium", "BLURRY_IMAGE", entry.rel_path, f"Low sharpness score ({sharp:.1f} < {blur_threshold})", score=38))
                # Perceptual hash for leakage
                ph = _dhash(im)
                phash_map[ph].append((entry.rel_path, entry.split))
        except Exception as exc:
            issues.append(QCIssue("critical", "CORRUPT_IMAGE", entry.rel_path, f"Cannot open image: {exc}", score=100))
            continue

        try:
            eh = sha256_file(entry.abs_path)
            exact_hashes[eh].append((entry.rel_path, entry.split))
        except OSError:
            pass

        # --- Annotation checks ---
        json_path = entry.abs_path.with_suffix(".json")
        if not json_path.exists():
            issues.append(QCIssue("low", "UNLABELED_IMAGE", entry.rel_path, "No annotation file yet", score=12))
            continue

        try:
            doc = read_labelme(json_path)
        except Exception as exc:
            issues.append(QCIssue("critical", "BROKEN_JSON", entry.rel_path, f"Invalid JSON: {exc}", score=100))
            continue

        if not doc.shapes:
            issues.append(QCIssue("medium", "EMPTY_ANNOTATION", entry.rel_path, "JSON exists but contains 0 shapes", score=30))
            continue

        labeled_images += 1
        total_shapes += len(doc.shapes)

        for s in doc.shapes:
            label_counts[s.label] += 1
            if not s.label.strip():
                issues.append(QCIssue("high", "EMPTY_LABEL", entry.rel_path, "Shape has an empty label name", shape_uid=s.uid, score=68))
            elif known_labels and s.label not in known_labels:
                issues.append(QCIssue("medium", "UNKNOWN_LABEL", entry.rel_path, f"Label '{s.label}' is not in project config", shape_uid=s.uid, score=36))

            # Point count & validity
            if s.shape_type == "polygon":
                if len(s.points) < 3:
                    issues.append(QCIssue("high", "BAD_POLYGON", entry.rel_path, f"Polygon '{s.label}' has <3 points", shape_uid=s.uid, score=72))
                    continue
                ok, reason = polygon_is_valid(s)
                if not ok:
                    issues.append(QCIssue("high", "SELF_INTERSECT", entry.rel_path, f"Self-intersecting polygon '{s.label}': {reason}", shape_uid=s.uid, fix_hint="Auto-repair with buffer(0)", fixable=True, score=75))

            # Bounds check
            oob = any(p[0] < -1 or p[1] < -1 or p[0] > iw + 1 or p[1] > ih + 1 for p in s.points)
            if oob:
                issues.append(QCIssue("medium", "OUT_OF_BOUNDS", entry.rel_path, f"Shape '{s.label}' extends outside image bounds ({iw}×{ih})", shape_uid=s.uid, fix_hint="Clamp points inside image", fixable=True, score=40))

            # Tiny / zero area
            area = s.area_approx()
            if s.shape_type in ("polygon", "rectangle", "circle", "ellipse"):
                if area <= 0.1:
                    issues.append(QCIssue("high", "ZERO_AREA", entry.rel_path, f"Shape '{s.label}' has zero area", shape_uid=s.uid, fix_hint="Delete degenerate shape", fixable=True, score=70))
                elif area < tiny_area_px:
                    issues.append(QCIssue("medium", "TINY_SHAPE", entry.rel_path, f"Tiny '{s.label}' shape (area {area:.0f} px² < {tiny_area_px:.0f})", shape_uid=s.uid, fix_hint="Review or remove tiny box", fixable=True, score=42))
                areas_by_label[s.label].append((area, entry.rel_path, s.uid))

        # Same-label duplicate shapes (high IoU)
        for i in range(len(doc.shapes)):
            a = doc.shapes[i]
            if a.shape_type not in ("polygon", "rectangle", "circle", "ellipse"):
                continue
            for j in range(i + 1, len(doc.shapes)):
                b = doc.shapes[j]
                if a.label != b.label or b.shape_type not in ("polygon", "rectangle", "circle", "ellipse"):
                    continue
                iou = polygon_iou(a, b)
                if iou >= dup_iou_threshold:
                    issues.append(QCIssue(
                        "high",
                        "DUPLICATE_SHAPE",
                        entry.rel_path,
                        f"Duplicate '{a.label}' shapes overlap with IoU={iou:.2f}",
                        shape_uid=b.uid,
                        fix_hint="Merge or delete duplicate",
                        fixable=True,
                        score=65 + iou * 10,
                    ))

    # --- Label hygiene: fuzzy typo detection ---
    typo_map: dict[str, str] = {}
    sorted_labels = [lb for lb, _ in label_counts.most_common()]
    for i, rare in enumerate(sorted_labels):
        for canon in sorted_labels[:i]:
            if rare == canon:
                continue
            ratio = difflib.SequenceMatcher(None, rare.lower(), canon.lower()).ratio()
            if ratio >= 0.78 and label_counts[canon] >= label_counts[rare]:
                typo_map[rare] = canon
                issues.append(QCIssue(
                    "high",
                    "LABEL_TYPO",
                    "*dataset*",
                    f"Possible typo label '{rare}' ({label_counts[rare]}×) ≈ '{canon}' ({label_counts[canon]}×)",
                    fix_hint=f"Rename '{rare}' → '{canon}'",
                    fixable=True,
                    score=74,
                ))
                break

    # --- Split leakage (exact & perceptual duplicates across splits) ---
    for eh, items in exact_hashes.items():
        splits = {sp for _, sp in items if sp}
        if len(splits) > 1:
            paths = ", ".join(p for p, _ in items[:3])
            issues.append(QCIssue(
                "critical",
                "SPLIT_LEAKAGE_EXACT",
                items[0][0],
                f"Exact duplicate image leaks across splits {sorted(splits)}: {paths}",
                score=98,
            ))

    for ph, items in phash_map.items():
        splits = {sp for _, sp in items if sp}
        if len(splits) > 1:
            paths = ", ".join(p for p, _ in items[:3])
            issues.append(QCIssue(
                "high",
                "SPLIT_LEAKAGE_NEAR",
                items[0][0],
                f"Near-duplicate image leaks across splits {sorted(splits)}: {paths}",
                score=80,
            ))

    # --- Shape area outliers per class (z-score) ---
    for lb, recs in areas_by_label.items():
        if len(recs) < 5:
            continue
        vals = np.array([r[0] for r in recs], dtype=np.float64)
        mean, std = float(vals.mean()), float(vals.std())
        if std < 1e-3:
            continue
        for area, rel_p, uid in recs:
            z = abs(area - mean) / std
            if z > 3.0:
                issues.append(QCIssue(
                    "low",
                    "AREA_OUTLIER",
                    rel_p,
                    f"'{lb}' area {area:.0f} px² is an outlier (z={z:.1f})",
                    shape_uid=uid,
                    score=20 + min(20.0, z * 3),
                ))

    issues.sort(key=lambda x: (-x.score, x.rel_path))

    # Compute health score 0-100
    denom = max(1, len(entries))
    penalty = sum(_SEV_PENALTY.get(i.severity, 1.0) for i in issues) / (denom ** 0.45)
    health_score = int(max(0, min(100, round(100.0 - penalty))))

    return QCReport(
        health_score=health_score,
        total_images=len(entries),
        labeled_images=labeled_images,
        total_shapes=total_shapes,
        label_counts=dict(label_counts.most_common()),
        issues=issues,
        typo_map=typo_map,
    )


def export_qc_html(report: QCReport, out_path: Path, dataset_name: str = "Dataset") -> Path:
    """Export a clean, standalone HTML QC report."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sev_counts = report.counts_by_severity()
    color = "#10B981" if report.health_score >= 85 else ("#F59E0B" if report.health_score >= 60 else "#EF4444")

    rows = []
    for it in report.issues[:300]:
        badge_col = {"critical": "#EF4444", "high": "#F97316", "medium": "#F59E0B", "low": "#64748B"}.get(it.severity, "#64748B")
        rows.append(
            f"<tr><td><span class='badge' style='background:{badge_col}'>{html.escape(it.severity.upper())}</span></td>"
            f"<td><code>{html.escape(it.code)}</code></td>"
            f"<td>{html.escape(it.rel_path)}</td>"
            f"<td>{html.escape(it.message)}</td>"
            f"<td>{html.escape(it.fix_hint)}</td></tr>"
        )

    lb_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>"
        for k, v in report.label_counts.items()
    )

    doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>ANNOTA QC Report — {html.escape(dataset_name)}</title>
<style>
body {{ font-family: -apple-system, Segoe UI, sans-serif; background:#0D0F14; color:#F1F5F9; margin:0; padding:32px; }}
.card {{ background:#161A23; border:1px solid #262C3C; border-radius:12px; padding:20px; margin-bottom:20px; }}
h1 {{ margin:0 0 6px 0; font-size:26px; }}
.score {{ font-size:44px; font-weight:800; color:{color}; }}
.kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin:18px 0; }}
.kpi {{ background:#1D2230; border:1px solid #2E364A; border-radius:10px; padding:14px; }}
.kpi .lbl {{ font-size:11px; color:#94A3B8; letter-spacing:1px; }}
.kpi .val {{ font-size:24px; font-weight:700; margin-top:4px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #262C3C; }}
th {{ color:#94A3B8; font-size:11px; text-transform:uppercase; }}
.badge {{ color:#fff; padding:2px 8px; border-radius:10px; font-size:10px; font-weight:700; }}
code {{ color:#60A5FA; }}
</style></head><body>
<div class="card">
  <h1>ANNOTA QC Health Report</h1>
  <div style="color:#94A3B8">{html.escape(dataset_name)}</div>
  <div class="kpis">
    <div class="kpi"><div class="lbl">HEALTH SCORE</div><div class="val" style="color:{color}">{report.health_score}/100</div></div>
    <div class="kpi"><div class="lbl">IMAGES (LABELED)</div><div class="val">{report.total_images} ({report.labeled_images})</div></div>
    <div class="kpi"><div class="lbl">TOTAL SHAPES</div><div class="val">{report.total_shapes}</div></div>
    <div class="kpi"><div class="lbl">ISSUES FOUND</div><div class="val">{len(report.issues)}</div></div>
  </div>
  <div style="color:#94A3B8;font-size:12px">
    Critical: {sev_counts['critical']} &nbsp;•&nbsp; High: {sev_counts['high']} &nbsp;•&nbsp;
    Medium: {sev_counts['medium']} &nbsp;•&nbsp; Low: {sev_counts['low']}
  </div>
</div>
<div class="card">
  <h2 style="margin-top:0">Issues (Ranked Worst-First)</h2>
  <table><thead><tr><th>Severity</th><th>Code</th><th>File</th><th>Details</th><th>Suggested Fix</th></tr></thead>
  <tbody>{''.join(rows) or '<tr><td colspan="5">No issues detected!</td></tr>'}</tbody></table>
</div>
<div class="card">
  <h2 style="margin-top:0">Class Distribution</h2>
  <table><thead><tr><th>Label</th><th>Count</th></tr></thead><tbody>{lb_rows}</tbody></table>
</div>
</body></html>"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path
