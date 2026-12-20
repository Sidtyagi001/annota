"""Data Explorer UI: PCA embeddings scatter map, coverage heatmap & class distribution (pure QPainter)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from annota.core.explorer import ExplorerStats, compute_explorer_stats
from annota.core.models import ImageEntry, ProjectConfig


class _ScatterWidget(QWidget):
    point_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(280)
        self._points: list[dict] = []
        self._cfg = ProjectConfig()
        self._screen_pts: list[tuple[float, float, str]] = []

    def set_data(self, points: list[dict], cfg: ProjectConfig) -> None:
        self._points = points
        self._cfg = cfg
        self.update()

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        for sx, sy, rel in self._screen_pts:
            if (sx - pos.x()) ** 2 + (sy - pos.y()) ** 2 <= 81:
                self.point_clicked.emit(rel)
                return

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(16, 28, -16, -16)
        p.fillRect(self.rect(), QColor("#141821"))
        p.setPen(QColor("#94A3B8"))
        f = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        p.setFont(f)
        p.drawText(16, 18, f"EMBEDDINGS MAP (2D PCA)  •  {len(self._points)} images — click dot to open")

        # Grid crosshair
        p.setPen(QPen(QColor("#262D3F"), 1, Qt.PenStyle.DashLine))
        p.drawLine(r.left(), int(r.center().y()), r.right(), int(r.center().y()))
        p.drawLine(int(r.center().x()), r.top(), int(r.center().x()), r.bottom())

        self._screen_pts.clear()
        for pt in self._points:
            x = r.left() + (pt["x"] + 1.0) * 0.5 * r.width()
            y = r.top() + (1.0 - (pt["y"] + 1.0) * 0.5) * r.height()
            col = QColor(self._cfg.color_for(pt["primary_label"]))
            col.setAlpha(225)
            p.setPen(QPen(QColor("#FFFFFF"), 1.0))
            p.setBrush(QBrush(col))
            p.drawEllipse(QPointF(x, y), 6.5, 6.5)
            self._screen_pts.append((x, y, pt["rel_path"]))
        p.end()


class _CoverageHeatmapWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(240)
        self._grid: list[list[float]] = []

    def set_grid(self, grid: list[list[float]]) -> None:
        self._grid = grid
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#141821"))
        p.setPen(QColor("#94A3B8"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.drawText(16, 18, "OBJECT COVERAGE MAP (8×8 Spatial Density)")

        if not self._grid:
            p.end()
            return
        rows = len(self._grid)
        cols = len(self._grid[0])
        r = self.rect().adjusted(16, 30, -16, -16)
        cw = r.width() / cols
        ch = r.height() / rows
        for gy in range(rows):
            for gx in range(cols):
                v = self._grid[gy][gx]
                c = QColor(
                    int(20 + v * 39),
                    int(28 + v * 170),
                    int(44 + v * 202),
                )
                cell = QRectF(r.left() + gx * cw + 1, r.top() + gy * ch + 1, cw - 2, ch - 2)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawRoundedRect(cell, 4, 4)
        p.end()


class _ClassBarsWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(180)
        self._counts: dict[str, int] = {}
        self._cfg = ProjectConfig()

    def set_data(self, counts: dict[str, int], cfg: ProjectConfig) -> None:
        self._counts = counts
        self._cfg = cfg
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#141821"))
        p.setPen(QColor("#94A3B8"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.drawText(16, 18, "CLASS DISTRIBUTION")

        if not self._counts:
            p.end()
            return
        max_v = max(1, max(self._counts.values()))
        y = 36
        bar_max_w = max(40, self.width() - 180)
        for lb, cnt in list(self._counts.items())[:10]:
            p.setPen(QColor("#E2E8F0"))
            p.drawText(16, y + 14, lb[:14])
            bw = (cnt / max_v) * bar_max_w
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self._cfg.color_for(lb)))
            p.drawRoundedRect(QRectF(126, y + 3, max(4, bw), 14), 4, 4)
            p.setPen(QColor("#94A3B8"))
            p.drawText(int(134 + bw), y + 14, str(cnt))
            y += 24
        p.end()


class ExplorerModeWidget(QWidget):
    """FiftyOne-inspired visual Data Explorer."""

    open_in_annotate = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[ImageEntry] = []
        self._cfg = ProjectConfig()
        self._stats: Optional[ExplorerStats] = None
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(14)

        hdr = QHBoxLayout()
        t = QLabel("Data Explorer")
        t.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(t)
        self.sub_lbl = QLabel("Embeddings map, spatial coverage & class balance.")
        self.sub_lbl.setObjectName("Secondary")
        hdr.addSpacing(12)
        hdr.addWidget(self.sub_lbl)
        hdr.addStretch()
        btn_refresh = QPushButton("Compute Explorer")
        btn_refresh.setObjectName("PrimaryBtn")
        btn_refresh.clicked.connect(self.refresh)
        hdr.addWidget(btn_refresh)
        lay.addLayout(hdr)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)
        self.scatter = _ScatterWidget()
        self.scatter.point_clicked.connect(self.open_in_annotate.emit)
        sc_card = QFrame()
        sc_card.setObjectName("Card")
        sl = QVBoxLayout(sc_card)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.addWidget(self.scatter)
        top_row.addWidget(sc_card, 3)

        self.heatmap = _CoverageHeatmapWidget()
        hm_card = QFrame()
        hm_card.setObjectName("Card")
        hl = QVBoxLayout(hm_card)
        hl.setContentsMargins(4, 4, 4, 4)
        hl.addWidget(self.heatmap)
        top_row.addWidget(hm_card, 2)
        lay.addLayout(top_row, 2)

        self.bars = _ClassBarsWidget()
        b_card = QFrame()
        b_card.setObjectName("Card")
        bl = QVBoxLayout(b_card)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.addWidget(self.bars)
        lay.addWidget(b_card, 1)

    def set_context(self, entries: list[ImageEntry], cfg: ProjectConfig) -> None:
        self._entries = entries
        self._cfg = cfg

    def refresh(self) -> None:
        if not self._entries:
            return
        self._stats = compute_explorer_stats(self._entries)
        self.scatter.set_data(self._stats.points_2d, self._cfg)
        self.heatmap.set_grid(self._stats.coverage_grid)
        self.bars.set_data(self._stats.label_counts, self._cfg)
        self.sub_lbl.setText(
            f"{self._stats.total_images} images  •  {self._stats.total_shapes} shapes  •  {len(self._stats.label_counts)} classes"
        )
