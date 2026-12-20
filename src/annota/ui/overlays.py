"""Overlays & friendly dialogs: Shortcut Cheat-Sheet (?), First-Run Tour, Crash Dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)


class ShortcutCheatSheet(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ANNOTA — Keyboard Shortcuts")
        self.resize(620, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Keyboard Shortcuts")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(8)
        shortcuts = [
            ("Ctrl+O", "Open dataset folder"),
            ("Ctrl+S", "Save annotations (atomic)"),
            ("Ctrl+K", "Command palette"),
            ("Ctrl+Z / Ctrl+Shift+Z", "Undo / Redo"),
            ("V", "Select / move / edit vertices"),
            ("P", "Polygon tool"),
            ("R", "Rectangle tool"),
            ("C / E", "Circle / Ellipse tool"),
            ("L / Shift+L", "Line / Polyline tool"),
            ("K", "Point / Keypoint tool"),
            ("Q", "Freehand Lasso (auto-simplify)"),
            ("S", "Split polygon cutting line"),
            ("A / D", "Previous / Next image"),
            ("Ctrl+Enter", "Mark Done & advance"),
            ("F", "Flag image for review"),
            ("Z", "Toggle magnifier loupe"),
            ("G", "Toggle ghost layer"),
            ("0", "Fit image to view"),
            ("Alt+Drag / Mid-Drag", "Pan canvas"),
            ("Arrow / Shift+Arrow", "Nudge shape 1px / 10px"),
            ("Ctrl+Shift+T", "Toggle Dark / Light theme"),
            ("Ctrl+Alt+M", "Cycle studio mode"),
            ("?", "Show this cheat-sheet"),
            ("F1", "Help & quick tour"),
        ]
        for idx, (key, desc) in enumerate(shortcuts):
            k_lbl = QLabel(key)
            k_lbl.setObjectName("Badge")
            d_lbl = QLabel(desc)
            d_lbl.setObjectName("Secondary")
            col = (idx // 12) * 2
            row = idx % 12
            grid.addWidget(k_lbl, row, col)
            grid.addWidget(d_lbl, row, col + 1)
        layout.addLayout(grid)

        layout.addStretch()
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


class CrashReportDialog(QDialog):
    def __init__(self, message: str, log_path: str, tb_text: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ANNOTA — Unexpected Error")
        self.resize(580, 380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        hdr = QLabel("Something went wrong, but your annotations were safeguarded.")
        hdr.setStyleSheet("font-size: 14px; font-weight: 700;")
        hdr.setWordWrap(True)
        layout.addWidget(hdr)

        sub = QLabel(f"Crash log saved to:\n{log_path}\n\n{message}")
        sub.setObjectName("Secondary")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        tb = QPlainTextEdit()
        tb.setReadOnly(True)
        tb.setPlainText(tb_text)
        layout.addWidget(tb)

        row = QHBoxLayout()
        row.addStretch()
        ok = QPushButton("Continue Working")
        ok.setObjectName("PrimaryBtn")
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        layout.addLayout(row)


class QuickTourDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to ANNOTA")
        self.resize(520, 340)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Ready in 5 Minutes")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        layout.addWidget(title)

        body = QLabel(
            "<b>1. Open or drag-drop a dataset folder</b><br/>"
            "ANNOTA auto-detects Labelme JSON, YOLO, COCO, VOC, or raw images.<br/><br/>"
            "<b>2. Annotate with precision</b><br/>"
            "Pick <b>P</b> (Polygon), <b>R</b> (Rectangle), <b>Q</b> (Lasso), or <b>S</b> (Split). "
            "Magnetic snapping keeps adjacent borders gap-free.<br/><br/>"
            "<b>3. Power Boolean Toolkit</b><br/>"
            "Select 2+ shapes and click <b>Union</b>, <b>Subtract</b>, <b>Intersect</b>, or <b>XOR</b>.<br/><br/>"
            "<b>4. Never lose work</b><br/>"
            "Every save is atomic with compressed deduplicated backups and Time Machine history.<br/><br/>"
            "<b>5. Switch studio modes</b><br/>"
            "Use the top tabs (or <b>Ctrl+Alt+M</b>) for <b>Review</b>, <b>QC</b>, <b>Explorer</b>, <b>Batch</b>, and <b>Video</b>. "
            "Press <b>Ctrl+K</b> anytime to search commands."
        )
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(body)

        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        btn = QPushButton("Get Started")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self.accept)
        row.addWidget(btn)
        layout.addLayout(row)
