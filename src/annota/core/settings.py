"""User preferences, recent projects, and keybinding configuration (Qt-free)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from annota.core.safety import atomic_write_text


def default_config_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "ANNOTA"


DEFAULT_SHORTCUTS: dict[str, str] = {
    "open_folder": "Ctrl+O",
    "save": "Ctrl+S",
    "undo": "Ctrl+Z",
    "redo": "Ctrl+Shift+Z",
    "command_palette": "Ctrl+K",
    "cycle_mode": "Ctrl+Alt+M",
    "tool_select": "V",
    "tool_polygon": "P",
    "tool_rect": "R",
    "tool_rotated_rect": "Shift+R",
    "tool_circle": "C",
    "tool_ellipse": "E",
    "tool_line": "L",
    "tool_polyline": "Shift+L",
    "tool_point": "K",
    "tool_lasso": "Q",
    "tool_split": "S",
    "prev_image": "A",
    "next_image": "D",
    "mark_done": "Ctrl+Return",
    "flag_image": "F",
    "delete_shape": "Delete",
    "duplicate_shape": "Ctrl+D",
    "toggle_theme": "Ctrl+Shift+T",
    "toggle_loupe": "Z",
    "toggle_ghost": "G",
    "adopt_ghost": "Space",
    "toggle_flow": "F11",
    "fit_view": "0",
    "cheat_sheet": "?",
    "help": "F1",
}


@dataclass
class AppSettings:
    theme: str = "dark"  # dark | light
    accent_color: str = "#3B82F6"
    palette_mode: str = "default"  # default | colorblind
    autosave: bool = True
    autosave_interval_sec: int = 15
    embed_image_data: bool = False
    annotator: str = "default"
    snap_enabled: bool = True
    snap_radius_px: int = 10
    show_labels_on_canvas: bool = True
    outline_width: float = 2.0
    fill_opacity: float = 0.22
    loupe_enabled: bool = False
    flow_mode: bool = False
    first_run_done: bool = False
    recent_projects: list[str] = field(default_factory=list)
    shortcuts: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_SHORTCUTS))

    def add_recent(self, path: str, limit: int = 15) -> None:
        norm = str(Path(path).resolve())
        self.recent_projects = [p for p in self.recent_projects if p != norm]
        self.recent_projects.insert(0, norm)
        self.recent_projects = self.recent_projects[:limit]

    @classmethod
    def load(cls, path: Path | None = None) -> AppSettings:
        cfg_path = path or (default_config_dir() / "settings.json")
        if not cfg_path.exists():
            return cls()
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            s = cls()
            for k, v in data.items():
                if k == "shortcuts" and isinstance(v, dict):
                    merged = dict(DEFAULT_SHORTCUTS)
                    merged.update(v)
                    s.shortcuts = merged
                elif hasattr(s, k):
                    setattr(s, k, v)
            return s
        except Exception:
            return cls()

    def save(self, path: Path | None = None) -> None:
        cfg_path = path or (default_config_dir() / "settings.json")
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(self), indent=2)
        atomic_write_text(cfg_path, payload)
