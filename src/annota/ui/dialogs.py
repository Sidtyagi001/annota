"""Dialogs for Time Machine backups and Format Converter (YOLO / COCO / VOC / CSV)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from annota.core.formats.convert import export_coco, export_csv, export_voc, export_yolo
from annota.core.models import ImageEntry
from annota.core.pro_tools import run_motion_quality_report
from annota.core.safety import BackupStore, atomic_write_bytes


class TimeMachineDialog(QDialog):
    """Browse compressed, deduplicated backup snapshots and restore any past version."""

    def __init__(self, backups: BackupStore, root: Path, rel_path: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ANNOTA — Time Machine")
        self.resize(620, 400)
        self._backups = backups
        self._root = root
        self.restored = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        stats = backups.stats()
        hdr = QLabel(
            f"Backup Store: {stats['snapshots']} snapshots  •  {stats['blobs']} unique blobs  "
            f"({stats['compressed_bytes']/1024:.1f} KB compressed)"
        )
        hdr.setObjectName("Secondary")
        lay.addWidget(hdr)

        self.list_widget = QListWidget()
        snaps = backups.list_snapshots(rel_path=rel_path, limit=100)
        for sn in snaps:
            ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(sn["created_at"]))
            it = QListWidgetItem(f"#{sn['id']}  {ts}  [{sn['reason']}]  {sn['rel_path']}  ({sn['size_raw']} B)")
            it.setData(Qt.ItemDataRole.UserRole, sn)
            self.list_widget.addItem(it)
        if not snaps:
            self.list_widget.addItem(QListWidgetItem("No backups recorded yet. Save changes to create snapshots."))
        lay.addWidget(self.list_widget, 1)

        row = QHBoxLayout()
        row.addStretch()
        btn_restore = QPushButton("Restore Selected Snapshot")
        btn_restore.setObjectName("PrimaryBtn")
        btn_restore.clicked.connect(self._restore)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        row.addWidget(btn_restore)
        row.addWidget(btn_close)
        lay.addLayout(row)

    def _restore(self) -> None:
        it = self.list_widget.currentItem()
        if not it:
            return
        sn = it.data(Qt.ItemDataRole.UserRole)
        if not sn:
            return
        raw = self._backups.get_snapshot_bytes(sn["id"])
        if raw is None:
            return
        target = self._root / sn["rel_path"]
        atomic_write_bytes(target, raw, backup_store=self._backups, base_dir=self._root, backup_reason="time_machine_restore")
        self.restored = True
        QMessageBox.information(self, "Restored", f"Restored {sn['rel_path']} to snapshot #{sn['id']}.")
        self.accept()


class ExportFormatDialog(QDialog):
    """One-click export to YOLO (det/seg), COCO JSON, Pascal VOC XML, or CSV."""

    def __init__(self, root: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ANNOTA — Export Dataset Format")
        self.resize(440, 220)
        self._root = root

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(12)

        lay.addWidget(QLabel("Choose target export format:"))
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItems([
            "YOLO Detection (txt + data.yaml)",
            "YOLO Segmentation (polygon txt + data.yaml)",
            "COCO JSON",
            "Pascal VOC XML",
            "CSV Bounding Boxes",
        ])
        lay.addWidget(self.fmt_combo)

        row = QHBoxLayout()
        row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_go = QPushButton("Export…")
        btn_go.setObjectName("PrimaryBtn")
        btn_go.clicked.connect(self._export)
        row.addWidget(btn_cancel)
        row.addWidget(btn_go)
        lay.addLayout(row)

    def _export(self) -> None:
        idx = self.fmt_combo.currentIndex()
        try:
            if idx in (0, 1, 3):
                out_dir = QFileDialog.getExistingDirectory(self, "Choose Output Directory")
                if not out_dir:
                    return
                if idx == 0:
                    res = export_yolo(self._root, Path(out_dir), segmentation=False)
                elif idx == 1:
                    res = export_yolo(self._root, Path(out_dir), segmentation=True)
                else:
                    res = export_voc(self._root, Path(out_dir))
            elif idx == 2:
                out, _ = QFileDialog.getSaveFileName(self, "Save COCO JSON", "annotations_coco.json", "JSON (*.json)")
                if not out:
                    return
                res = export_coco(self._root, Path(out))
            else:
                out, _ = QFileDialog.getSaveFileName(self, "Save CSV", "annotations.csv", "CSV (*.csv)")
                if not out:
                    return
                res = export_csv(self._root, Path(out))
            QMessageBox.information(self, "Export Complete", f"Export succeeded!\n\n{res}")
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))


class LabelPickerDialog(QDialog):
    """Quick searchable label picker (Ctrl+E) ported from AnnotationEditorPro."""

    def __init__(self, existing_labels: list[str], title: str = "Change Label", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(340, 380)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        lay.addWidget(QLabel("Class Name:"))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Type new label or pick below...")
        lay.addWidget(self.edit)

        lay.addWidget(QLabel("Existing Classes:"))
        self.list_widget = QListWidget()
        self.list_widget.addItems(sorted(set(existing_labels)))
        self.list_widget.itemClicked.connect(lambda it: self.edit.setText(it.text()))
        self.list_widget.itemDoubleClicked.connect(lambda it: (self.edit.setText(it.text()), self.accept()))
        lay.addWidget(self.list_widget, 1)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        self.edit.setFocus()

    def get_label(self) -> str:
        return self.edit.text().strip()


class MotionQualityDialog(QDialog):
    """Frame-to-frame Data Quality / Motion Complexity assessment dialog."""

    def __init__(self, entries: list[ImageEntry], parent=None):
        super().__init__(parent)
        self.setWindowTitle("ANNOTA — Data Quality / Motion Complexity")
        self.resize(560, 420)
        self._entries = entries

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        grid = QGridLayout()
        grid.addWidget(QLabel("Basic Max Changes:"), 0, 0)
        self.spin_basic = QSpinBox()
        self.spin_basic.setRange(1, 500)
        self.spin_basic.setValue(8)
        grid.addWidget(self.spin_basic, 0, 1)

        grid.addWidget(QLabel("Average Max Changes:"), 1, 0)
        self.spin_avg = QSpinBox()
        self.spin_avg.setRange(1, 1000)
        self.spin_avg.setValue(25)
        grid.addWidget(self.spin_avg, 1, 1)

        grid.addWidget(QLabel("Complex Threshold (%):"), 2, 0)
        self.spin_comp = QDoubleSpinBox()
        self.spin_comp.setRange(1.0, 100.0)
        self.spin_comp.setValue(55.0)
        grid.addWidget(self.spin_comp, 2, 1)
        lay.addLayout(grid)

        self.report_box = QPlainTextEdit()
        self.report_box.setReadOnly(True)
        lay.addWidget(self.report_box, 1)

        row = QHBoxLayout()
        btn_run = QPushButton("Run Assessment")
        btn_run.setObjectName("PrimaryBtn")
        btn_run.clicked.connect(self._run)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        row.addStretch()
        row.addWidget(btn_run)
        row.addWidget(btn_close)
        lay.addLayout(row)

        self._run()

    def _run(self) -> None:
        rep = run_motion_quality_report(
            self._entries,
            t_basic=self.spin_basic.value(),
            t_avg=self.spin_avg.value(),
            t_comp_thresh=self.spin_comp.value(),
        )
        txt = (
            "==== DATASET MOTION QUALITY REPORT ====\n\n"
            f"Total Valid Transitions: {rep['total_transitions']}\n"
            f"Files with Errors:       {rep['errors']}\n\n"
            "-- CATEGORY COUNTS --\n"
            f"Basic   (<= {self.spin_basic.value()}): {rep['basic']}\n"
            f"Average (<= {self.spin_avg.value()}): {rep['average']}\n"
            f"Complex (>  {self.spin_avg.value()}): {rep['complex']}\n\n"
            f"Overall Perception: {rep['remark']}\n\n"
            "==== FINAL VERDICT ====\n"
            f"{rep['verdict']}\n"
        )
        self.report_box.setPlainText(txt)
