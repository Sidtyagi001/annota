"""Render screenshots of ANNOTA modes offscreen for visual QA & README docs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt" and Path("C:/Windows/Fonts").exists():
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtWidgets import QApplication

from annota.ui.main_window import MainWindow


def capture(out_dir: Path = Path("screenshots")) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)

    demo = Path("sample_dataset")
    win = MainWindow(initial_folder=demo if demo.exists() else None)
    win.resize(1400, 860)
    win.show()
    app.processEvents()

    # Annotate Studio
    win.switch_mode("annotate")
    app.processEvents()
    win.canvas.fit_to_view()
    if win.current_doc and win.current_doc.shapes:
        win.canvas.select_uids([win.current_doc.shapes[0].uid])
    app.processEvents()
    win.grab().save(str(out_dir / "annotate.png"))

    # Home Health Board
    win.switch_mode("home")
    app.processEvents()
    win.grab().save(str(out_dir / "home.png"))

    # Other modes if registered as real widgets
    for mode in ("review", "qc", "explorer", "batch", "video"):
        if mode in win._mode_widgets:
            win.switch_mode(mode)
            app.processEvents()
            win.grab().save(str(out_dir / f"{mode}.png"))

    # Light theme preview on annotate
    win.switch_mode("annotate")
    win.toggle_theme()
    app.processEvents()
    win.grab().save(str(out_dir / "annotate_light.png"))

    print(f"Saved screenshots to {out_dir.resolve()}")


if __name__ == "__main__":
    capture()
