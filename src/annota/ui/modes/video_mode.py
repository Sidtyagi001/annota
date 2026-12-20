"""Video & Sequence Studio: Timeline scrubber, keyframe preview, onion-skin & Dataset Cinema."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from annota.core.models import ImageEntry


class VideoModeWidget(QWidget):
    """Sequence scrubber & Dataset Cinema rapid eyeball-QC player."""

    jump_to_annotate = Signal(str)
    flag_image = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[ImageEntry] = []
        self._idx = 0
        self._playing = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step_next)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        t = QLabel("Video & Dataset Cinema")
        t.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(t)
        self.info_lbl = QLabel("Scrub sequences or auto-play for rapid eyeball QC.")
        self.info_lbl.setObjectName("Secondary")
        hdr.addSpacing(12)
        hdr.addWidget(self.info_lbl)
        hdr.addStretch()

        btn_open = QPushButton("Edit Frame in Annotate")
        btn_open.clicked.connect(self._open_current)
        btn_flag = QPushButton("⚑ Flag Frame (X)")
        btn_flag.clicked.connect(self._flag_current)
        hdr.addWidget(btn_flag)
        hdr.addWidget(btn_open)
        lay.addLayout(hdr)

        # Viewer card
        frame_card = QFrame()
        frame_card.setObjectName("Card")
        fv = QVBoxLayout(frame_card)
        self.viewer = QLabel("No frames loaded")
        self.viewer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.viewer.setMinimumHeight(420)
        fv.addWidget(self.viewer, 1)
        lay.addWidget(frame_card, 1)

        # Timeline controls
        ctrl = QFrame()
        ctrl.setObjectName("Card")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(12, 10, 12, 10)

        self.btn_play = QPushButton("▶ Play Cinema")
        self.btn_play.setObjectName("PrimaryBtn")
        self.btn_play.clicked.connect(self._toggle_play)
        cl.addWidget(self.btn_play)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimum(0)
        self.slider.setMaximum(0)
        self.slider.valueChanged.connect(self._show_frame)
        cl.addWidget(self.slider, 1)

        self.frame_lbl = QLabel("0 / 0")
        self.frame_lbl.setObjectName("Badge")
        cl.addWidget(self.frame_lbl)
        lay.addWidget(ctrl)

    def set_context(self, entries: list[ImageEntry]) -> None:
        self._entries = entries
        self._idx = 0
        self.slider.setMaximum(max(0, len(entries) - 1))
        self.slider.setValue(0)
        if entries:
            self._show_frame(0)

    def _show_frame(self, idx: int) -> None:
        if not self._entries or idx < 0 or idx >= len(self._entries):
            return
        self._idx = idx
        entry = self._entries[idx]
        pm = QPixmap(str(entry.abs_path))
        if not pm.isNull():
            scaled = pm.scaled(self.viewer.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.viewer.setPixmap(scaled)
        self.frame_lbl.setText(f"{idx + 1} / {len(self._entries)}")
        self.info_lbl.setText(f"{Path(entry.rel_path).name}  •  {entry.shape_count} shapes  •  {entry.status.value}")

    def _toggle_play(self) -> None:
        self._playing = not self._playing
        if self._playing:
            self.btn_play.setText("❚❚ Pause")
            self._timer.start(650)
        else:
            self.btn_play.setText("▶ Play Cinema")
            self._timer.stop()

    def _step_next(self) -> None:
        if not self._entries:
            return
        nxt = (self._idx + 1) % len(self._entries)
        self.slider.setValue(nxt)

    def _open_current(self) -> None:
        if self._entries and 0 <= self._idx < len(self._entries):
            self.jump_to_annotate.emit(self._entries[self._idx].rel_path)

    def _flag_current(self) -> None:
        if self._entries and 0 <= self._idx < len(self._entries):
            self.flag_image.emit(self._entries[self._idx].rel_path)
            self.info_lbl.setText(f"Flagged {Path(self._entries[self._idx].rel_path).name}!")
