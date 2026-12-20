"""QC Mode UI: Health Score, ranked issues table, jump-to-image, auto-fix & HTML export."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from annota.core.formats.labelme import read_labelme, write_labelme
from annota.core.geometry import fix_invalid_polygon
from annota.core.models import ImageEntry, ProjectConfig
from annota.core.qc import QCIssue, QCReport, export_qc_html, run_qc
from annota.core.safety import BackupStore


class QCModeWidget(QWidget):
    """Automated Dataset Health & Quality Control Studio."""

    jump_to_image = Signal(str, str)  # (rel_path, shape_uid)
    report_updated = Signal(int)  # health_score
    dataset_modified = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[ImageEntry] = []
        self._cfg = ProjectConfig()
        self._backups: Optional[BackupStore] = None
        self._root: Optional[Path] = None
        self._report: Optional[QCReport] = None
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(14)

        # Top header
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel("Dataset QC Engine")
        t.setStyleSheet("font-size: 20px; font-weight: 800;")
        sub = QLabel("Auto-detect broken JSON, typos, tiny boxes, self-intersections, blur & train/val/test leakage.")
        sub.setObjectName("Secondary")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        hdr.addLayout(title_box)
        hdr.addStretch()

        self.btn_fix_typos = QPushButton("Fix Typos")
        self.btn_fix_typos.setEnabled(False)
        self.btn_fix_typos.clicked.connect(self._fix_all_typos)

        self.btn_export = QPushButton("Export HTML Report")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self._export_html)

        self.btn_run = QPushButton("Run QC Scan")
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.clicked.connect(self.run_scan)

        hdr.addWidget(self.btn_fix_typos)
        hdr.addWidget(self.btn_export)
        hdr.addWidget(self.btn_run)
        lay.addLayout(hdr)

        # KPI Row
        krow = QHBoxLayout()
        krow.setSpacing(12)
        self.card_score = self._kpi("HEALTH SCORE", "—")
        self.card_crit = self._kpi("CRITICAL / HIGH", "0")
        self.card_med = self._kpi("MEDIUM / LOW", "0")
        self.card_shapes = self._kpi("SHAPES SCANNED", "0")
        for c in (self.card_score, self.card_crit, self.card_med, self.card_shapes):
            krow.addWidget(c)
        lay.addLayout(krow)

        # Issues table
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Severity", "Code", "Image", "Message", "Suggested Fix"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        lay.addWidget(self.table, 1)

        hint = QLabel("Tip: Double-click any issue row to jump straight to that image and shape in Annotate mode.")
        hint.setObjectName("Muted")
        lay.addWidget(hint)

    def _kpi(self, title: str, val: str) -> QFrame:
        f = QFrame()
        f.setObjectName("Card")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        tl = QLabel(title)
        tl.setObjectName("SectionTitle")
        vl = QLabel(val)
        vl.setObjectName("Val")
        vl.setStyleSheet("font-size: 24px; font-weight: 800;")
        v.addWidget(tl)
        v.addWidget(vl)
        return f

    def set_context(
        self,
        root: Optional[Path],
        entries: list[ImageEntry],
        cfg: ProjectConfig,
        backups: Optional[BackupStore],
    ) -> None:
        self._root = root
        self._entries = entries
        self._cfg = cfg
        self._backups = backups

    def run_scan(self) -> None:
        if not self._entries:
            return
        self._report = run_qc(self._entries, self._cfg)
        rep = self._report
        sev = rep.counts_by_severity()

        sv = self.card_score.findChild(QLabel, "Val")
        sv.setText(f"{rep.health_score}/100")
        col = "#10B981" if rep.health_score >= 85 else ("#F59E0B" if rep.health_score >= 60 else "#EF4444")
        sv.setStyleSheet(f"font-size: 24px; font-weight: 800; color: {col};")
        self.card_crit.findChild(QLabel, "Val").setText(str(sev["critical"] + sev["high"]))
        self.card_med.findChild(QLabel, "Val").setText(str(sev["medium"] + sev["low"]))
        self.card_shapes.findChild(QLabel, "Val").setText(str(rep.total_shapes))

        sev_colors = {
            "critical": QColor("#EF4444"),
            "high": QColor("#F97316"),
            "medium": QColor("#F59E0B"),
            "low": QColor("#94A3B8"),
        }

        self.table.setRowCount(len(rep.issues))
        for row, it in enumerate(rep.issues):
            s_item = QTableWidgetItem(it.severity.upper())
            s_item.setForeground(sev_colors.get(it.severity, QColor("#94A3B8")))
            self.table.setItem(row, 0, s_item)
            self.table.setItem(row, 1, QTableWidgetItem(it.code))
            self.table.setItem(row, 2, QTableWidgetItem(it.rel_path))
            self.table.setItem(row, 3, QTableWidgetItem(it.message))
            self.table.setItem(row, 4, QTableWidgetItem(it.fix_hint))

        self.btn_export.setEnabled(True)
        self.btn_fix_typos.setEnabled(bool(rep.typo_map))
        if rep.typo_map:
            self.btn_fix_typos.setText(f"Fix {len(rep.typo_map)} Typo(s)")
        else:
            self.btn_fix_typos.setText("Fix Typos")
        self.report_updated.emit(rep.health_score)

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        if self._report and 0 <= row < len(self._report.issues):
            it = self._report.issues[row]
            if it.rel_path != "*dataset*":
                self.jump_to_image.emit(it.rel_path, it.shape_uid)

    def _fix_all_typos(self) -> None:
        if not self._report or not self._report.typo_map:
            return
        mapping = self._report.typo_map
        preview = "\n".join(f"  '{k}'  →  '{v}'" for k, v in mapping.items())
        ans = QMessageBox.question(
            self,
            "Confirm Label Rename",
            f"Rename these likely typo labels across the dataset (backups saved automatically)?\n\n{preview}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        changed_files = 0
        for entry in self._entries:
            jf = entry.abs_path.with_suffix(".json")
            if not jf.exists():
                continue
            try:
                doc = read_labelme(jf)
                dirty = False
                for s in doc.shapes:
                    if s.label in mapping:
                        s.label = mapping[s.label]
                        dirty = True
                if dirty:
                    write_labelme(doc, jf, backup_store=self._backups, base_dir=self._root, check_external=False, backup_reason="qc_fix_typo")
                    changed_files += 1
            except Exception:
                continue
        QMessageBox.information(self, "Typos Fixed", f"Updated {changed_files} annotation file(s).")
        self.dataset_modified.emit()
        self.run_scan()

    def _export_html(self) -> None:
        if not self._report:
            return
        default = str((self._root / "qc_report.html") if self._root else Path("qc_report.html"))
        out, _ = QFileDialog.getSaveFileName(self, "Export QC HTML Report", default, "HTML Files (*.html)")
        if out:
            export_qc_html(self._report, Path(out), dataset_name=self._root.name if self._root else "Dataset")
            QMessageBox.information(self, "Report Exported", f"Saved QC report to:\n{out}")
