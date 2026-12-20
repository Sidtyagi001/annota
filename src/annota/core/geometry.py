"""Shapely-powered geometry & boolean toolkit for ANNOTA (100% Qt-free).

Signature features:
- UNION, SUBTRACT, INTERSECT, XOR
- SPLIT (cutting line through a polygon)
- SLICE into a grid (rows x cols)
- MERGE SAME-LABEL OVERLAPS
- FILL GAPS between neighboring polygons
- EXPAND / SHRINK by N px (buffer)
- SMOOTH (Chaikin corner-cutting)
- SIMPLIFY (Douglas-Peucker)
- CONVEX HULL
- BOUNDING-BOX-FROM-POLYGON
- POLYGON-FROM-BOX-INSIDE-REGION
- MIRROR / ROTATE / SCALE
- CONVERT rectangle <-> polygon
- Magnetic snap helpers (vertex / edge projection)
"""

from __future__ import annotations

import math
from typing import Optional

from shapely import affinity
from shapely.geometry import (
    LineString,
    MultiPolygon,
    Point,
    Polygon,
    box,
)
from shapely.ops import split as shapely_split
from shapely.ops import unary_union

from annota.core.models import Shape


def _rect_to_poly_pts(pts: list[list[float]]) -> list[list[float]]:
    if len(pts) < 2:
        return pts
    x1, y1 = pts[0][0], pts[0][1]
    x2, y2 = pts[1][0], pts[1][1]
    xmin, xmax = min(x1, x2), max(x1, x2)
    ymin, ymax = min(y1, y2), max(y1, y2)
    return [[xmin, ymin], [xmax, ymin], [xmax, ymax], [xmin, ymax]]


def shape_to_shapely(shape: Shape) -> Optional[Polygon]:
    """Convert a polygon/rectangle/rotated_rect/circle/ellipse Shape to a valid Shapely Polygon."""
    pts = shape.points
    if not pts:
        return None

    if shape.shape_type == "rectangle" and len(pts) >= 2:
        x1, y1 = pts[0][0], pts[0][1]
        x2, y2 = pts[1][0], pts[1][1]
        geom = box(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    elif shape.shape_type == "circle" and len(pts) >= 2:
        cx, cy = pts[0][0], pts[0][1]
        r = math.hypot(pts[1][0] - cx, pts[1][1] - cy)
        if r <= 0.0:
            return None
        geom = Point(cx, cy).buffer(r, resolution=24)
    elif shape.shape_type == "ellipse" and len(pts) >= 2:
        x1, y1 = pts[0][0], pts[0][1]
        x2, y2 = pts[1][0], pts[1][1]
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        rx, ry = abs(x2 - x1) / 2.0, abs(y2 - y1) / 2.0
        if rx <= 0.0 or ry <= 0.0:
            return None
        c = Point(cx, cy).buffer(1.0, resolution=24)
        geom = affinity.scale(c, xfact=rx, yfact=ry, origin=(cx, cy))
    else:
        if len(pts) < 3:
            return None
        shell = [(float(p[0]), float(p[1])) for p in pts]
        holes = [
            [(float(p[0]), float(p[1])) for p in h]
            for h in shape.holes
            if len(h) >= 3
        ]
        geom = Polygon(shell, holes)

    if not geom.is_valid:
        geom = geom.buffer(0)
    if geom.is_empty:
        return None
    if isinstance(geom, MultiPolygon):
        geom = max(geom.geoms, key=lambda g: g.area)
    return geom if isinstance(geom, Polygon) else None


def shapely_to_shapes(geom, template: Shape) -> list[Shape]:
    """Convert a Shapely Polygon/MultiPolygon back into one or more ANNOTA Shapes."""
    polys: list[Polygon] = []
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        polys = [geom]
    elif isinstance(geom, MultiPolygon):
        polys = [g for g in geom.geoms if g.area > 0.5]
    elif hasattr(geom, "geoms"):
        for g in geom.geoms:
            if isinstance(g, Polygon) and g.area > 0.5:
                polys.append(g)

    out: list[Shape] = []
    for poly in polys:
        coords = list(poly.exterior.coords)
        if len(coords) > 1 and coords[0] == coords[-1]:
            coords = coords[:-1]
        if len(coords) < 3:
            continue
        holes: list[list[list[float]]] = []
        for interior in poly.interiors:
            hcoords = list(interior.coords)
            if len(hcoords) > 1 and hcoords[0] == hcoords[-1]:
                hcoords = hcoords[:-1]
            if len(hcoords) >= 3:
                holes.append([[round(float(x), 2), round(float(y), 2)] for x, y in hcoords])
        s = template.clone(new_id=True)
        s.shape_type = "polygon"
        s.points = [[round(float(x), 2), round(float(y), 2)] for x, y in coords]
        s.holes = holes
        out.append(s)
    return out


# ---------------------------------------------------------------------------
# Boolean operations
# ---------------------------------------------------------------------------

def bool_union(shapes: list[Shape]) -> list[Shape]:
    if not shapes:
        return []
    geoms = [g for s in shapes if (g := shape_to_shapely(s)) is not None]
    if not geoms:
        return []
    merged = unary_union(geoms)
    return shapely_to_shapes(merged, shapes[0])


def bool_subtract(base: Shape, cutters: list[Shape]) -> list[Shape]:
    g_base = shape_to_shapely(base)
    if g_base is None:
        return []
    g_cutters = [g for s in cutters if (g := shape_to_shapely(s)) is not None]
    if not g_cutters:
        return [base.clone(new_id=True)]
    res = g_base.difference(unary_union(g_cutters))
    return shapely_to_shapes(res, base)


def bool_intersect(shapes: list[Shape]) -> list[Shape]:
    if len(shapes) < 2:
        return []
    geoms = [g for s in shapes if (g := shape_to_shapely(s)) is not None]
    if len(geoms) < 2:
        return []
    res = geoms[0]
    for g in geoms[1:]:
        res = res.intersection(g)
        if res.is_empty:
            return []
    return shapely_to_shapes(res, shapes[0])


def bool_xor(shapes: list[Shape]) -> list[Shape]:
    if len(shapes) < 2:
        return []
    geoms = [g for s in shapes if (g := shape_to_shapely(s)) is not None]
    if len(geoms) < 2:
        return []
    res = geoms[0]
    for g in geoms[1:]:
        res = res.symmetric_difference(g)
    return shapely_to_shapes(res, shapes[0])


def split_shape(shape: Shape, line_points: list[list[float]]) -> list[Shape]:
    """Split a shape along a polyline cutting path."""
    g = shape_to_shapely(shape)
    if g is None or len(line_points) < 2:
        return [shape.clone(new_id=True)]
    cutter = LineString([(p[0], p[1]) for p in line_points])
    try:
        res = shapely_split(g, cutter)
    except Exception:
        return [shape.clone(new_id=True)]
    out = shapely_to_shapes(res, shape)
    return out if out else [shape.clone(new_id=True)]


def slice_grid(shape: Shape, rows: int = 2, cols: int = 2) -> list[Shape]:
    """Slice a shape into an rows x cols grid of sub-polygons."""
    g = shape_to_shapely(shape)
    if g is None or rows < 1 or cols < 1:
        return [shape.clone(new_id=True)]
    minx, miny, maxx, maxy = g.bounds
    dx = (maxx - minx) / cols
    dy = (maxy - miny) / rows
    out: list[Shape] = []
    for r in range(rows):
        for c in range(cols):
            cell = box(minx + c * dx, miny + r * dy, minx + (c + 1) * dx, miny + (r + 1) * dy)
            inter = g.intersection(cell)
            out.extend(shapely_to_shapes(inter, shape))
    return out


def merge_same_label_overlaps(shapes: list[Shape]) -> list[Shape]:
    """Merge any overlapping/touching shapes that share the same label."""
    by_label: dict[str, list[Shape]] = {}
    passthrough: list[Shape] = []
    for s in shapes:
        if shape_to_shapely(s) is not None:
            by_label.setdefault(s.label, []).append(s)
        else:
            passthrough.append(s.clone())

    result: list[Shape] = list(passthrough)
    for label, group in by_label.items():
        if len(group) == 1:
            result.append(group[0].clone())
            continue
        geoms = [shape_to_shapely(s) for s in group]
        geoms = [g for g in geoms if g is not None]
        merged = unary_union(geoms)
        result.extend(shapely_to_shapes(merged, group[0]))
    return result


def fill_gaps(shapes: list[Shape], max_gap_px: float = 8.0) -> list[Shape]:
    """Close small gaps between neighboring polygons using morphological closing."""
    if not shapes:
        return []
    geoms = [g for s in shapes if (g := shape_to_shapely(s)) is not None]
    if not geoms:
        return []
    closed = unary_union(geoms).buffer(max_gap_px / 2.0).buffer(-max_gap_px / 2.0)
    return shapely_to_shapes(closed, shapes[0])


# ---------------------------------------------------------------------------
# Shape modifiers & transforms
# ---------------------------------------------------------------------------

def expand_shrink(shape: Shape, delta_px: float) -> list[Shape]:
    g = shape_to_shapely(shape)
    if g is None:
        return []
    res = g.buffer(delta_px)
    return shapely_to_shapes(res, shape)


def convex_hull(shape: Shape) -> list[Shape]:
    g = shape_to_shapely(shape)
    if g is None:
        return []
    return shapely_to_shapes(g.convex_hull, shape)


def bbox_from_polygon(shape: Shape) -> Shape:
    """Convert any shape into an axis-aligned rectangle bounding box."""
    xmin, ymin, xmax, ymax = shape.bbox()
    s = shape.clone(new_id=True)
    s.shape_type = "rectangle"
    s.points = [[round(xmin, 2), round(ymin, 2)], [round(xmax, 2), round(ymax, 2)]]
    s.holes = []
    return s


def rect_to_polygon(shape: Shape) -> Shape:
    if shape.shape_type != "rectangle" or len(shape.points) < 2:
        return shape.clone(new_id=True)
    s = shape.clone(new_id=True)
    s.shape_type = "polygon"
    s.points = _rect_to_poly_pts(shape.points)
    return s


def simplify_points(points: list[list[float]], tolerance: float = 2.0, closed: bool = True) -> list[list[float]]:
    """Douglas-Peucker simplification via Shapely."""
    if len(points) < 3:
        return points
    if closed and len(points) >= 3:
        poly = Polygon([(p[0], p[1]) for p in points])
        if not poly.is_valid:
            poly = poly.buffer(0)
        simp = poly.simplify(tolerance, preserve_topology=True)
        if isinstance(simp, Polygon) and not simp.is_empty:
            coords = list(simp.exterior.coords)[:-1]
            return [[round(x, 2), round(y, 2)] for x, y in coords]
    line = LineString([(p[0], p[1]) for p in points])
    simp = line.simplify(tolerance, preserve_topology=False)
    return [[round(x, 2), round(y, 2)] for x, y in simp.coords]


def simplify_shape(shape: Shape, tolerance: float = 2.0) -> Shape:
    s = shape.clone(new_id=True)
    if s.shape_type == "polygon":
        s.points = simplify_points(s.points, tolerance=tolerance, closed=True)
    elif s.shape_type == "linestrip":
        s.points = simplify_points(s.points, tolerance=tolerance, closed=False)
    return s


def chaikin_smooth(points: list[list[float]], iterations: int = 1, closed: bool = True) -> list[list[float]]:
    """Chaikin corner-cutting algorithm for smooth organic polygons."""
    pts = [list(p) for p in points]
    min_len = 3 if closed else 2
    for _ in range(max(1, iterations)):
        if len(pts) < min_len:
            break
        new_pts: list[list[float]] = []
        n = len(pts)
        limit = n if closed else n - 1
        if not closed:
            new_pts.append(pts[0])
        for i in range(limit):
            p0 = pts[i]
            p1 = pts[(i + 1) % n]
            q = [0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]]
            r = [0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]]
            new_pts.append([round(q[0], 2), round(q[1], 2)])
            new_pts.append([round(r[0], 2), round(r[1], 2)])
        if not closed:
            new_pts.append(pts[-1])
        pts = new_pts
    return pts


def smooth_shape(shape: Shape, iterations: int = 1) -> Shape:
    s = shape.clone(new_id=True)
    if s.shape_type in ("polygon", "linestrip"):
        s.points = chaikin_smooth(s.points, iterations=iterations, closed=(s.shape_type == "polygon"))
    return s


def transform_shape(
    shape: Shape,
    dx: float = 0.0,
    dy: float = 0.0,
    rotate_deg: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    flip_x: bool = False,
    flip_y: bool = False,
) -> Shape:
    """Apply translate / rotate / scale / mirror around shape centroid."""
    s = shape.clone(new_id=True)
    if not s.points:
        return s
    xs = [p[0] for p in s.points]
    ys = [p[1] for p in s.points]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)

    rad = math.radians(rotate_deg)
    cos_a, sin_a = math.cos(rad), math.sin(rad)

    def _xf(pt: list[float]) -> list[float]:
        x = pt[0] - cx
        y = pt[1] - cy
        if flip_x:
            x = -x
        if flip_y:
            y = -y
        x *= scale_x
        y *= scale_y
        if rotate_deg:
            nx = x * cos_a - y * sin_a
            ny = x * sin_a + y * cos_a
            x, y = nx, ny
        return [round(x + cx + dx, 2), round(y + cy + dy, 2)]

    if s.shape_type == "rectangle" and (rotate_deg or flip_x or flip_y):
        s.points = _rect_to_poly_pts(s.points)
        s.shape_type = "polygon"

    s.points = [_xf(p) for p in s.points]
    s.holes = [[_xf(p) for p in h] for h in s.holes]
    return s


def polygon_iou(a: Shape, b: Shape) -> float:
    """Compute exact Shapely Intersection-over-Union between two shapes."""
    ga = shape_to_shapely(a)
    gb = shape_to_shapely(b)
    if ga is None or gb is None:
        return 0.0
    union = ga.union(gb).area
    if union <= 0.0:
        return 0.0
    return float(ga.intersection(gb).area / union)


def polygon_is_valid(shape: Shape) -> tuple[bool, str]:
    """Check if a polygon is valid (no self-intersections, >=3 points)."""
    if shape.shape_type != "polygon":
        return True, ""
    if len(shape.points) < 3:
        return False, "Polygon has fewer than 3 points"
    poly = Polygon([(p[0], p[1]) for p in shape.points])
    if poly.is_valid:
        return True, ""
    from shapely.validation import explain_validity
    return False, explain_validity(poly)


def fix_invalid_polygon(shape: Shape) -> list[Shape]:
    g = shape_to_shapely(shape)
    if g is None:
        return []
    return shapely_to_shapes(g, shape)


# ---------------------------------------------------------------------------
# Snap helpers
# ---------------------------------------------------------------------------

def find_snap_point(
    cursor: tuple[float, float],
    shapes: list[Shape],
    radius_px: float = 10.0,
    ignore_uid: str = "",
) -> Optional[tuple[float, float, str]]:
    """Find nearest vertex or edge projection within `radius_px`.

    Returns (x, y, 'vertex'|'edge') or None.
    """
    cx, cy = cursor
    best_dist = radius_px
    best: Optional[tuple[float, float, str]] = None

    for s in shapes:
        if not s.visible or (ignore_uid and s.uid == ignore_uid):
            continue
        pts = _rect_to_poly_pts(s.points) if s.shape_type == "rectangle" else s.points
        n = len(pts)
        for p in pts:
            d = math.hypot(p[0] - cx, p[1] - cy)
            if d < best_dist:
                best_dist = d
                best = (float(p[0]), float(p[1]), "vertex")

        if best and best[2] == "vertex" and best_dist < radius_px * 0.65:
            continue

        closed = s.shape_type in ("polygon", "rectangle", "rotated_rect")
        limit = n if closed else max(0, n - 1)
        for i in range(limit):
            x1, y1 = pts[i][0], pts[i][1]
            x2, y2 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
            dx, dy = x2 - x1, y2 - y1
            seg_len2 = dx * dx + dy * dy
            if seg_len2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((cx - x1) * dx + (cy - y1) * dy) / seg_len2))
            px, py = x1 + t * dx, y1 + t * dy
            d = math.hypot(px - cx, py - cy)
            if d < best_dist:
                best_dist = d
                best = (px, py, "edge")

    return best
