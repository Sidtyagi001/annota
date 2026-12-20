"""Bottom thumbnail filmstrip with lazy loading and status dots."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from annota.core.models import ImageEntry, ImageStatus

_STATUS_COLOR = {
    ImageStatus.TODO: "#64748B",
    ImageStatus.DONE: "#10B981",
    ImageStatus.FLAGGED: "#F59E0B",
    ImageStatus.REJECTED: "#EF4444",
}


def _make_thumb(path: Path, status: ImageStatus, tw: int = 92, th: int = 58) -> QIcon:
    pm = QPixmap(tw, th)
    pm.fill(QColor("#141821"))
    img = QImage(str(path))
    if not img.isNull():
        scaled = img.scaled(tw, th, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.FastTransformation)
        x = (scaled.width() - tw) // 2
        y = (scaled.height() - th) // 2
        p = QPainter(pm)
        p.drawImage(0, 0, scaled, x, y, tw, th)
        # Status dot badge top-right
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor("#0D0F14"))
        p.setBrush(QColor(_STATUS_COLOR.get(status, "#64748B")))
        p.drawEllipse(tw - 13, 5, 8, 8)
        p.end()
    return QIcon(pm)


class FilmstripBar(QFrame):
    """Horizontal thumbnail strip with lazy icon generation."""

    image_selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Filmstrip")
        self.setFixedHeight(104)
        self._entries: list[ImageEntry] = []
        self._loaded_thumbs: set[int] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(2)

        hdr = QHBoxLayout()
        self.title_label = QLabel("FILMSTRIP")
        self.title_label.setObjectName("SectionTitle")
        self.count_label = QLabel("0 images")
        self.count_label.setObjectName("Muted")
        hdr.addWidget(self.title_label)
        hdr.addStretch()
        hdr.addWidget(self.count_label)
        layout.addLayout(hdr)

        self.list_widget = QListWidget()
        self.list_widget.setViewMode(QListView.ViewMode.IconMode)
        self.list_widget.setFlow(QListView.Flow.LeftToRight)
        self.list_widget.setWrapping(False)
        self.list_widget.setIconSize(QSize(92, 58))
        self.list_widget.setGridSize(QSize(102, 74))
        self.list_widget.setSpacing(3)
        self.list_widget.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_widget.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.setFrameShape(QFrame.Shape.NoFrame)
        self.list_widget.currentRowChanged.connect(self._on_row_changed)
        layout.addWidget(self.list_widget)

    def set_entries(self, entries: list[ImageEntry], current_idx: int = 0) -> None:
        self._entries = entries
        self._loaded_thumbs.clear()
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        self.count_label.setText(f"{len(entries)} images")

        # Placeholder icon
        placeholder = QPixmap(92, 58)
        placeholder.fill(QColor("#181C26"))
        ph_icon = QIcon(placeholder)

        for i, entry in enumerate(entries):
            name = Path(entry.rel_path).name
            short = name if len(name) <= 13 else name[:10] + "…"
            item = QListWidgetItem(ph_icon, short)
            item.setToolTip(f"{entry.rel_path}\n{entry.shape_count} shapes • {entry.status.value}")
            self.list_widget.addItem(item)

        if 0 <= current_idx < len(entries):
            self.list_widget.setCurrentRow(current_idx)
        self.list_widget.blockSignals(False)
        self.ensure_visible_thumbs(current_idx)

    def ensure_visible_thumbs(self, center_idx: int, radius: int = 18) -> None:
        start = max(0, center_idx - radius)
        end = min(len(self._entries), center_idx + radius + 1)
        for i in range(start, end):
            if i in self._loaded_thumbs:
                continue
            item = self.list_widget.item(i)
            if item is None:
                continue
            entry = self._entries[i]
            item.setIcon(_make_thumb(entry.abs_path, entry.status))
            self._loaded_thumbs.add(i)

    def refresh_entry(self, idx: int) -> None:
        if 0 <= idx < len(self._entries):
            item = self.list_widget.item(idx)
            if item is not None:
                entry = self._entries[idx]
                item.setIcon(_make_thumb(entry.abs_path, entry.status))
                item.setToolTip(f"{entry.rel_path}\n{entry.shape_count} shapes • {entry.status.value}")
                self._loaded_thumbs.add(idx)

    def set_current_index(self, idx: int) -> None:
        if 0 <= idx < self.list_widget.count():
            self.list_widget.blockSignals(True)
            self.list_widget.setCurrentRow(idx)
            self.list_widget.scrollToItem(self.list_widget.item(idx))
            self.list_widget.blockSignals(False)
            self.ensure_visible_thumbs(idx)

    def _on_row_changed(self, row: int) -> None:
        if row >= 0:
            self.ensure_visible_thumbs(row)
            self.image_selected.emit(row)
