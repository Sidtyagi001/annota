"""Qt application launcher with global crash-safe exception hook."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import QApplication

from annota.core.safety import write_crash_log
from annota.core.settings import default_config_dir
from annota.ui.main_window import MainWindow
from annota.ui.overlays import CrashReportDialog


def _install_crash_hook(window_ref: list[Optional[MainWindow]]) -> None:
    def _hook(exc_type, exc_value, exc_tb) -> None:
        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        crash_dir = default_config_dir() / "crash_logs"
        win = window_ref[0] if window_ref else None
        extra = ""
        if win is not None and win.dirty:
            try:
                win.save_current(show_status=False)
                extra = "Emergency autosave succeeded."
            except Exception as save_exc:
                extra = f"Emergency autosave failed: {save_exc}"
        log_path = write_crash_log(crash_dir, tb_text, extra_info=extra)
        try:
            dlg = CrashReportDialog(str(exc_value), str(log_path), tb_text, parent=win)
            dlg.exec()
        except Exception:
            sys.stderr.write(tb_text + f"\nCrash log saved to {log_path}\n")

    sys.excepthook = _hook


def launch_app(initial_folder: Optional[Path] = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("ANNOTA")
    app.setOrganizationName("ANNOTA")

    window_ref: list[Optional[MainWindow]] = [None]
    _install_crash_hook(window_ref)

    win = MainWindow(initial_folder=initial_folder)
    window_ref[0] = win
    win.show()
    return app.exec()
