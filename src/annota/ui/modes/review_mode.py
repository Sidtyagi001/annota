"""Review Mode UI: Smart Filter bar, annotated thumbnail grid, status verdicts & QC sampling."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from annota.core.filter_lang import filter_entries
from annota.core.formats.labelme import read_labelme
from annota.core.models import ImageEntry, ImageStatus, ProjectConfig
from annota.core.review import qc_sample_verdict, sample_for_qc

_ST_COLORS = {
    ImageStatus.TODO: "#64748B",
    ImageStatus.DONE: "#10B981",
    ImageStatus.FLAGGED: "#F59E0B",
    ImageStatus.REJECTED: "#EF4444",
}


def _render_annotated_thumb(entry: ImageEntry, cfg: ProjectConfig, tw: int = 220, th: int = 140) -> QIcon:
    pm = QPixmap(tw, th)
    pm.fill(QColor("#141821"))
    img = QImage(str(entry.abs_path))
    if img.isNull():
        return QIcon(pm)

    iw, ih = img.width(), img.height()
    sx = tw / max(1, iw)
    sy = th / max(1, ih)
    scale = min(sx, sy)
    dw, dh = int(iw * scale), int(ih * scale)
    ox, oy = (tw - dw) // 2, (th - dh) // 2

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.drawImage(ox, oy, img.scaled(dw, dh, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))

    # Burn in shapes
    jf = entry.abs_path.with_suffix(".json")
    if jf.exists():
        try:
            doc = read_labelme(jf)
            for s in doc.shapes:
                c = QColor(cfg.color_for(s.label))
                p.setPen(QPen(c, 1.6))
                fc = QColor(c)
                fc.setAlpha(48)
                p.setBrush(fc)
                if s.shape_type == "rectangle" and len(s.points) >= 2:
                    x1, y1 = ox + s.points[0][0] * scale, oy + s.points[0][1] * scale
                    x2, y2 = ox + s.points[1][0] * scale, oy + s.points[1][1] * scale
                    p.drawRect(int(min(x1, x2)), int(min(y1, y2)), int(abs(x2 - x1)), int(abs(y2 - y1)))
                elif s.shape_type == "polygon" and len(s.points) >= 3:
                    poly = QPolygonF([QPointF(ox + pt[0] * scale, oy + pt[1] * scale) for pt in s.points])
                    p.drawPolygon(poly)
        except Exception:
            pass

    # Status pill dot
    p.setPen(QColor("#0D0F14"))
    p.setBrush(QColor(_ST_COLORS.get(entry.status, "#64748B")))
    p.drawEllipse(tw - 16, 7, 10, 10)
    p.end()
    return QIcon(pm)


class ReviewModeWidget(QWidget):
    """Virtualized thumbnail review grid with Smart Filter & QC Sampling."""

    open_in_annotate = Signal(str)  # rel_path
    status_changed = Signal(str, str)  # (rel_path, status_value)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[ImageEntry] = []
        self._filtered: list[ImageEntry] = []
        self._cfg = ProjectConfig()
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)

        # Header + Smart Filter
        hdr = QHBoxLayout()
        t = QLabel("Review Grid")
        t.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(t)
        hdr.addSpacing(12)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText('Smart Filter: e.g.  label:car AND status:done   or   shapes>2   or   split:val')
        self.filter_input.textChanged.connect(self.refresh_grid)
        hdr.addWidget(self.filter_input, 1)

        btn_sample = QPushButton("QC Sample (10)")
        btn_sample.clicked.connect(self._run_qc_sample)
        hdr.addWidget(btn_sample)

        btn_reset = QPushButton("Reset")
        btn_reset.clicked.connect(lambda: (self.filter_input.clear(), self.refresh_grid()))
        hdr.addWidget(btn_reset)
        lay.addLayout(hdr)

        # Verdict / count bar
        info_card = QFrame()
        info_card.setObjectName("Card")
        il = QHBoxLayout(info_card)
        il.setContentsMargins(12, 8, 12, 8)
        self.info_label = QLabel("Showing 0 images")
        self.info_label.setObjectName("Secondary")
        il.addWidget(self.info_label)
        il.addStretch()

        for text, st in [("✓ Accept", "done"), ("⚑ Flag", "flagged"), ("✕ Reject", "rejected")]:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, s=st: self._mark_selected(s))
            il.addWidget(b)
        lay.addWidget(info_card)

        # Thumbnail Grid
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setIconSize(QSize(220, 140))
        self.grid.setGridSize(QSize(236, 174))
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setSpacing(8)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.itemDoubleClicked.connect(
            lambda it: self.open_in_annotate.emit(it.data(Qt.ItemDataRole.UserRole))
        )
        lay.addWidget(self.grid, 1)

    def set_context(self, entries: list[ImageEntry], cfg: ProjectConfig) -> None:
        self._entries = entries
        self._cfg = cfg
        self.refresh_grid()

    def refresh_grid(self) -> None:
        self._filtered = filter_entries(self._entries, self.filter_input.text())
        self.grid.clear()
        for entry in self._filtered[:240]:
            icon = _render_annotated_thumb(entry, self._cfg)
            label = f"{Path(entry.rel_path).name}\n{entry.shape_count} shapes • {entry.status.value}"
            it = QListWidgetItem(icon, label)
            it.setData(Qt.ItemDataRole.UserRole, entry.rel_path)
            self.grid.addItem(it)
        self.info_label.setText(f"Showing {len(self._filtered)} of {len(self._entries)} images  •  Double-click to open in Annotate")

    def _mark_selected(self, status_val: str) -> None:
        items = self.grid.selectedItems()
        for it in items:
            rel = it.data(Qt.ItemDataRole.UserRole)
            self.status_changed.emit(rel, status_val)
        self.refresh_grid()

    def _run_qc_sample(self) -> None:
        if not self._entries:
            return
        sample = sample_for_qc(self._entries, n=min(10, len(self._entries)))
        errors = sum(1 for e in sample if e.status in (ImageStatus.FLAGGED, ImageStatus.REJECTED))
        v = qc_sample_verdict(errors, len(sample))
        self.info_label.setText(
            f"QC Sample ({v['sample_size']} imgs): {v['errors']} flagged/rejected "
            f"• Error rate {v['error_rate']*100:.1f}% (95% CI {v['ci_low']*100:.1f}–{v['ci_high']*100:.1f}%) "
            f"• Verdict: {v['verdict']}"
        )
