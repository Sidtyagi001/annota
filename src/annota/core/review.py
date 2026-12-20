"""Review & Diff helpers: shape IoU matching, agreement score, and QC sampling (Qt-free)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from annota.core.geometry import polygon_iou
from annota.core.models import AnnotationDoc, ImageEntry


@dataclass
class DiffResult:
    matched: list[tuple[str, str, float]]  # (label_a, label_b, iou)
    only_a: int
    only_b: int
    mean_iou: float
    agreement_score: float  # 0..1


def compare_docs(doc_a: AnnotationDoc, doc_b: AnnotationDoc, iou_threshold: float = 0.5) -> DiffResult:
    """Compare two annotators' docs (or annotator vs ground truth) using greedy IoU matching."""
    used_b: set[int] = set()
    matched: list[tuple[str, str, float]] = []
    for sa in doc_a.shapes:
        best_j = -1
        best_iou = 0.0
        for j, sb in enumerate(doc_b.shapes):
            if j in used_b:
                continue
            iou = polygon_iou(sa, sb)
            if iou > best_iou:
                best_iou = iou
                best_j = j
        if best_j >= 0 and best_iou >= iou_threshold:
            used_b.add(best_j)
            matched.append((sa.label, doc_b.shapes[best_j].label, best_iou))

    only_a = len(doc_a.shapes) - len(matched)
    only_b = len(doc_b.shapes) - len(used_b)
    label_agrees = sum(1 for la, lb, _ in matched if la == lb)
    total_union = len(matched) + only_a + only_b
    agreement = (label_agrees / total_union) if total_union > 0 else 1.0
    mean_iou = (sum(x[2] for x in matched) / len(matched)) if matched else 0.0
    return DiffResult(
        matched=matched,
        only_a=only_a,
        only_b=only_b,
        mean_iou=mean_iou,
        agreement_score=agreement,
    )


def wilson_ci(errors: int, total: int, z: float = 1.96) -> tuple[float, float, float]:
    """Return (error_rate, lower_ci, upper_ci) using Wilson score interval."""
    if total <= 0:
        return (0.0, 0.0, 0.0)
    p = errors / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (p, max(0.0, center - half), min(1.0, center + half))


def sample_for_qc(entries: list[ImageEntry], n: int = 20, seed: int = 42) -> list[ImageEntry]:
    """Pick a reproducible random sample for QC auditing."""
    if n >= len(entries):
        return list(entries)
    rng = random.Random(seed)
    return rng.sample(entries, n)


def qc_sample_verdict(errors: int, sample_size: int, max_error_rate: float = 0.05) -> dict:
    """Compute QC sampling verdict with 95% Wilson confidence interval."""
    rate, lo, hi = wilson_ci(errors, sample_size)
    verdict = "PASS" if hi <= max_error_rate else ("WARN" if rate <= max_error_rate else "FAIL")
    return {
        "sample_size": sample_size,
        "errors": errors,
        "error_rate": rate,
        "ci_low": lo,
        "ci_high": hi,
        "verdict": verdict,
    }
