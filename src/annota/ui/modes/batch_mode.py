"""Batch Mode UI: No-code visual recipe builder with dry-run diff preview."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from annota.core.batch import BatchStep, run_batch, save_recipe_yaml
from annota.core.safety import BackupStore


class BatchModeWidget(QWidget):
    """Visual batch processor with mandatory dry-run diff preview."""

    dataset_modified = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._root: Optional[Path] = None
        self._backups: Optional[BackupStore] = None
        self._steps: list[BatchStep] = []
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(14)

        hdr = QHBoxLayout()
        t = QLabel("Batch Recipe Builder")
        t.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(t)
        hdr.addStretch()

        btn_save = QPushButton("Save YAML Recipe")
        btn_save.clicked.connect(self._save_yaml)
        btn_dry = QPushButton("Dry-Run Preview")
        btn_dry.clicked.connect(lambda: self._execute(dry_run=True))
        btn_apply = QPushButton("Apply Batch (with Backup)")
        btn_apply.setObjectName("PrimaryBtn")
        btn_apply.clicked.connect(lambda: self._execute(dry_run=False))
        hdr.addWidget(btn_save)
        hdr.addWidget(btn_dry)
        hdr.addWidget(btn_apply)
        lay.addLayout(hdr)

        # Add step bar
        bar = QFrame()
        bar.setObjectName("Card")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 10, 12, 10)
        self.op_combo = QComboBox()
        self.op_combo.addItems([
            "rename_label",
            "delete_label",
            "filter_min_area",
            "strip_image_data",
            "flatten_groups",
            "fix_image_paths",
            "scale_shapes",
        ])
        self.arg1 = QLineEdit()
        self.arg1.setPlaceholderText("from / label / min_area / factor")
        self.arg2 = QLineEdit()
        self.arg2.setPlaceholderText("to (for rename_label)")
        btn_add = QPushButton("+ Add Step")
        btn_add.clicked.connect(self._add_step)
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self._clear_steps)
        bl.addWidget(self.op_combo)
        bl.addWidget(self.arg1, 1)
        bl.addWidget(self.arg2, 1)
        bl.addWidget(btn_add)
        bl.addWidget(btn_clear)
        lay.addWidget(bar)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        left = QFrame()
        left.setObjectName("Card")
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("RECIPE STEPS"))
        self.step_list = QListWidget()
        ll.addWidget(self.step_list)
        cols.addWidget(left, 1)

        right = QFrame()
        right.setObjectName("Card")
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("DRY-RUN DIFF / EXECUTION LOG"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlainText("Add one or more steps above, then click 'Dry-Run Preview' to inspect changes safely.")
        rl.addWidget(self.log)
        cols.addWidget(right, 2)
        lay.addLayout(cols, 1)

    def set_context(self, root: Optional[Path], backups: Optional[BackupStore]) -> None:
        self._root = root
        self._backups = backups

    def _add_step(self) -> None:
        op = self.op_combo.currentText()
        a1 = self.arg1.text().strip()
        a2 = self.arg2.text().strip()
        params = {}
        if op == "rename_label":
            params = {"from": a1, "to": a2}
        elif op == "delete_label":
            params = {"label": a1}
        elif op == "filter_min_area":
            params = {"min_area": float(a1 or 100)}
        elif op == "scale_shapes":
            params = {"factor": float(a1 or 1.0)}
        self._steps.append(BatchStep(op=op, params=params))
        self.step_list.addItem(f"{len(self._steps)}. {op}  {params if params else ''}")
        self.arg1.clear()
        self.arg2.clear()

    def _clear_steps(self) -> None:
        self._steps.clear()
        self.step_list.clear()

    def _execute(self, dry_run: bool) -> None:
        if not self._root:
            QMessageBox.information(self, "No Dataset", "Open a dataset folder first.")
            return
        if not self._steps:
            QMessageBox.information(self, "Empty Recipe", "Add at least one batch step first.")
            return
        if not dry_run:
            ans = QMessageBox.question(
                self,
                "Confirm Batch Execution",
                f"Apply {len(self._steps)} step(s) to {self._root.name}?\nOriginals are backed up in .annota/backups.sqlite.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        res = run_batch(self._root, self._steps, dry_run=dry_run, backup_store=self._backups)
        tag = "DRY-RUN" if dry_run else "APPLIED"
        lines = [
            f"[{tag}] Scanned: {res.files_scanned} files | Changed: {res.files_changed} | Modified shapes: {res.shapes_modified} | Removed: {res.shapes_removed}",
            "-" * 60,
        ]
        lines.extend(res.changes_preview or ["No changes would be made."])
        self.log.setPlainText("\n".join(lines))
        if not dry_run and res.files_changed > 0:
            self.dataset_modified.emit()

    def _save_yaml(self) -> None:
        if not self._steps:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save Batch Recipe", "recipe.yaml", "YAML Files (*.yaml)")
        if out:
            save_recipe_yaml(self._steps, Path(out))
            self.log.setPlainText(f"Saved recipe to {out}")
