"""Tests for the Shapely boolean & geometry toolkit."""

from __future__ import annotations

from annota.core.geometry import (
    bbox_from_polygon,
    bool_intersect,
    bool_subtract,
    bool_union,
    bool_xor,
    convex_hull,
    expand_shrink,
    find_snap_point,
    merge_same_label_overlaps,
    polygon_iou,
    polygon_is_valid,
    rect_to_polygon,
    simplify_shape,
    slice_grid,
    smooth_shape,
    split_shape,
)
from annota.core.models import Shape


def _rect(label: str, x1: float, y1: float, x2: float, y2: float) -> Shape:
    return Shape(label=label, points=[[x1, y1], [x2, y2]], shape_type="rectangle")


def test_union_subtract_intersect_xor():
    a = _rect("a", 0, 0, 100, 100)
    b = _rect("a", 50, 0, 150, 100)

    u = bool_union([a, b])
    assert len(u) == 1
    assert abs(u[0].area_approx() - 15000.0) < 1.0

    sub = bool_subtract(a, [b])
    assert len(sub) == 1
    assert abs(sub[0].area_approx() - 5000.0) < 1.0

    inter = bool_intersect([a, b])
    assert len(inter) == 1
    assert abs(inter[0].area_approx() - 5000.0) < 1.0

    xor = bool_xor([a, b])
    assert len(xor) == 2
    assert abs(sum(s.area_approx() for s in xor) - 10000.0) < 1.0


def test_subtract_creates_hole():
    outer = _rect("wall", 0, 0, 100, 100)
    inner = _rect("window", 25, 25, 75, 75)
    res = bool_subtract(outer, [inner])
    assert len(res) == 1
    assert len(res[0].holes) == 1
    assert abs(res[0].area_approx() - (10000.0 - 2500.0)) < 1.0


def test_split_and_slice_grid():
    r = _rect("field", 0, 0, 100, 100)
    pieces = split_shape(r, [[50, -10], [50, 110]])
    assert len(pieces) == 2
    assert abs(sum(p.area_approx() for p in pieces) - 10000.0) < 1.0

    grid = slice_grid(r, rows=2, cols=2)
    assert len(grid) == 4
    assert all(abs(g.area_approx() - 2500.0) < 1.0 for g in grid)


def test_merge_same_label_overlaps():
    shapes = [
        _rect("car", 0, 0, 60, 60),
        _rect("car", 40, 0, 100, 60),
        _rect("person", 20, 0, 40, 60),
    ]
    merged = merge_same_label_overlaps(shapes)
    assert len(merged) == 2
    labels = sorted(s.label for s in merged)
    assert labels == ["car", "person"]


def test_expand_shrink_smooth_simplify_hull_bbox():
    r = _rect("box", 10, 10, 110, 110)
    poly = rect_to_polygon(r)
    assert poly.shape_type == "polygon"
    assert len(poly.points) == 4

    exp = expand_shrink(poly, 10.0)
    assert exp[0].area_approx() > poly.area_approx()

    sm = smooth_shape(poly, iterations=1)
    assert len(sm.points) == 8

    simp = simplify_shape(sm, tolerance=5.0)
    assert len(simp.points) <= len(sm.points)

    hull = convex_hull(poly)
    assert len(hull) == 1

    bb = bbox_from_polygon(poly)
    assert bb.shape_type == "rectangle"


def test_iou_validity_and_snap():
    a = _rect("a", 0, 0, 100, 100)
    b = _rect("a", 50, 0, 150, 100)
    assert abs(polygon_iou(a, b) - (5000.0 / 15000.0)) < 1e-4

    bowtie = Shape(label="bad", points=[[0, 0], [100, 100], [100, 0], [0, 100]])
    ok, _ = polygon_is_valid(bowtie)
    assert not ok

    snap = find_snap_point((102, 101), [a], radius_px=8.0)
    assert snap is not None
    assert snap[2] == "vertex"
    assert snap[0] == 100.0 and snap[1] == 100.0
