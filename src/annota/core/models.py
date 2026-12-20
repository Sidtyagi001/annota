"""Core data models for ANNOTA (100% Qt-free)."""

from __future__ import annotations

import copy
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class ImageStatus(str, Enum):
    TODO = "todo"
    DONE = "done"
    FLAGGED = "flagged"
    REJECTED = "rejected"


class ShapeType(str, Enum):
    POLYGON = "polygon"
    RECTANGLE = "rectangle"
    ROTATED_RECT = "rotated_rect"
    CIRCLE = "circle"
    ELLIPSE = "ellipse"
    LINE = "line"
    LINESTRIP = "linestrip"
    POINT = "point"
    MASK = "mask"
    CUBOID = "cuboid"


# Default color-blind friendly accent palette for labels (Okabe-Ito inspired)
DEFAULT_PALETTE: list[str] = [
    "#3B82F6",  # Blue
    "#10B981",  # Emerald
    "#F59E0B",  # Amber
    "#EF4444",  # Red
    "#8B5CF6",  # Violet
    "#06B6D4",  # Cyan
    "#EC4899",  # Pink
    "#84CC16",  # Lime
    "#F97316",  # Orange
    "#14B8A6",  # Teal
    "#6366F1",  # Indigo
    "#EAB308",  # Yellow
]


def new_uid() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Shape:
    """A single annotation shape compatible with labelme JSON."""

    label: str
    points: list[list[float]]
    shape_type: str = "polygon"
    group_id: int | None = None
    description: str = ""
    flags: dict[str, Any] = field(default_factory=dict)
    mask: Any = None
    # Extended ANNOTA fields (preserved safely inside `extra` or top-level)
    uid: str = field(default_factory=new_uid)
    holes: list[list[list[float]]] = field(default_factory=list)
    attributes: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    is_proposal: bool = False
    annotator: str = ""
    created_at: float = field(default_factory=time.time)
    visible: bool = True
    locked: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def clone(self, new_id: bool = False) -> Shape:
        cp = copy.deepcopy(self)
        if new_id:
            cp.uid = new_uid()
        return cp

    def bbox(self) -> tuple[float, float, float, float]:
        """Return (xmin, ymin, xmax, ymax) or (0, 0, 0, 0) if empty."""
        if not self.points:
            return (0.0, 0.0, 0.0, 0.0)
        if self.shape_type == "circle" and len(self.points) >= 2:
            import math
            cx, cy = self.points[0][0], self.points[0][1]
            r = math.hypot(self.points[1][0] - cx, self.points[1][1] - cy)
            return (cx - r, cy - r, cx + r, cy + r)
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return (min(xs), min(ys), max(xs), max(ys))

    def area_approx(self) -> float:
        """Approximate pixel area of the shape."""
        if len(self.points) < 2:
            return 0.0
        if self.shape_type == "rectangle":
            x1, y1 = self.points[0][0], self.points[0][1]
            x2, y2 = self.points[1][0], self.points[1][1]
            return abs((x2 - x1) * (y2 - y1))
        if self.shape_type == "circle":
            cx, cy = self.points[0][0], self.points[0][1]
            px, py = self.points[1][0], self.points[1][1]
            r2 = (px - cx) ** 2 + (py - cy) ** 2
            import math
            return math.pi * r2
        if self.shape_type == "ellipse":
            x1, y1 = self.points[0][0], self.points[0][1]
            x2, y2 = self.points[1][0], self.points[1][1]
            import math
            return math.pi * abs(x2 - x1) * abs(y2 - y1) / 4.0
        if self.shape_type in ("line", "linestrip", "point"):
            return 0.0
        # Shoelace formula for polygons / rotated_rect
        pts = self.points
        if len(pts) < 3:
            return 0.0
        n = len(pts)
        s = 0.0
        for i in range(n):
            j = (i + 1) % n
            s += pts[i][0] * pts[j][1] - pts[j][0] * pts[i][1]
        area = abs(s) * 0.5
        for hole in self.holes:
            if len(hole) >= 3:
                hs = 0.0
                m = len(hole)
                for i in range(m):
                    j = (i + 1) % m
                    hs += hole[i][0] * hole[j][1] - hole[j][0] * hole[i][1]
                area -= abs(hs) * 0.5
        return max(0.0, area)

    def perimeter(self) -> float:
        import math
        n = len(self.points)
        if n < 2:
            return 0.0
        total = 0.0
        if self.shape_type == "rectangle" and n >= 2:
            w = abs(self.points[1][0] - self.points[0][0])
            h = abs(self.points[1][1] - self.points[0][1])
            return 2.0 * (w + h)
        closed = self.shape_type in ("polygon", "rotated_rect")
        limit = n if closed else n - 1
        for i in range(limit):
            p1 = self.points[i]
            p2 = self.points[(i + 1) % n]
            total += math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        return total


@dataclass
class AnnotationDoc:
    """In-memory representation of a single image's labelme annotation file."""

    version: str = "5.4.1"
    flags: dict[str, Any] = field(default_factory=dict)
    shapes: list[Shape] = field(default_factory=list)
    image_path: str = ""
    image_data: str | None = None
    image_height: int = 0
    image_width: int = 0
    # Preserves any unknown top-level keys for 100% round-trip fidelity
    extra: dict[str, Any] = field(default_factory=dict)
    # Bookkeeping (not serialized to labelme JSON)
    source_path: Path | None = None
    loaded_mtime: float = 0.0
    loaded_hash: str = ""

    def clone(self) -> AnnotationDoc:
        return copy.deepcopy(self)

    def labels_used(self) -> list[str]:
        return sorted({s.label for s in self.shapes})


@dataclass
class AttributeDef:
    name: str
    kind: str = "text"  # text, dropdown, checkbox
    options: list[str] = field(default_factory=list)
    default: Any = ""
    required: bool = False


@dataclass
class LabelDef:
    name: str
    color: str = "#3B82F6"
    hotkey: str = ""
    parent: str = ""
    allowed_shapes: list[str] = field(default_factory=list)
    min_count: int | None = None
    max_count: int | None = None
    attributes: list[AttributeDef] = field(default_factory=list)


@dataclass
class ProjectConfig:
    name: str = "Untitled Dataset"
    root_path: str = ""
    labels: list[LabelDef] = field(default_factory=list)
    image_flags: list[str] = field(default_factory=list)
    annotator: str = "default"
    embed_image_data: bool = False
    palette: list[str] = field(default_factory=lambda: list(DEFAULT_PALETTE))

    def get_label(self, name: str) -> LabelDef | None:
        for lb in self.labels:
            if lb.name == name:
                return lb
        return None

    def color_for(self, name: str) -> str:
        lb = self.get_label(name)
        if lb and lb.color:
            return lb.color
        # Deterministic color from palette
        if not name:
            return self.palette[0]
        h = 0
        for ch in name:
            h = (h * 31 + ord(ch)) & 0xFFFFFFFF
        return self.palette[h % len(self.palette)]

    def ensure_label(self, name: str) -> LabelDef:
        existing = self.get_label(name)
        if existing:
            return existing
        color = self.palette[len(self.labels) % len(self.palette)]
        lb = LabelDef(name=name, color=color)
        self.labels.append(lb)
        return lb


@dataclass
class ImageEntry:
    """Lightweight index entry for a dataset image."""

    rel_path: str
    abs_path: Path
    json_path: Path | None = None
    width: int = 0
    height: int = 0
    status: ImageStatus = ImageStatus.TODO
    shape_count: int = 0
    labels: list[str] = field(default_factory=list)
    split: str = ""
    mtime: float = 0.0
    file_size: int = 0
    error: str = ""
