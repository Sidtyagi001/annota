"""Ctrl+K searchable command palette (VS Code / Linear style)."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)


class CommandPalette(QDialog):
    """Searchable modal launcher for every action in ANNOTA."""

    def __init__(self, commands: list[tuple[str, str, Callable[[], None]]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Command Palette")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.resize(520, 360)
        self._commands = commands
        self._filtered: list[tuple[str, str, Callable[[], None]]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Type a command or mode (e.g., Union, QC, Theme, Export)...")
        self.search.textChanged.connect(self._refresh)
        self.search.returnPressed.connect(self._execute_selected)
        layout.addWidget(self.search)

        self.list_widget = QListWidget()
        self.list_widget.itemActivated.connect(lambda _: self._execute_selected())
        self.list_widget.itemClicked.connect(lambda _: self._execute_selected())
        layout.addWidget(self.list_widget)

        hint = QLabel("Enter to run  •  Esc to close")
        hint.setObjectName("Muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(hint)

        self._refresh("")
        self.search.setFocus()

    def _refresh(self, query: str) -> None:
        q = query.strip().lower()
        self._filtered = [
            cmd for cmd in self._commands
            if not q or q in cmd[0].lower() or q in cmd[1].lower()
        ]
        self.list_widget.clear()
        for name, shortcut, _ in self._filtered:
            txt = f"{name}" + (f"    [{shortcut}]" if shortcut else "")
            self.list_widget.addItem(QListWidgetItem(txt))
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _execute_selected(self) -> None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self._filtered):
            _, _, fn = self._filtered[row]
            self.accept()
            fn()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Down:
            r = min(self.list_widget.count() - 1, self.list_widget.currentRow() + 1)
            self.list_widget.setCurrentRow(r)
            return
        if event.key() == Qt.Key.Key_Up:
            r = max(0, self.list_widget.currentRow() - 1)
            self.list_widget.setCurrentRow(r)
            return
        super().keyPressEvent(event)
