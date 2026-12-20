"""Generate a rich synthetic computer-vision sample dataset for demoing ANNOTA.

Creates:
- Synthetic street/warehouse scene images (PNG) with crisp shapes
- Matching Labelme-compatible JSON files
- Intentionally seeded QC issues (a typo label 'carr', a tiny box, an overlapping pair)
  so QC Mode & Review Mode immediately shine on first launch!
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def _draw_scene(idx: int, rng: random.Random, w: int = 960, h: int = 600) -> tuple[Image.Image, list[dict]]:
    # Dark asphalt / studio gradient background
    bg_top = (34 + (idx * 7) % 30, 44 + (idx * 5) % 25, 62 + (idx * 11) % 30)
    bg_bot = (20, 24, 34)
    img = Image.new("RGB", (w, h), bg_top)
    draw = ImageDraw.Draw(img)

    # Subtle horizon + road lanes
    horizon = int(h * 0.38)
    for y in range(horizon, h):
        t = (y - horizon) / max(1, h - horizon)
        col = tuple(int(bg_top[c] * (1 - t) + bg_bot[c] * t) for c in range(3))
        draw.line([(0, y), (w, y)], fill=col)

    # Dashed lane lines
    for lx in range(0, w, 90):
        draw.rectangle([lx, int(h * 0.68), lx + 46, int(h * 0.695)], fill=(210, 200, 150))

    # Stylized buildings in background
    bx = 20
    while bx < w - 40:
        bw = rng.randint(60, 130)
        bh = rng.randint(90, 200)
        shade = rng.randint(45, 78)
        draw.rectangle([bx, horizon - bh, bx + bw, horizon], fill=(shade, shade + 6, shade + 18))
        # Windows
        for wy in range(horizon - bh + 16, horizon - 14, 24):
            for wx in range(bx + 12, bx + bw - 14, 20):
                if rng.random() > 0.35:
                    draw.rectangle([wx, wy, wx + 10, wy + 12], fill=(220, 200, 135))
        bx += bw + rng.randint(10, 28)

    shapes: list[dict] = []

    # 1-2 Cars (polygon)
    n_cars = rng.randint(1, 2)
    car_colors = [(59, 130, 246), (239, 68, 68), (16, 185, 129), (245, 158, 11), (139, 92, 246)]
    for ci in range(n_cars):
        cx = 160 + ci * 340 + rng.randint(-40, 40)
        cy = 370 + rng.randint(-30, 70)
        cw = rng.randint(145, 190)
        ch = rng.randint(68, 86)
        col = rng.choice(car_colors)
        poly = [
            [cx, cy + int(ch * 0.45)],
            [cx + int(cw * 0.14), cy + int(ch * 0.08)],
            [cx + int(cw * 0.34), cy],
            [cx + int(cw * 0.72), cy],
            [cx + int(cw * 0.88), cy + int(ch * 0.38)],
            [cx + cw, cy + int(ch * 0.48)],
            [cx + cw, cy + ch],
            [cx, cy + ch],
        ]
        draw.polygon([tuple(p) for p in poly], fill=col, outline=(235, 240, 250))
        # Windshield
        draw.polygon([
            (cx + int(cw * 0.22), cy + int(ch * 0.38)),
            (cx + int(cw * 0.36), cy + int(ch * 0.12)),
            (cx + int(cw * 0.68), cy + int(ch * 0.12)),
            (cx + int(cw * 0.80), cy + int(ch * 0.38)),
        ], fill=(180, 210, 235))
        # Wheels
        draw.ellipse([cx + 18, cy + ch - 18, cx + 52, cy + ch + 14], fill=(18, 20, 25), outline=(180, 185, 195))
        draw.ellipse([cx + cw - 54, cy + ch - 18, cx + cw - 20, cy + ch + 14], fill=(18, 20, 25), outline=(180, 185, 195))

        label = "carr" if (idx == 2 and ci == 0) else "car"  # Intentional typo for QC demo
        shapes.append({
            "label": label,
            "points": [[float(x), float(y)] for x, y in poly],
            "group_id": None,
            "description": "",
            "shape_type": "polygon",
            "flags": {},
            "mask": None,
        })

    # Pedestrian (rectangle)
    px = rng.randint(60, w - 120)
    py = rng.randint(330, 440)
    pw, ph = rng.randint(34, 48), rng.randint(96, 124)
    draw.rectangle([px + 10, py + 24, px + pw - 10, py + int(ph * 0.68)], fill=(236, 72, 153))
    draw.ellipse([px + 10, py, px + pw - 10, py + 26], fill=(245, 208, 175))
    draw.rectangle([px + 11, py + int(ph * 0.68), px + pw - 11, py + ph], fill=(30, 41, 59))
    shapes.append({
        "label": "person",
        "points": [[float(px), float(py)], [float(px + pw), float(py + ph)]],
        "group_id": None,
        "description": "",
        "shape_type": "rectangle",
        "flags": {},
        "mask": None,
    })

    # Traffic sign (circle)
    sx = rng.randint(700, w - 90)
    sy = rng.randint(150, 260)
    sr = 28
    draw.rectangle([sx - 4, sy + sr, sx + 4, sy + sr + 100], fill=(148, 163, 184))
    draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(220, 38, 38), outline=(255, 255, 255), width=4)
    draw.rectangle([sx - 15, sy - 4, sx + 15, sy + 4], fill=(255, 255, 255))
    shapes.append({
        "label": "traffic_sign",
        "points": [[float(sx), float(sy)], [float(sx + sr), float(sy)]],
        "group_id": None,
        "description": "",
        "shape_type": "circle",
        "flags": {},
        "mask": None,
    })

    # Intentional tiny shape for QC demo on image 4
    if idx == 4:
        shapes.append({
            "label": "car",
            "points": [[12.0, 12.0], [16.0, 15.0]],
            "group_id": None,
            "description": "tiny artifact",
            "shape_type": "rectangle",
            "flags": {},
            "mask": None,
        })

    # Slight blur on image 5 to demo QC blur check
    if idx == 5:
        img = img.filter(ImageFilter.GaussianBlur(radius=3.5))

    return img, shapes


def generate_sample_dataset(target_dir: Path, count: int = 12) -> Path:
    """Create a sample dataset folder with train/val splits and return its path."""
    target_dir = Path(target_dir)
    train_dir = target_dir / "train"
    val_dir = target_dir / "val"
    train_dir.mkdir(parents=True, exist_ok=True)
    val_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(42)
    for i in range(count):
        split_dir = train_dir if i < int(count * 0.75) else val_dir
        img, shapes = _draw_scene(i, rng)
        img_name = f"scene_{i + 1:03d}.png"
        img_path = split_dir / img_name
        img.save(img_path, format="PNG")

        # Leave last 2 images unlabeled so user sees 'todo' status dots
        if i < count - 2:
            doc = {
                "version": "5.4.1",
                "flags": {},
                "shapes": shapes,
                "imagePath": img_name,
                "imageData": None,
                "imageHeight": img.height,
                "imageWidth": img.width,
            }
            img_path.with_suffix(".json").write_text(
                json.dumps(doc, indent=2), encoding="utf-8"
            )

    return target_dir


if __name__ == "__main__":
    out = generate_sample_dataset(Path("sample_dataset"), count=12)
    print(f"Generated sample dataset at: {out.resolve()}")
