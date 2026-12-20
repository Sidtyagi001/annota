"""Video / sequence helpers: linear keyframe interpolation & optional frame extraction (Qt-free)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from annota.core.models import Shape


def interpolate_shape(shape_a: Shape, shape_b: Shape, t: float) -> Optional[Shape]:
    """Linearly interpolate a shape between two keyframes (0.0 <= t <= 1.0)."""
    if len(shape_a.points) != len(shape_b.points) or not shape_a.points:
        return None
    t = max(0.0, min(1.0, float(t)))
    pts = [
        [
            round(pa[0] * (1.0 - t) + pb[0] * t, 2),
            round(pa[1] * (1.0 - t) + pb[1] * t, 2),
        ]
        for pa, pb in zip(shape_a.points, shape_b.points)
    ]
    out = shape_a.clone(new_id=True)
    out.points = pts
    return out


def extract_frames_cv2(video_path: Path, out_dir: Path, every_n: int = 10, max_frames: int = 200) -> list[Path]:
    """Extract frames from a video using optional opencv-python."""
    import cv2  # optional dependency

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    saved: list[Path] = []
    idx = 0
    while len(saved) < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % max(1, every_n) == 0:
            fp = out_dir / f"frame_{idx:06d}.jpg"
            cv2.imwrite(str(fp), frame)
            saved.append(fp)
        idx += 1
    cap.release()
    return saved
