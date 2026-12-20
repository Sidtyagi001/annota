"""High-performance annotation canvas built on QGraphicsView/QGraphicsScene.

Supports:
- Smooth cursor-centered zoom & pan (optional OpenGL viewport fallback-safe)
- Select / move shapes & individual vertices, edge-insert, vertex delete
- Polygon (click-to-add, auto-close, Enter finish, Backspace undo point)
- Rectangle (drag or 2-click with live WxH readout), Circle, Ellipse, Line, Polyline, Point
- Freehand Lasso with Douglas-Peucker simplification
- Split cutting-line tool
- Magnetic snapping to nearby vertices & edges
- Ghost layer overlay & live boolean preview overlay
- Smart Cursor magnifier loupe + crosshair
- Arrow-key nudge (Shift = 10px)
"""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
)

from annota.core.geometry import find_snap_point, simplify_points
from annota.core.models import ProjectConfig, Shape


def _hex_qcolor(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if not c.isValid():
        c = QColor("#3B82F6")
    c.setAlpha(alpha)
    return c


class AnnotationCanvas(QGraphicsView):
    """Interactive vector annotation canvas."""

    # Signals
    shape_created = Signal(object)  # Shape
    shapes_changed = Signal(str)  # description (for undo commit)
    selection_changed = Signal(list)  # list[str] of shape uids
    cursor_moved = Signal(float, float)
    zoom_changed = Signal(float)
    split_line_drawn = Signal(list)  # list[[x, y]]
    shape_hovered = Signal(object)  # Shape | None
    folder_dropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)

        self._pixmap_item = QGraphicsPixmapItem()
        self._pixmap_item.setZValue(-10)
        self._scene.addItem(self._pixmap_item)

        self._pixmap: Optional[QPixmap] = None
        self._shapes: list[Shape] = []
        self._ghost_shapes: list[Shape] = []
        self._preview_shapes: list[Shape] = []
        self._config = ProjectConfig()
        self._active_label = "object"

        # Visual settings
        self.show_labels = True
        self.show_ghost = False
        self.snap_enabled = True
        self.snap_radius_px = 12.0
        self.loupe_enabled = False
        self.outline_width = 2.0
        self.fill_opacity = 0.22
        self.lasso_tolerance = 2.5

        # Interaction state
        self._tool = "select"  # select, polygon, rectangle, circle, ellipse, line, linestrip, point, lasso, split
        self._selected_uids: set[str] = set()
        self._hovered_uid: str = ""
        self._drawing_pts: list[list[float]] = []
        self._cursor_scene = QPointF(0, 0)
        self._cursor_view = QPointF(0, 0)
        self._snap_result: Optional[tuple[float, float, str]] = None

        # Drag state
        self._panning = False
        self._pan_start = QPointF()
        self._dragging_shape = False
        self._dragging_vertex: Optional[tuple[str, int]] = None  # (uid, vertex_idx)
        self._hovered_edge: Optional[tuple[str, int, float, float]] = None  # (uid, insert_idx, x, y)
        self._drag_last = QPointF()
        self._drag_modified = False
        self._rect_dragging = False
        self._lasso_dragging = False

        # View setup
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setBackgroundBrush(QBrush(QColor("#080A0E")))

    # --- Public API ---

    def set_bg_color(self, color: str) -> None:
        self.setBackgroundBrush(QBrush(QColor(color)))
        self.viewport().update()

    def set_project_config(self, cfg: ProjectConfig) -> None:
        self._config = cfg
        self.viewport().update()

    def set_active_label(self, label: str) -> None:
        self._active_label = label

    def set_tool(self, tool: str) -> None:
        self._tool = tool
        self._drawing_pts.clear()
        self._rect_dragging = False
        self._lasso_dragging = False
        if tool == "select":
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)
        self.viewport().update()

    def current_tool(self) -> str:
        return self._tool

    def set_image(self, pixmap: Optional[QPixmap], fit: bool = True) -> None:
        self._pixmap = pixmap
        self._drawing_pts.clear()
        self._selected_uids.clear()
        self._hovered_uid = ""
        if pixmap and not pixmap.isNull():
            self._pixmap_item.setPixmap(pixmap)
            self._scene.setSceneRect(QRectF(pixmap.rect()))
            if fit:
                self.fit_to_view()
        else:
            self._pixmap_item.setPixmap(QPixmap())
            self._scene.setSceneRect(QRectF(0, 0, 800, 600))
        self.viewport().update()

    def set_shapes(self, shapes: list[Shape]) -> None:
        self._shapes = shapes
        # Remove selections that no longer exist
        valid = {s.uid for s in shapes}
        self._selected_uids &= valid
        self.viewport().update()

    def set_ghost_shapes(self, shapes: list[Shape]) -> None:
        self._ghost_shapes = shapes
        self.viewport().update()

    def set_preview_shapes(self, shapes: list[Shape]) -> None:
        self._preview_shapes = shapes
        self.viewport().update()

    def selected_uids(self) -> list[str]:
        return list(self._selected_uids)

    def select_uids(self, uids: list[str]) -> None:
        self._selected_uids = set(uids)
        self.selection_changed.emit(list(self._selected_uids))
        self.viewport().update()

    def fit_to_view(self) -> None:
        if not self._pixmap or self._pixmap.isNull():
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect().adjusted(-18, -18, 18, 18), Qt.AspectRatioMode.KeepAspectRatio)
        self.zoom_changed.emit(self.current_zoom())

    def current_zoom(self) -> float:
        return float(self.transform().m11())

    def zoom_by(self, factor: float) -> None:
        z = self.current_zoom() * factor
        if 0.08 <= z <= 25.0:
            self.scale(factor, factor)
            self.zoom_changed.emit(self.current_zoom())
            self.viewport().update()

    def image_size(self) -> tuple[int, int]:
        if self._pixmap and not self._pixmap.isNull():
            return (self._pixmap.width(), self._pixmap.height())
        return (0, 0)

    # --- Coordinate helpers ---

    def _clamp_pt(self, x: float, y: float) -> tuple[float, float]:
        w, h = self.image_size()
        if w > 0 and h > 0:
            x = max(0.0, min(float(w), x))
            y = max(0.0, min(float(h), y))
        return x, y

    def _snapped_pt(self, scene_pos: QPointF) -> tuple[float, float]:
        x, y = self._clamp_pt(scene_pos.x(), scene_pos.y())
        self._snap_result = None
        if self.snap_enabled and self._tool != "select" and self._shapes:
            r = self.snap_radius_px / max(0.25, self.current_zoom())
            res = find_snap_point((x, y), self._shapes, radius_px=r)
            if res is not None:
                self._snap_result = res
                return res[0], res[1]
        return x, y

    def _build_shape_path(self, s: Shape) -> QPainterPath:
        path = QPainterPath()
        pts = s.points
        if not pts:
            return path
        if s.shape_type == "rectangle" and len(pts) >= 2:
            x1, y1 = pts[0]
            x2, y2 = pts[1]
            path.addRect(QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)))
        elif s.shape_type == "circle" and len(pts) >= 2:
            cx, cy = pts[0]
            r = math.hypot(pts[1][0] - cx, pts[1][1] - cy)
            path.addEllipse(QPointF(cx, cy), r, r)
        elif s.shape_type == "ellipse" and len(pts) >= 2:
            x1, y1 = pts[0]
            x2, y2 = pts[1]
            path.addEllipse(QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)))
        elif s.shape_type in ("line", "linestrip"):
            path.moveTo(pts[0][0], pts[0][1])
            for p in pts[1:]:
                path.lineTo(p[0], p[1])
        elif s.shape_type == "point":
            pass
        else:
            path.setFillRule(Qt.FillRule.OddEvenFill)
            poly = QPolygonF([QPointF(p[0], p[1]) for p in pts])
            path.addPolygon(poly)
            path.closeSubpath()
            for hole in s.holes:
                if len(hole) >= 3:
                    path.addPolygon(QPolygonF([QPointF(p[0], p[1]) for p in hole]))
                    path.closeSubpath()
        return path

    def _hit_test_vertex(self, scene_pos: QPointF) -> Optional[tuple[str, int]]:
        tol = 9.0 / max(0.25, self.current_zoom())
        for s in reversed(self._shapes):
            if not s.visible or s.locked:
                continue
            if s.uid not in self._selected_uids:
                continue
            for idx, p in enumerate(s.points):
                if math.hypot(p[0] - scene_pos.x(), p[1] - scene_pos.y()) <= tol:
                    return (s.uid, idx)
        return None

    def _hit_test_edge(self, scene_pos: QPointF) -> Optional[tuple[str, int, float, float]]:
        """Find an edge on a selected polygon/linestrip near `scene_pos` for inserting a vertex."""
        tol = 8.0 / max(0.25, self.current_zoom())
        for s in reversed(self._shapes):
            if not s.visible or s.locked or s.uid not in self._selected_uids:
                continue
            if s.shape_type not in ("polygon", "linestrip") or len(s.points) < 2:
                continue
            n = len(s.points)
            closed = s.shape_type == "polygon"
            limit = n if closed else n - 1
            for i in range(limit):
                x1, y1 = s.points[i]
                x2, y2 = s.points[(i + 1) % n]
                dx, dy = x2 - x1, y2 - y1
                l2 = dx * dx + dy * dy
                if l2 < 1e-6:
                    continue
                t = ((scene_pos.x() - x1) * dx + (scene_pos.y() - y1) * dy) / l2
                # Keep away from exact endpoints (those are vertex hits)
                if t < 0.08 or t > 0.92:
                    continue
                px, py = x1 + t * dx, y1 + t * dy
                if math.hypot(px - scene_pos.x(), py - scene_pos.y()) <= tol:
                    return (s.uid, i + 1, round(px, 2), round(py, 2))
        return None

    def add_point_to_selected(self) -> bool:
        """Insert a point at the midpoint of the longest edge of the selected polygon."""
        for uid in self._selected_uids:
            s = self._shape_by_uid(uid)
            if s and not s.locked and s.shape_type in ("polygon", "linestrip") and len(s.points) >= 2:
                n = len(s.points)
                closed = s.shape_type == "polygon"
                limit = n if closed else n - 1
                best_i, best_len = 0, -1.0
                for i in range(limit):
                    p1, p2 = s.points[i], s.points[(i + 1) % n]
                    d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                    if d > best_len:
                        best_len = d
                        best_i = i
                p1, p2 = s.points[best_i], s.points[(best_i + 1) % n]
                mid = [round((p1[0] + p2[0]) / 2.0, 2), round((p1[1] + p2[1]) / 2.0, 2)]
                s.points.insert(best_i + 1, mid)
                self.shapes_changed.emit(f"Add polygon vertex ({len(s.points)} pts)")
                self.viewport().update()
                return True
        return False

    def remove_point_from_selected(self, vertex_idx: Optional[int] = None) -> bool:
        """Remove a vertex from the selected polygon (defaults to last vertex; keeps >= 3 pts)."""
        for uid in self._selected_uids:
            s = self._shape_by_uid(uid)
            min_pts = 3 if (s and s.shape_type == "polygon") else 2
            if s and not s.locked and s.shape_type in ("polygon", "linestrip") and len(s.points) > min_pts:
                idx = vertex_idx if (vertex_idx is not None and 0 <= vertex_idx < len(s.points)) else (len(s.points) - 1)
                s.points.pop(idx)
                self.shapes_changed.emit(f"Remove polygon vertex ({len(s.points)} pts)")
                self.viewport().update()
                return True
        return False

    def _hit_test_shape(self, scene_pos: QPointF) -> Optional[Shape]:
        tol = 7.0 / max(0.25, self.current_zoom())
        for s in reversed(self._shapes):
            if not s.visible:
                continue
            if s.shape_type == "point" and s.points:
                if math.hypot(s.points[0][0] - scene_pos.x(), s.points[0][1] - scene_pos.y()) <= tol * 1.4:
                    return s
                continue
            if s.shape_type in ("line", "linestrip") and len(s.points) >= 2:
                for i in range(len(s.points) - 1):
                    x1, y1 = s.points[i]
                    x2, y2 = s.points[i + 1]
                    dx, dy = x2 - x1, y2 - y1
                    l2 = dx * dx + dy * dy
                    if l2 < 1e-6:
                        continue
                    t = max(0.0, min(1.0, ((scene_pos.x() - x1) * dx + (scene_pos.y() - y1) * dy) / l2))
                    if math.hypot(x1 + t * dx - scene_pos.x(), y1 + t * dy - scene_pos.y()) <= tol:
                        return s
                continue
            path = self._build_shape_path(s)
            if path.contains(scene_pos):
                return s
        return None

    def _shape_by_uid(self, uid: str) -> Optional[Shape]:
        for s in self._shapes:
            if s.uid == uid:
                return s
        return None

    # --- Drawing helpers ---

    def _commit_drawing(self) -> None:
        pts = list(self._drawing_pts)
        self._drawing_pts.clear()
        self._rect_dragging = False
        self._lasso_dragging = False
        if not pts:
            return

        if self._tool == "split":
            if len(pts) >= 2:
                self.split_line_drawn.emit(pts)
            self.viewport().update()
            return

        if self._tool == "polygon" and len(pts) < 3:
            self.viewport().update()
            return
        if self._tool == "lasso":
            if len(pts) < 4:
                self.viewport().update()
                return
            pts = simplify_points(pts, tolerance=self.lasso_tolerance, closed=True)
            if len(pts) < 3:
                return
            stype = "polygon"
        elif self._tool in ("rectangle", "circle", "ellipse", "line") and len(pts) < 2:
            self.viewport().update()
            return
        elif self._tool == "linestrip" and len(pts) < 2:
            self.viewport().update()
            return
        else:
            stype = self._tool

        if self._tool in ("rectangle", "circle", "ellipse", "line"):
            pts = [pts[0], pts[-1]]

        shape = Shape(
            label=self._active_label,
            points=[[round(p[0], 2), round(p[1], 2)] for p in pts],
            shape_type=stype,
            annotator=self._config.annotator,
        )
        self.shape_created.emit(shape)
        self.viewport().update()

    # --- Events ---

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.15 if delta > 0 else 1.0 / 1.15
        self.zoom_by(factor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.setFocus()
        scene_pos = self.mapToScene(event.position().toPoint())
        self._cursor_scene = scene_pos
        self._cursor_view = event.position()

        # Middle button or Alt+Left -> pan
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton
            and (event.modifiers() & Qt.KeyboardModifier.AltModifier)
        ):
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.MouseButton.RightButton:
            if self._drawing_pts:
                if self._tool in ("polygon", "linestrip", "split") and len(self._drawing_pts) >= 2:
                    self._commit_drawing()
                else:
                    self._drawing_pts.clear()
                    self.viewport().update()
                event.accept()
                return
            # Right-click context menu on a selected polygon vertex/edge
            if self._tool == "select":
                v_hit = self._hit_test_vertex(scene_pos)
                e_hit = None if v_hit else self._hit_test_edge(scene_pos)
                if v_hit or e_hit:
                    menu = QMenu(self)
                    if v_hit:
                        uid, vidx = v_hit
                        s = self._shape_by_uid(uid)
                        min_pts = 3 if (s and s.shape_type == "polygon") else 2
                        act_rm = menu.addAction(f"Remove Vertex #{vidx + 1}")
                        act_rm.setEnabled(bool(s and len(s.points) > min_pts))
                        act_rm.triggered.connect(lambda _=False, i=vidx: self.remove_point_from_selected(i))
                    if e_hit:
                        uid, ins_idx, px, py = e_hit
                        act_add = menu.addAction("Add Vertex Here")
                        def _insert():
                            s = self._shape_by_uid(uid)
                            if s and not s.locked:
                                s.points.insert(ins_idx, [px, py])
                                self.shapes_changed.emit(f"Add polygon vertex ({len(s.points)} pts)")
                                self.viewport().update()
                        act_add.triggered.connect(_insert)
                    menu.exec(event.globalPosition().toPoint())
                    event.accept()
                    return
            super().mousePressEvent(event)
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        # --- SELECT tool ---
        if self._tool == "select":
            v_hit = self._hit_test_vertex(scene_pos)
            if v_hit:
                # Shift+Click removes vertex directly (when polygon has > 3 pts)
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    uid, vidx = v_hit
                    self._selected_uids = {uid}
                    if self.remove_point_from_selected(vidx):
                        event.accept()
                        return
                self._dragging_vertex = v_hit
                self._drag_last = scene_pos
                self._drag_modified = False
                event.accept()
                return

            # Click on edge of a selected polygon -> insert new vertex!
            e_hit = self._hit_test_edge(scene_pos)
            if e_hit:
                uid, ins_idx, px, py = e_hit
                s = self._shape_by_uid(uid)
                if s and not s.locked:
                    s.points.insert(ins_idx, [px, py])
                    self._dragging_vertex = (uid, ins_idx)
                    self._drag_modified = True
                    self.shapes_changed.emit(f"Add polygon vertex ({len(s.points)} pts)")
                    self.viewport().update()
                    event.accept()
                    return

            s_hit = self._hit_test_shape(scene_pos)
            if s_hit:
                if event.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier):
                    if s_hit.uid in self._selected_uids:
                        self._selected_uids.remove(s_hit.uid)
                    else:
                        self._selected_uids.add(s_hit.uid)
                else:
                    if s_hit.uid not in self._selected_uids:
                        self._selected_uids = {s_hit.uid}
                self.selection_changed.emit(list(self._selected_uids))
                if not s_hit.locked:
                    self._dragging_shape = True
                    self._drag_last = scene_pos
                    self._drag_modified = False
            else:
                self._selected_uids.clear()
                self.selection_changed.emit([])
            self.viewport().update()
            event.accept()
            return

        # --- Drawing tools ---
        x, y = self._snapped_pt(scene_pos)

        if self._tool == "point":
            self._drawing_pts = [[x, y]]
            self._commit_drawing()
            return

        if self._tool == "lasso":
            self._drawing_pts = [[x, y]]
            self._lasso_dragging = True
            self.viewport().update()
            return

        if self._tool in ("rectangle", "circle", "ellipse", "line"):
            if not self._drawing_pts:
                self._drawing_pts = [[x, y], [x, y]]
                self._rect_dragging = True
            else:
                self._drawing_pts[1] = [x, y]
                self._commit_drawing()
            self.viewport().update()
            return

        if self._tool in ("polygon", "linestrip", "split"):
            # Auto-close polygon on clicking first vertex
            if self._tool == "polygon" and len(self._drawing_pts) >= 3:
                first = self._drawing_pts[0]
                tol = 12.0 / max(0.25, self.current_zoom())
                if math.hypot(first[0] - x, first[1] - y) <= tol:
                    self._commit_drawing()
                    return
            self._drawing_pts.append([x, y])
            self.viewport().update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._cursor_view = event.position()
        scene_pos = self.mapToScene(event.position().toPoint())
        self._cursor_scene = scene_pos
        self.cursor_moved.emit(scene_pos.x(), scene_pos.y())

        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(int(self.horizontalScrollBar().value() - delta.x()))
            self.verticalScrollBar().setValue(int(self.verticalScrollBar().value() - delta.y()))
            return

        if self._dragging_vertex:
            uid, idx = self._dragging_vertex
            s = self._shape_by_uid(uid)
            if s and 0 <= idx < len(s.points):
                nx, ny = self._clamp_pt(scene_pos.x(), scene_pos.y())
                s.points[idx] = [round(nx, 2), round(ny, 2)]
                self._drag_modified = True
                self.viewport().update()
            return

        if self._dragging_shape and self._selected_uids:
            dx = scene_pos.x() - self._drag_last.x()
            dy = scene_pos.y() - self._drag_last.y()
            self._drag_last = scene_pos
            if abs(dx) > 0.01 or abs(dy) > 0.01:
                for uid in self._selected_uids:
                    s = self._shape_by_uid(uid)
                    if s and not s.locked:
                        s.points = [[round(p[0] + dx, 2), round(p[1] + dy, 2)] for p in s.points]
                        s.holes = [[[round(p[0] + dx, 2), round(p[1] + dy, 2)] for p in h] for h in s.holes]
                self._drag_modified = True
                self.viewport().update()
            return

        if self._lasso_dragging:
            x, y = self._clamp_pt(scene_pos.x(), scene_pos.y())
            last = self._drawing_pts[-1]
            if math.hypot(x - last[0], y - last[1]) >= 2.0:
                self._drawing_pts.append([x, y])
                self.viewport().update()
            return

        if self._rect_dragging and len(self._drawing_pts) >= 2:
            x, y = self._snapped_pt(scene_pos)
            self._drawing_pts[1] = [x, y]
            self.viewport().update()
            return

        if self._tool == "select":
            e_hit = self._hit_test_edge(scene_pos)
            if e_hit != self._hovered_edge:
                self._hovered_edge = e_hit
                self.viewport().update()
            hit = self._hit_test_shape(scene_pos)
            new_uid = hit.uid if hit else ""
            if new_uid != self._hovered_uid:
                self._hovered_uid = new_uid
                self.shape_hovered.emit(hit)
                self.viewport().update()
        else:
            self._hovered_edge = None
            self._snapped_pt(scene_pos)
            self.viewport().update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._panning:
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor if self._tool == "select" else Qt.CursorShape.CrossCursor)
            return

        if self._dragging_vertex:
            self._dragging_vertex = None
            if self._drag_modified:
                self.shapes_changed.emit("Move vertex")
            return

        if self._dragging_shape:
            self._dragging_shape = False
            if self._drag_modified:
                self.shapes_changed.emit("Move shape")
            return

        if self._lasso_dragging:
            self._lasso_dragging = False
            self._commit_drawing()
            return

        if self._rect_dragging and len(self._drawing_pts) >= 2:
            x1, y1 = self._drawing_pts[0]
            x2, y2 = self._drawing_pts[1]
            if math.hypot(x2 - x1, y2 - y1) >= 4.0:
                self._commit_drawing()
            else:
                # Two-click mode: keep waiting for second click
                self._rect_dragging = False
            return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._tool in ("polygon", "linestrip", "split") and len(self._drawing_pts) >= 2:
            self._commit_drawing()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._drawing_pts:
            self._commit_drawing()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            if self._drawing_pts:
                self._drawing_pts.clear()
                self._rect_dragging = False
                self._lasso_dragging = False
                self.viewport().update()
            else:
                self.set_tool("select")
            event.accept()
            return
        if key == Qt.Key.Key_Backspace and self._drawing_pts:
            self._drawing_pts.pop()
            self.viewport().update()
            event.accept()
            return
        # Arrow-key nudge on selected shapes (Shift = 10px)
        if self._selected_uids and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 10.0 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 1.0
            dx = -step if key == Qt.Key.Key_Left else (step if key == Qt.Key.Key_Right else 0.0)
            dy = -step if key == Qt.Key.Key_Up else (step if key == Qt.Key.Key_Down else 0.0)
            changed = False
            for uid in self._selected_uids:
                s = self._shape_by_uid(uid)
                if s and not s.locked:
                    s.points = [[round(p[0] + dx, 2), round(p[1] + dy, 2)] for p in s.points]
                    s.holes = [[[round(p[0] + dx, 2), round(p[1] + dy, 2)] for p in h] for h in s.holes]
                    changed = True
            if changed:
                self.shapes_changed.emit("Nudge shape")
                self.viewport().update()
            event.accept()
            return
        super().keyPressEvent(event)

    # --- Drag & drop folder ---

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p:
                self.folder_dropped.emit(p)
                event.acceptProposedAction()
                return

    # --- Rendering ---

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        zoom = max(0.08, self.current_zoom())
        inv_z = 1.0 / zoom

        # 1. Ghost layer (faint dashed overlay)
        if self.show_ghost and self._ghost_shapes:
            for s in self._ghost_shapes:
                pen = QPen(_hex_qcolor("#A855F7", 170), self.outline_width * inv_z, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.setBrush(QBrush(_hex_qcolor("#A855F7", 28)))
                painter.drawPath(self._build_shape_path(s))

        # 2. Live annotations
        label_font = QFont("Segoe UI")
        label_font.setBold(True)
        label_font.setPixelSize(max(10, int(round(12 * inv_z))))

        for s in self._shapes:
            if not s.visible:
                continue
            hex_col = self._config.color_for(s.label)
            is_sel = s.uid in self._selected_uids
            is_hov = s.uid == self._hovered_uid

            alpha_fill = int(255 * (self.fill_opacity + (0.14 if is_sel else (0.07 if is_hov else 0.0))))
            alpha_fill = min(140, max(20, alpha_fill))
            stroke_w = (self.outline_width + (1.2 if is_sel else 0.5 if is_hov else 0.0)) * inv_z

            pen_style = Qt.PenStyle.DashLine if s.is_proposal else Qt.PenStyle.SolidLine
            pen = QPen(_hex_qcolor("#FFFFFF" if is_sel else hex_col, 245), stroke_w, pen_style)
            pen.setCosmetic(False)

            if s.shape_type == "point" and s.points:
                px, py = s.points[0]
                r = (5.5 if not is_sel else 7.0) * inv_z
                painter.setPen(QPen(QColor("#FFFFFF"), 1.5 * inv_z))
                painter.setBrush(QBrush(_hex_qcolor(hex_col, 240)))
                painter.drawEllipse(QPointF(px, py), r, r)
            else:
                path = self._build_shape_path(s)
                if s.shape_type not in ("line", "linestrip"):
                    painter.setBrush(QBrush(_hex_qcolor(hex_col, alpha_fill)))
                else:
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(pen)
                painter.drawPath(path)

            # Selection vertex handles
            if is_sel:
                hr = 4.5 * inv_z
                painter.setPen(QPen(_hex_qcolor(hex_col, 255), 1.6 * inv_z))
                painter.setBrush(QBrush(QColor("#FFFFFF")))
                for p in s.points:
                    painter.drawEllipse(QPointF(p[0], p[1]), hr, hr)

            # Label pill on canvas
            if self.show_labels and s.points:
                xmin, ymin, _, _ = s.bbox()
                txt = s.label
                if s.confidence is not None:
                    txt += f" {int(s.confidence * 100)}%"
                painter.setFont(label_font)
                fm = painter.fontMetrics()
                tw = fm.horizontalAdvance(txt) + 10 * inv_z
                th = fm.height() + 3 * inv_z
                badge = QRectF(xmin, ymin - th - 2 * inv_z, tw, th)
                if badge.top() < 0:
                    badge.moveTop(ymin + 2 * inv_z)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(_hex_qcolor(hex_col, 225)))
                painter.drawRoundedRect(badge, 3 * inv_z, 3 * inv_z)
                painter.setPen(QPen(QColor("#FFFFFF")))
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, txt)

        # 3. Boolean / Operation preview overlay
        if self._preview_shapes:
            for s in self._preview_shapes:
                pen = QPen(QColor("#22D3EE"), 2.4 * inv_z, Qt.PenStyle.DashDotLine)
                painter.setPen(pen)
                painter.setBrush(QBrush(QColor(34, 211, 238, 60)))
                painter.drawPath(self._build_shape_path(s))

        # 4. In-progress drawing shape
        if self._drawing_pts:
            col = _hex_qcolor("#38BDF8" if self._tool == "split" else self._config.color_for(self._active_label))
            pen = QPen(col, 2.0 * inv_z, Qt.PenStyle.DashLine if self._tool == "split" else Qt.PenStyle.SolidLine)
            painter.setPen(pen)

            if self._tool == "rectangle" and len(self._drawing_pts) >= 2:
                x1, y1 = self._drawing_pts[0]
                x2, y2 = self._drawing_pts[1]
                r = QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
                painter.setBrush(QBrush(QColor(col.red(), col.green(), col.blue(), 45)))
                painter.drawRect(r)
                # Live pixel size readout
                painter.setFont(label_font)
                info = f"{int(r.width())} × {int(r.height())} px"
                painter.setPen(QPen(QColor("#FFFFFF")))
                painter.drawText(QPointF(r.left() + 4 * inv_z, r.bottom() + 14 * inv_z), info)
            elif self._tool == "circle" and len(self._drawing_pts) >= 2:
                cx, cy = self._drawing_pts[0]
                rad = math.hypot(self._drawing_pts[1][0] - cx, self._drawing_pts[1][1] - cy)
                painter.setBrush(QBrush(QColor(col.red(), col.green(), col.blue(), 45)))
                painter.drawEllipse(QPointF(cx, cy), rad, rad)
            elif self._tool == "ellipse" and len(self._drawing_pts) >= 2:
                x1, y1 = self._drawing_pts[0]
                x2, y2 = self._drawing_pts[1]
                r = QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
                painter.setBrush(QBrush(QColor(col.red(), col.green(), col.blue(), 45)))
                painter.drawEllipse(r)
            else:
                pts = list(self._drawing_pts)
                if self._tool in ("polygon", "linestrip", "split"):
                    pts.append([self._cursor_scene.x(), self._cursor_scene.y()])
                path = QPainterPath()
                path.moveTo(pts[0][0], pts[0][1])
                for p in pts[1:]:
                    path.lineTo(p[0], p[1])
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
                # Draw placed vertices
                vr = 4.0 * inv_z
                painter.setBrush(QBrush(QColor("#FFFFFF")))
                for i, p in enumerate(self._drawing_pts):
                    if i == 0 and self._tool == "polygon":
                        painter.setPen(QPen(QColor("#10B981"), 2.0 * inv_z))
                        painter.drawEllipse(QPointF(p[0], p[1]), vr * 1.35, vr * 1.35)
                    else:
                        painter.setPen(QPen(col, 1.5 * inv_z))
                        painter.drawEllipse(QPointF(p[0], p[1]), vr, vr)

        # 5. Snap indicator ring
        if self._snap_result and self._tool != "select":
            sx, sy, kind = self._snap_result
            snap_col = QColor("#10B981") if kind == "vertex" else QColor("#F59E0B")
            painter.setPen(QPen(snap_col, 2.0 * inv_z))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            sr = 7.0 * inv_z
            if kind == "vertex":
                painter.drawEllipse(QPointF(sx, sy), sr, sr)
            else:
                painter.drawRect(QRectF(sx - sr, sy - sr, sr * 2, sr * 2))

        # 5b. Hovered polygon edge '+' insert indicator
        if self._hovered_edge and self._tool == "select":
            _, _, ex, ey = self._hovered_edge
            er = 6.0 * inv_z
            painter.setPen(QPen(QColor("#10B981"), 2.0 * inv_z))
            painter.setBrush(QBrush(QColor(16, 185, 129, 210)))
            painter.drawEllipse(QPointF(ex, ey), er, er)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.6 * inv_z))
            painter.drawLine(QPointF(ex - er * 0.55, ey), QPointF(ex + er * 0.55, ey))
            painter.drawLine(QPointF(ex, ey - er * 0.55), QPointF(ex, ey + er * 0.55))

        # 5c. Infinite crosshairs in Rectangle drawing mode (from AnnotationEditorPro)
        if self._tool == "rectangle":
            cross_pen = QPen(QColor("#FF6600"), 1, Qt.PenStyle.DashLine)
            cross_pen.setCosmetic(True)
            painter.setPen(cross_pen)
            vis = self.mapToScene(self.viewport().rect()).boundingRect()
            cx, cy = self._cursor_scene.x(), self._cursor_scene.y()
            painter.drawLine(QPointF(vis.left(), cy), QPointF(vis.right(), cy))
            painter.drawLine(QPointF(cx, vis.top()), QPointF(cx, vis.bottom()))

        # 6. Smart Cursor magnifier loupe (drawn in viewport coords)
        if self.loupe_enabled and self._pixmap and not self._pixmap.isNull():
            painter.save()
            painter.resetTransform()
            vx, vy = self._cursor_view.x(), self._cursor_view.y()
            lsize = 118
            lx = vx + 22
            ly = vy - lsize - 16
            if lx + lsize > self.viewport().width() - 8:
                lx = vx - lsize - 22
            if ly < 8:
                ly = vy + 22
            patch_half = 18
            sx = int(self._cursor_scene.x()) - patch_half
            sy = int(self._cursor_scene.y()) - patch_half
            src_rect = QRectF(sx, sy, patch_half * 2, patch_half * 2)
            dst_rect = QRectF(lx, ly, lsize, lsize)
            clip = QPainterPath()
            clip.addRoundedRect(dst_rect, 10, 10)
            painter.setClipPath(clip)
            painter.fillRect(dst_rect, QColor("#0B0D12"))
            painter.drawPixmap(dst_rect, self._pixmap, src_rect)
            # Crosshair
            cx, cy = dst_rect.center().x(), dst_rect.center().y()
            painter.setPen(QPen(QColor(59, 130, 246, 200), 1))
            painter.drawLine(QPointF(dst_rect.left(), cy), QPointF(dst_rect.right(), cy))
            painter.drawLine(QPointF(cx, dst_rect.top()), QPointF(cx, dst_rect.bottom()))
            painter.setClipping(False)
            painter.setPen(QPen(QColor("#3B82F6"), 1.5))
            painter.drawRoundedRect(dst_rect, 10, 10)
            painter.restore()
