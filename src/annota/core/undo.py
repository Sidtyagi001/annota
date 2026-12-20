"""Command-pattern Undo/Redo stack (100% Qt-free)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class UndoCommand:
    description: str
    do_fn: Callable[[], None]
    undo_fn: Callable[[], None]


class UndoStack:
    """Simple, reliable undo/redo stack with snapshot helper and change callbacks."""

    def __init__(self, max_depth: int = 200):
        self._undo: list[UndoCommand] = []
        self._redo: list[UndoCommand] = []
        self._max_depth = max_depth
        self._listeners: list[Callable[[], None]] = []

    def add_listener(self, cb: Callable[[], None]) -> None:
        self._listeners.append(cb)

    def _notify(self) -> None:
        for cb in self._listeners:
            try:
                cb()
            except Exception:
                pass

    def push(self, cmd: UndoCommand, execute: bool = True) -> None:
        if execute:
            cmd.do_fn()
        self._undo.append(cmd)
        if len(self._undo) > self._max_depth:
            self._undo.pop(0)
        self._redo.clear()
        self._notify()

    def can_undo(self) -> bool:
        return len(self._undo) > 0

    def can_redo(self) -> bool:
        return len(self._redo) > 0

    @property
    def undo_text(self) -> str:
        return self._undo[-1].description if self._undo else ""

    @property
    def redo_text(self) -> str:
        return self._redo[-1].description if self._redo else ""

    def undo(self) -> Optional[str]:
        if not self._undo:
            return None
        cmd = self._undo.pop()
        cmd.undo_fn()
        self._redo.append(cmd)
        self._notify()
        return cmd.description

    def redo(self) -> Optional[str]:
        if not self._redo:
            return None
        cmd = self._redo.pop()
        cmd.do_fn()
        self._undo.append(cmd)
        self._notify()
        return cmd.description

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
        self._notify()
