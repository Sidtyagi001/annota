"""Dataset layout auto-detection (Qt-free)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp",
    ".tif",
    ".tiff",
}

DatasetFormat = Literal["labelme", "yolo", "coco", "voc", "images_only"]


@dataclass
class DetectedLayout:
    format: DatasetFormat
    root: Path
    image_count: int
    annotation_count: int
    details: str = ""
    meta_file: Path | None = None


def list_images(folder: Path, max_files: int | None = None) -> list[Path]:
    """Recursively list image files, ignoring .annota/ and hidden dirs."""
    folder = Path(folder)
    images: list[Path] = []
    if not folder.exists():
        return images

    stack = [folder]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                entries = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            continue
        dirs: list[Path] = []
        for entry in entries:
            name = entry.name
            if name.startswith(".") or name in ("__pycache__", "node_modules", ".venv"):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    dirs.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    ext = Path(name).suffix.lower()
                    if ext in IMAGE_EXTENSIONS:
                        images.append(Path(entry.path))
                        if max_files and len(images) >= max_files:
                            return images
            except OSError:
                continue
        stack.extend(reversed(dirs))
    return images


import os  # noqa: E402


def detect_dataset_layout(folder: Path) -> DetectedLayout:
    """Auto-detect whether a folder is Labelme, YOLO, COCO, VOC, or raw images."""
    folder = Path(folder)
    images = list_images(folder)
    img_count = len(images)

    # Check for YOLO data.yaml
    for yaml_name in ("data.yaml", "dataset.yaml", "data.yml"):
        cand = folder / yaml_name
        if cand.exists():
            txts = list(folder.rglob("*.txt"))
            return DetectedLayout(
                format="yolo",
                root=folder,
                image_count=img_count,
                annotation_count=len(txts),
                details=f"Detected YOLO config: {yaml_name}",
                meta_file=cand,
            )

    # Check for COCO JSON
    for cand in sorted(folder.glob("*.json")) + sorted(folder.glob("annotations/*.json")):
        if cand.name.lower() in ("instances.json", "annotations.json") or "coco" in cand.name.lower():
            return DetectedLayout(
                format="coco",
                root=folder,
                image_count=img_count,
                annotation_count=1,
                details=f"Detected COCO annotations: {cand.name}",
                meta_file=cand,
            )

    # Check for labelme JSON beside images
    labelme_count = 0
    for img in images[:200]:
        if img.with_suffix(".json").exists():
            labelme_count += 1
    if labelme_count > 0:
        return DetectedLayout(
            format="labelme",
            root=folder,
            image_count=img_count,
            annotation_count=labelme_count,
            details=f"Detected Labelme JSON beside images ({labelme_count}+ files)",
        )

    # Check for Pascal VOC XML
    xmls = list(folder.rglob("*.xml"))
    if xmls:
        return DetectedLayout(
            format="voc",
            root=folder,
            image_count=img_count,
            annotation_count=len(xmls),
            details=f"Detected Pascal VOC XML ({len(xmls)} files)",
        )

    # Check for YOLO txt beside images without data.yaml
    txts = [img.with_suffix(".txt") for img in images[:200] if img.with_suffix(".txt").exists()]
    if txts:
        return DetectedLayout(
            format="yolo",
            root=folder,
            image_count=img_count,
            annotation_count=len(txts),
            details=f"Detected YOLO txt beside images ({len(txts)}+ files)",
        )

    return DetectedLayout(
        format="images_only",
        root=folder,
        image_count=img_count,
        annotation_count=0,
        details="Raw image folder (ready for Labelme JSON annotations)",
    )
