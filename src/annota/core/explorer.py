"""Data Explorer analytics: embeddings projection (PCA), stats, co-occurrence, coverage map (Qt-free)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from annota.core.formats.labelme import read_labelme
from annota.core.models import ImageEntry


@dataclass
class ExplorerStats:
    total_images: int = 0
    total_shapes: int = 0
    label_counts: dict[str, int] = field(default_factory=dict)
    co_occurrence: dict[str, dict[str, int]] = field(default_factory=dict)
    area_values: list[float] = field(default_factory=list)
    aspect_values: list[float] = field(default_factory=list)
    coverage_grid: list[list[float]] = field(default_factory=list)  # 8x8 normalized density
    points_2d: list[dict[str, Any]] = field(default_factory=list)  # {rel_path, x, y, primary_label}


def _color_hist_feature(img_path: Path) -> np.ndarray:
    """Fast offline image embedding using downsampled RGB color + spatial stats (no torch required)."""
    with Image.open(img_path) as im:
        rgb = im.convert("RGB").resize((24, 24), Image.Resampling.BILINEAR)
        arr = np.asarray(rgb, dtype=np.float32) / 255.0
    # 8-bin histogram per channel + quadrant means
    feats = []
    for c in range(3):
        h, _ = np.histogram(arr[:, :, c], bins=8, range=(0.0, 1.0))
        feats.extend((h / max(1, h.sum())).tolist())
    # Quadrant mean colors
    for r0, r1 in ((0, 12), (12, 24)):
        for c0, c1 in ((0, 12), (12, 24)):
            feats.extend(arr[r0:r1, c0:c1].mean(axis=(0, 1)).tolist())
    return np.asarray(feats, dtype=np.float32)


def _pca_2d(matrix: np.ndarray) -> np.ndarray:
    """Zero-dependency 2D PCA projection via SVD."""
    if matrix.shape[0] == 0:
        return np.zeros((0, 2), dtype=np.float32)
    if matrix.shape[0] == 1:
        return np.zeros((1, 2), dtype=np.float32)
    centered = matrix - matrix.mean(axis=0, keepdims=True)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    comps = vt[:2].T
    if comps.shape[1] < 2:
        comps = np.pad(comps, ((0, 0), (0, 2 - comps.shape[1])))
    proj = centered @ comps
    # Normalize into [-1, 1]
    max_abs = np.max(np.abs(proj), axis=0, keepdims=True)
    max_abs[max_abs < 1e-6] = 1.0
    return proj / max_abs


def compute_explorer_stats(entries: list[ImageEntry], max_embed: int = 300) -> ExplorerStats:
    label_counts: Counter[str] = Counter()
    co_occ: dict[str, Counter[str]] = defaultdict(Counter)
    areas: list[float] = []
    aspects: list[float] = []
    cov = np.zeros((8, 8), dtype=np.float32)
    total_shapes = 0

    embed_feats: list[np.ndarray] = []
    embed_meta: list[tuple[str, str]] = []

    for idx, entry in enumerate(entries):
        primary = "unlabeled"
        jf = entry.abs_path.with_suffix(".json")
        if jf.exists():
            try:
                doc = read_labelme(jf)
                iw = max(1.0, float(doc.image_width or entry.width or 1))
                ih = max(1.0, float(doc.image_height or entry.height or 1))
                present = sorted({s.label for s in doc.shapes if s.label})
                if present:
                    primary = present[0]
                for a in present:
                    for b in present:
                        co_occ[a][b] += 1
                for s in doc.shapes:
                    total_shapes += 1
                    label_counts[s.label] += 1
                    area = s.area_approx()
                    if area > 0:
                        areas.append(area)
                    xmin, ymin, xmax, ymax = s.bbox()
                    bw, bh = max(1.0, xmax - xmin), max(1.0, ymax - ymin)
                    aspects.append(bw / bh)
                    cx = max(0.0, min(0.999, ((xmin + xmax) / 2.0) / iw))
                    cy = max(0.0, min(0.999, ((ymin + ymax) / 2.0) / ih))
                    cov[int(cy * 8), int(cx * 8)] += 1.0
            except Exception:
                pass

        if idx < max_embed and entry.abs_path.exists():
            try:
                embed_feats.append(_color_hist_feature(entry.abs_path))
                embed_meta.append((entry.rel_path, primary))
            except Exception:
                pass

    points_2d: list[dict[str, Any]] = []
    if embed_feats:
        mat = np.vstack(embed_feats)
        proj = _pca_2d(mat)
        for (rel, prim), xy in zip(embed_meta, proj):
            points_2d.append({
                "rel_path": rel,
                "x": float(xy[0]),
                "y": float(xy[1]),
                "primary_label": prim,
            })

    if cov.max() > 0:
        cov = cov / cov.max()

    return ExplorerStats(
        total_images=len(entries),
        total_shapes=total_shapes,
        label_counts=dict(label_counts.most_common()),
        co_occurrence={k: dict(v) for k, v in co_occ.items()},
        area_values=areas,
        aspect_values=aspects,
        coverage_grid=cov.tolist(),
        points_2d=points_2d,
    )
