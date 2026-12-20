"""Health Board Home Screen: recent projects, health score, counts, next actions."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class HomeScreen(QWidget):
    """Welcoming Health Board landing screen."""

    open_folder_clicked = Signal()
    generate_demo_clicked = Signal()
    recent_selected = Signal(str)
    go_mode_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(42, 34, 42, 34)
        root.setSpacing(22)

        # Header
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel("ANNOTA Studio")
        t.setStyleSheet("font-size: 26px; font-weight: 800; letter-spacing: 0.5px;")
        sub = QLabel("Offline-first computer-vision annotation, boolean geometry & dataset-QC studio.")
        sub.setObjectName("Secondary")
        sub.setStyleSheet("font-size: 13px;")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        hdr.addLayout(title_box)
        hdr.addStretch()

        demo_btn = QPushButton("Open Demo Dataset")
        demo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        demo_btn.clicked.connect(self.generate_demo_clicked.emit)
        open_btn = QPushButton("Open Folder…")
        open_btn.setObjectName("PrimaryBtn")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(self.open_folder_clicked.emit)
        hdr.addWidget(demo_btn)
        hdr.addWidget(open_btn)
        root.addLayout(hdr)

        # KPI Cards
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(14)
        self.kpi_health = self._kpi_card("HEALTH SCORE", "—", "Run QC to score")
        self.kpi_total = self._kpi_card("IMAGES", "0", "Drag-drop folder anywhere")
        self.kpi_done = self._kpi_card("DONE", "0", "Ready for export")
        self.kpi_flagged = self._kpi_card("FLAGGED / TODO", "0", "Needs attention")
        kpi_grid.addWidget(self.kpi_health, 0, 0)
        kpi_grid.addWidget(self.kpi_total, 0, 1)
        kpi_grid.addWidget(self.kpi_done, 0, 2)
        kpi_grid.addWidget(self.kpi_flagged, 0, 3)
        root.addLayout(kpi_grid)

        # Two columns: Recent projects | Quick Actions
        cols = QHBoxLayout()
        cols.setSpacing(18)

        rec_card = QFrame()
        rec_card.setObjectName("Card")
        rl = QVBoxLayout(rec_card)
        rl.setContentsMargins(16, 14, 16, 14)
        r_hdr = QLabel("RECENT PROJECTS")
        r_hdr.setObjectName("SectionTitle")
        rl.addWidget(r_hdr)
        self.recent_list = QListWidget()
        self.recent_list.setFrameShape(QFrame.Shape.NoFrame)
        self.recent_list.itemActivated.connect(
            lambda it: self.recent_selected.emit(it.data(Qt.ItemDataRole.UserRole))
        )
        self.recent_list.itemClicked.connect(
            lambda it: self.recent_selected.emit(it.data(Qt.ItemDataRole.UserRole))
        )
        rl.addWidget(self.recent_list)
        cols.addWidget(rec_card, 3)

        act_card = QFrame()
        act_card.setObjectName("Card")
        al = QVBoxLayout(act_card)
        al.setContentsMargins(16, 14, 16, 14)
        al.setSpacing(8)
        a_hdr = QLabel("WHAT SHOULD I DO NEXT?")
        a_hdr.setObjectName("SectionTitle")
        al.addWidget(a_hdr)
        self.suggestions = QLabel("Open a folder or launch the Demo Dataset to start annotating in under 5 minutes.")
        self.suggestions.setObjectName("Secondary")
        self.suggestions.setWordWrap(True)
        al.addWidget(self.suggestions)
        al.addSpacing(6)
        for label, mode in [
            ("→ Jump to Annotate Studio", "annotate"),
            ("→ Run Dataset Health QC", "qc"),
            ("→ Open Review Grid", "review"),
            ("→ Explore Embeddings && Stats", "explorer"),
            ("→ Build a Batch Recipe", "batch"),
        ]:
            b = QPushButton(label)
            b.setStyleSheet("text-align: left; padding: 8px 12px;")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, m=mode: self.go_mode_clicked.emit(m))
            al.addWidget(b)
        al.addStretch()
        cols.addWidget(act_card, 2)

        root.addLayout(cols, 1)

    def _kpi_card(self, title: str, value: str, sub: str) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(3)
        tl = QLabel(title)
        tl.setObjectName("SectionTitle")
        vl = QLabel(value)
        vl.setObjectName("KpiValue")
        vl.setStyleSheet("font-size: 28px; font-weight: 800;")
        sl = QLabel(sub)
        sl.setObjectName("Muted")
        lay.addWidget(tl)
        lay.addWidget(vl)
        lay.addWidget(sl)
        return card

    def update_state(
        self,
        recent: list[str],
        counts: dict[str, int] | None = None,
        health_score: int | None = None,
    ) -> None:
        self.recent_list.clear()
        for p in recent:
            name = Path(p).name or p
            it = QListWidgetItem(f"📁  {name}   —   {p}")
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.recent_list.addItem(it)

        if counts:
            self.kpi_total.findChild(QLabel, "KpiValue").setText(str(counts.get("total", 0)))
            self.kpi_done.findChild(QLabel, "KpiValue").setText(str(counts.get("done", 0)))
            todo_flag = counts.get("todo", 0) + counts.get("flagged", 0) + counts.get("rejected", 0)
            self.kpi_flagged.findChild(QLabel, "KpiValue").setText(str(todo_flag))
            if todo_flag > 0:
                self.suggestions.setText(
                    f"You have {counts.get('todo', 0)} unlabeled and {counts.get('flagged', 0)} flagged images. "
                    "Continue annotating or run QC to catch typos, tiny boxes, and split leakage."
                )
            else:
                self.suggestions.setText("All images are labeled! Run QC to verify dataset health and export.")

        if health_score is not None:
            v = self.kpi_health.findChild(QLabel, "KpiValue")
            v.setText(f"{health_score}/100")
            col = "#10B981" if health_score >= 85 else ("#F59E0B" if health_score >= 60 else "#EF4444")
            v.setStyleSheet(f"font-size: 28px; font-weight: 800; color: {col};")
