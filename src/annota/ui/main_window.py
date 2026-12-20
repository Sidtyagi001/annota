"""Main window shell for ANNOTA."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from annota.core.formats.detect import detect_dataset_layout
from annota.core.formats.labelme import (
    is_externally_modified,
    read_labelme,
    write_labelme,
)
from annota.core.geometry import (
    bbox_from_polygon,
    bool_intersect,
    bool_subtract,
    bool_union,
    bool_xor,
    convex_hull,
    expand_shrink,
    merge_same_label_overlaps,
    rect_to_polygon,
    simplify_shape,
    smooth_shape,
    split_shape,
)
from annota.core.index import DatasetIndex
from annota.core.models import (
    AnnotationDoc,
    ImageEntry,
    ImageStatus,
    ProjectConfig,
    Shape,
)
from annota.core.pro_tools import (
    apply_label_to_matching_entries,
    check_continuity,
    copy_shapes_to_entries,
    delete_matching_from_entries,
    merge_dataset_folders,
    segregate_dataset,
    validate_labels_allowlist,
)
from annota.core.safety import BackupStore, ExternalModificationError
from annota.core.settings import AppSettings
from annota.core.undo import UndoCommand, UndoStack
from annota.ui.canvas import AnnotationCanvas
from annota.ui.command_palette import CommandPalette
from annota.ui.dialogs import (
    ExportFormatDialog,
    LabelPickerDialog,
    MotionQualityDialog,
    TimeMachineDialog,
)
from annota.ui.filmstrip import FilmstripBar
from annota.ui.icons import make_app_icon, make_icon, make_pixmap
from annota.ui.inspector import InspectorPanel
from annota.ui.modes.batch_mode import BatchModeWidget
from annota.ui.modes.explorer_mode import ExplorerModeWidget
from annota.ui.modes.home import HomeScreen
from annota.ui.modes.qc_mode import QCModeWidget
from annota.ui.modes.review_mode import ReviewModeWidget
from annota.ui.modes.video_mode import VideoModeWidget
from annota.ui.overlays import QuickTourDialog, ShortcutCheatSheet
from annota.ui.theme import build_qss, build_tokens

MODES = [
    ("home", "HOME"),
    ("annotate", "ANNOTATE"),
    ("review", "REVIEW"),
    ("qc", "QC"),
    ("explorer", "EXPLORER"),
    ("batch", "BATCH"),
    ("video", "VIDEO"),
]


class MainWindow(QMainWindow):
    """Primary desktop studio window."""

    def __init__(self, initial_folder: Optional[Path] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ANNOTA — Computer Vision Annotation Studio")
        self.setWindowIcon(make_app_icon("#3B82F6"))
        self.resize(1420, 880)
        self.setAcceptDrops(True)

        self.settings = AppSettings.load()
        self.tokens = build_tokens(self.settings.theme, self.settings.accent_color)
        self.undo_stack = UndoStack()
        self.undo_stack.add_listener(self._update_undo_state)

        self.dataset_root: Optional[Path] = None
        self.index: Optional[DatasetIndex] = None
        self.backups: Optional[BackupStore] = None
        self.project_cfg = ProjectConfig()
        self.entries: list[ImageEntry] = []
        self.current_idx: int = -1
        self.current_doc: Optional[AnnotationDoc] = None
        self.dirty = False
        self._last_health_score: Optional[int] = None
        self._clipboard_shapes: list[Shape] = []
        self._last_deleted_frames: list[str] = []

        # Mode widgets registry (populated by M3-M5 modules too)
        self._mode_widgets: dict[str, QWidget] = {}

        self._build_ui()
        self._apply_theme()
        self._bind_shortcuts()

        # Autosave timer
        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self._autosave_tick)
        self._autosave_timer.start(max(5, self.settings.autosave_interval_sec) * 1000)

        if initial_folder and Path(initial_folder).exists():
            self.open_folder(Path(initial_folder))
        else:
            self.switch_mode("home")
            self.home_screen.update_state(self.settings.recent_projects)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)
        root_lay = QVBoxLayout(central)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # --- Top Bar ---
        self.top_bar = QFrame()
        self.top_bar.setObjectName("TopBar")
        self.top_bar.setFixedHeight(48)
        tb = QHBoxLayout(self.top_bar)
        tb.setContentsMargins(14, 0, 14, 0)
        tb.setSpacing(10)

        logo_lbl = QLabel()
        logo_lbl.setPixmap(make_pixmap("logo", self.tokens.accent, 22))
        brand = QLabel("ANNOTA")
        brand.setObjectName("BrandTitle")
        tb.addWidget(logo_lbl)
        tb.addWidget(brand)

        sep = QLabel(" / ")
        sep.setObjectName("Muted")
        tb.addWidget(sep)

        self.breadcrumb = QLabel("No project open")
        self.breadcrumb.setObjectName("Breadcrumb")
        tb.addWidget(self.breadcrumb)

        tb.addStretch()

        # Mode switch tabs
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for key, label in MODES:
            btn = QPushButton(label)
            btn.setObjectName("ModeTab")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.switch_mode(k))
            self.mode_group.addButton(btn)
            self.mode_buttons[key] = btn
            tb.addWidget(btn)

        tb.addStretch()

        # Right utility buttons
        self.btn_cmd = QPushButton("Ctrl+K")
        self.btn_cmd.setObjectName("GhostBtn")
        self.btn_cmd.setToolTip("Open Command Palette (Ctrl+K)")
        self.btn_cmd.clicked.connect(self.open_command_palette)

        self.btn_open = QPushButton("Open")
        self.btn_open.setToolTip("Open dataset folder (Ctrl+O)")
        self.btn_open.clicked.connect(self.choose_folder)

        self.btn_save = QPushButton("Save")
        self.btn_save.setObjectName("PrimaryBtn")
        self.btn_save.setToolTip("Save current annotations (Ctrl+S)")
        self.btn_save.clicked.connect(lambda: self.save_current(show_status=True))

        self.btn_theme = QPushButton("Theme")
        self.btn_theme.setObjectName("GhostBtn")
        self.btn_theme.setToolTip("Toggle Dark / Light theme (Ctrl+Shift+T)")
        self.btn_theme.clicked.connect(self.toggle_theme)

        tb.addWidget(self.btn_cmd)
        tb.addWidget(self.btn_theme)
        tb.addWidget(self.btn_open)
        tb.addWidget(self.btn_save)
        root_lay.addWidget(self.top_bar)

        # --- Center Stack ---
        self.stack = QStackedWidget()
        root_lay.addWidget(self.stack, 1)

        # 0: Home Screen
        self.home_screen = HomeScreen()
        self.home_screen.open_folder_clicked.connect(self.choose_folder)
        self.home_screen.generate_demo_clicked.connect(self.open_or_generate_demo)
        self.home_screen.recent_selected.connect(lambda p: self.open_folder(Path(p)))
        self.home_screen.go_mode_clicked.connect(self.switch_mode)
        self._register_mode("home", self.home_screen)

        # 1: Annotate Studio
        annotate_page = QWidget()
        ann_v = QVBoxLayout(annotate_page)
        ann_v.setContentsMargins(0, 0, 0, 0)
        ann_v.setSpacing(0)

        mid = QHBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)

        # Left Tool Rail
        self.tool_rail = QFrame()
        self.tool_rail.setObjectName("ToolRail")
        self.tool_rail.setFixedWidth(50)
        tr = QVBoxLayout(self.tool_rail)
        tr.setContentsMargins(5, 10, 5, 10)
        tr.setSpacing(4)

        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_buttons: dict[str, QToolButton] = {}
        tools = [
            ("select", "Select / Edit (V)"),
            ("polygon", "Polygon (P)"),
            ("rectangle", "Rectangle (R)"),
            ("circle", "Circle (C)"),
            ("ellipse", "Ellipse (E)"),
            ("line", "Line (L)"),
            ("linestrip", "Polyline (Shift+L)"),
            ("point", "Point / Keypoint (K)"),
            ("lasso", "Freehand Lasso (Q)"),
            ("split", "Split Shape (S)"),
        ]
        for key, tip in tools:
            b = QToolButton()
            b.setObjectName("ToolBtn")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.setIconSize(QSize(20, 20))
            b.setFixedSize(38, 36)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.select_tool(k))
            self.tool_group.addButton(b)
            self.tool_buttons[key] = b
            tr.addWidget(b)
        self.tool_buttons["select"].setChecked(True)

        tr.addSpacing(10)

        # Snap & Loupe toggles
        self.btn_snap = QToolButton()
        self.btn_snap.setObjectName("ToolBtn")
        self.btn_snap.setCheckable(True)
        self.btn_snap.setChecked(self.settings.snap_enabled)
        self.btn_snap.setToolTip("Magnetic Edge Snap")
        self.btn_snap.setFixedSize(38, 36)
        self.btn_snap.toggled.connect(self._toggle_snap)
        tr.addWidget(self.btn_snap)

        self.btn_loupe = QToolButton()
        self.btn_loupe.setObjectName("ToolBtn")
        self.btn_loupe.setCheckable(True)
        self.btn_loupe.setChecked(self.settings.loupe_enabled)
        self.btn_loupe.setToolTip("Smart Cursor Loupe (Z)")
        self.btn_loupe.setFixedSize(38, 36)
        self.btn_loupe.toggled.connect(self._toggle_loupe)
        tr.addWidget(self.btn_loupe)

        self.btn_ghost = QToolButton()
        self.btn_ghost.setObjectName("ToolBtn")
        self.btn_ghost.setCheckable(True)
        self.btn_ghost.setToolTip("Ghost Layer (G)")
        self.btn_ghost.setFixedSize(38, 36)
        self.btn_ghost.toggled.connect(self._toggle_ghost)
        tr.addWidget(self.btn_ghost)

        tr.addStretch()

        self.btn_undo = QToolButton()
        self.btn_undo.setObjectName("ToolBtn")
        self.btn_undo.setToolTip("Undo (Ctrl+Z)")
        self.btn_undo.setFixedSize(38, 36)
        self.btn_undo.clicked.connect(self.undo)
        tr.addWidget(self.btn_undo)

        self.btn_redo = QToolButton()
        self.btn_redo.setObjectName("ToolBtn")
        self.btn_redo.setToolTip("Redo (Ctrl+Shift+Z)")
        self.btn_redo.setFixedSize(38, 36)
        self.btn_redo.clicked.connect(self.redo)
        tr.addWidget(self.btn_redo)

        mid.addWidget(self.tool_rail)

        # Center Canvas
        self.canvas = AnnotationCanvas()
        self.canvas.snap_enabled = self.settings.snap_enabled
        self.canvas.loupe_enabled = self.settings.loupe_enabled
        self.canvas.shape_created.connect(self._on_shape_created)
        self.canvas.shapes_changed.connect(self._on_shapes_changed)
        self.canvas.selection_changed.connect(self._on_selection_changed)
        self.canvas.cursor_moved.connect(self._on_cursor_moved)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        self.canvas.split_line_drawn.connect(self._on_split_line)
        self.canvas.shape_hovered.connect(lambda s: self.inspector.update_smart_stats(s))
        self.canvas.folder_dropped.connect(self._on_drop_path)
        mid.addWidget(self.canvas, 1)

        # Right Inspector
        self.inspector = InspectorPanel()
        self.inspector.label_selected.connect(self._on_label_selected)
        self.inspector.label_added.connect(self._on_label_added)
        self.inspector.layer_selected.connect(lambda uid: self.canvas.select_uids([uid]))
        self.inspector.boolean_action.connect(self._on_boolean_action)
        self.inspector.status_button_clicked.connect(self._on_status_button)
        self.inspector.polygon_point_action.connect(self._on_polygon_point_action)
        self.inspector.view_toggle.connect(self._on_view_toggle)
        self.inspector.pro_action.connect(self._on_pro_action)
        mid.addWidget(self.inspector)

        ann_v.addLayout(mid, 1)

        # Bottom Filmstrip
        self.filmstrip = FilmstripBar()
        self.filmstrip.image_selected.connect(self.load_image)
        ann_v.addWidget(self.filmstrip)

        self._register_mode("annotate", annotate_page)

        # 2: Review Mode
        self.review_mode = ReviewModeWidget()
        self.review_mode.open_in_annotate.connect(self._jump_to_rel_path)
        self.review_mode.status_changed.connect(self._on_review_status_changed)
        self._register_mode("review", self.review_mode)

        # 3: QC Mode
        self.qc_mode = QCModeWidget()
        self.qc_mode.jump_to_image.connect(self._jump_to_rel_path)
        self.qc_mode.report_updated.connect(self._on_qc_score_updated)
        self.qc_mode.dataset_modified.connect(self._rescan_dataset)
        self._register_mode("qc", self.qc_mode)

        # 4: Data Explorer
        self.explorer_mode = ExplorerModeWidget()
        self.explorer_mode.open_in_annotate.connect(self._jump_to_rel_path)
        self._register_mode("explorer", self.explorer_mode)

        # 5: Batch Mode
        self.batch_mode = BatchModeWidget()
        self.batch_mode.dataset_modified.connect(self._rescan_dataset)
        self._register_mode("batch", self.batch_mode)

        # 6: Video & Dataset Cinema
        self.video_mode = VideoModeWidget()
        self.video_mode.jump_to_annotate.connect(self._jump_to_rel_path)
        self.video_mode.flag_image.connect(lambda rel: self._on_review_status_changed(rel, "flagged"))
        self._register_mode("video", self.video_mode)

        # --- Status Bar ---
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.st_msg = QLabel("Ready")
        self.st_coords = QLabel("x: —  y: —")
        self.st_zoom = QLabel("100%")
        self.st_index = QLabel("0 / 0")
        sb.addWidget(self.st_msg, 1)
        sb.addPermanentWidget(self.st_coords)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self.st_zoom)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self.st_index)

    def _register_mode(self, key: str, widget: QWidget) -> None:
        if key in self._mode_widgets:
            old = self._mode_widgets[key]
            idx = self.stack.indexOf(old)
            if idx >= 0:
                self.stack.removeWidget(old)
                old.deleteLater()
        self._mode_widgets[key] = widget
        self.stack.addWidget(widget)

    def _apply_theme(self) -> None:
        self.tokens = build_tokens(self.settings.theme, self.settings.accent_color)
        self.setStyleSheet(build_qss(self.tokens))
        self.canvas.set_bg_color(self.tokens.bg_canvas)
        icon_col = "#CBD5E1" if self.tokens.name == "dark" else "#334155"
        for key, btn in self.tool_buttons.items():
            btn.setIcon(make_icon(key, icon_col, 20))
        self.btn_snap.setIcon(make_icon("snap", icon_col, 19))
        self.btn_loupe.setIcon(make_icon("loupe", icon_col, 19))
        self.btn_ghost.setIcon(make_icon("ghost", icon_col, 19))
        self.btn_undo.setIcon(make_icon("undo", icon_col, 19))
        self.btn_redo.setIcon(make_icon("redo", icon_col, 19))
        self.btn_theme.setText("Light" if self.tokens.name == "dark" else "Dark")

    def _bind_shortcuts(self) -> None:
        bindings = [
            ("Ctrl+O", self.choose_folder),
            ("Ctrl+S", lambda: self.save_current(show_status=True)),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+K", self.open_command_palette),
            ("Ctrl+Alt+M", self.cycle_mode),
            ("Ctrl+Shift+T", self.toggle_theme),
            ("V", lambda: self.select_tool("select")),
            ("P", lambda: self.select_tool("polygon")),
            ("R", lambda: self.select_tool("rectangle")),
            ("C", lambda: self.select_tool("circle")),
            ("E", lambda: self.select_tool("ellipse")),
            ("L", lambda: self.select_tool("line")),
            ("Shift+L", lambda: self.select_tool("linestrip")),
            ("K", lambda: self.select_tool("point")),
            ("Q", lambda: self.select_tool("lasso")),
            ("S", lambda: self.select_tool("split")),
            ("A", self.prev_image),
            ("D", self.next_image),
            ("Ctrl+Return", lambda: self._on_status_button("done", advance=True)),
            ("F", lambda: self._on_status_button("flagged")),
            ("Z", lambda: self.btn_loupe.toggle()),
            ("G", lambda: self.btn_ghost.toggle()),
            ("0", self.canvas.fit_to_view),
            ("Delete", self.delete_selected_shapes),
            ("Ctrl+C", self.copy_selected_shapes),
            ("Ctrl+V", self.paste_shapes),
            ("Ctrl+E", self.edit_selected_label_dialog),
            ("?", lambda: ShortcutCheatSheet(self).exec()),
            ("F1", lambda: QuickTourDialog(self).exec()),
        ]
        for seq, fn in bindings:
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(fn)

    # ------------------------------------------------------------------
    # Modes & Navigation
    # ------------------------------------------------------------------

    def switch_mode(self, mode_key: str) -> None:
        if mode_key not in self._mode_widgets:
            return
        self.stack.setCurrentWidget(self._mode_widgets[mode_key])
        if mode_key in self.mode_buttons:
            self.mode_buttons[mode_key].setChecked(True)
        if mode_key == "home":
            counts = self.index.summary_counts() if self.index else None
            self.home_screen.update_state(self.settings.recent_projects, counts, self._last_health_score)
        elif mode_key == "review":
            self.review_mode.set_context(self.entries, self.project_cfg)
        elif mode_key == "qc":
            self.qc_mode.set_context(self.dataset_root, self.entries, self.project_cfg, self.backups)
        elif mode_key == "explorer":
            self.explorer_mode.set_context(self.entries, self.project_cfg)
            if self.entries:
                self.explorer_mode.refresh()
        elif mode_key == "batch":
            self.batch_mode.set_context(self.dataset_root, self.backups)
        elif mode_key == "video":
            self.video_mode.set_context(self.entries)

    def _jump_to_rel_path(self, rel_path: str, shape_uid: str = "") -> None:
        for i, entry in enumerate(self.entries):
            if entry.rel_path == rel_path:
                self.load_image(i)
                self.switch_mode("annotate")
                if shape_uid:
                    self.canvas.select_uids([shape_uid])
                return

    def _on_review_status_changed(self, rel_path: str, status_val: str) -> None:
        try:
            st = ImageStatus(status_val)
        except ValueError:
            return
        for i, entry in enumerate(self.entries):
            if entry.rel_path == rel_path:
                entry.status = st
                if self.index:
                    self.index.set_status(rel_path, st)
                self.filmstrip.refresh_entry(i)
                break

    def _on_qc_score_updated(self, score: int) -> None:
        self._last_health_score = score
        if self.index:
            self.home_screen.update_state(self.settings.recent_projects, self.index.summary_counts(), score)

    def _rescan_dataset(self) -> None:
        if not self.dataset_root or not self.index:
            return
        self.entries = self.index.scan()
        self.filmstrip.set_entries(self.entries, self.current_idx if self.current_idx >= 0 else 0)
        if 0 <= self.current_idx < len(self.entries):
            self.load_image(self.current_idx)
        self.qc_mode.set_context(self.dataset_root, self.entries, self.project_cfg, self.backups)
        self.review_mode.set_context(self.entries, self.project_cfg)

    def open_time_machine(self) -> None:
        if not self.backups or not self.dataset_root:
            QMessageBox.information(self, "Time Machine", "Open a dataset folder first.")
            return
        dlg = TimeMachineDialog(self.backups, self.dataset_root, parent=self)
        dlg.exec()
        if dlg.restored:
            self._rescan_dataset()

    def open_export_dialog(self) -> None:
        if not self.dataset_root:
            QMessageBox.information(self, "Export", "Open a dataset folder first.")
            return
        ExportFormatDialog(self.dataset_root, parent=self).exec()

    def cycle_mode(self) -> None:
        keys = [k for k, _ in MODES]
        cur = self.stack.currentWidget()
        cur_key = next((k for k, w in self._mode_widgets.items() if w is cur), "home")
        nxt = keys[(keys.index(cur_key) + 1) % len(keys)]
        self.switch_mode(nxt)

    def toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme == "dark" else "dark"
        self.settings.save()
        self._apply_theme()

    def select_tool(self, tool: str) -> None:
        self.canvas.set_tool(tool)
        if tool in self.tool_buttons:
            self.tool_buttons[tool].setChecked(True)
        self.st_msg.setText(f"Tool: {tool.upper()}")

    def _toggle_snap(self, enabled: bool) -> None:
        self.canvas.snap_enabled = enabled
        self.settings.snap_enabled = enabled
        self.st_msg.setText(f"Magnetic snap: {'ON' if enabled else 'OFF'}")

    def _toggle_loupe(self, enabled: bool) -> None:
        self.canvas.loupe_enabled = enabled
        self.settings.loupe_enabled = enabled
        self.canvas.viewport().update()

    def _toggle_ghost(self, enabled: bool) -> None:
        self.canvas.show_ghost = enabled
        self.canvas.viewport().update()

    # ------------------------------------------------------------------
    # Dataset & Image I/O
    # ------------------------------------------------------------------

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Open Dataset Folder")
        if folder:
            self.open_folder(Path(folder))

    def open_or_generate_demo(self) -> None:
        demo_dir = Path.cwd() / "sample_dataset"
        if not demo_dir.exists() or not any(demo_dir.rglob("*.png")):
            try:
                import sys
                scripts_dir = str(Path(__file__).resolve().parents[3] / "scripts")
                if scripts_dir not in sys.path:
                    sys.path.insert(0, scripts_dir)
                from generate_sample import generate_sample_dataset
                generate_sample_dataset(demo_dir, count=12)
            except Exception as exc:
                QMessageBox.warning(self, "Demo Error", f"Could not generate sample dataset:\n{exc}")
                return
        self.open_folder(demo_dir)

    def _on_drop_path(self, path_str: str) -> None:
        p = Path(path_str)
        if p.is_file():
            p = p.parent
        if p.is_dir():
            self.open_folder(p)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p:
                self._on_drop_path(p)
                event.acceptProposedAction()
                return

    def open_folder(self, folder: Path) -> None:
        folder = Path(folder).resolve()
        if not folder.exists():
            QMessageBox.warning(self, "Folder Not Found", f"Folder does not exist:\n{folder}")
            return

        layout = detect_dataset_layout(folder)
        self.dataset_root = folder
        self.index = DatasetIndex(folder)
        self.backups = BackupStore(self.index.annota_dir)
        self.entries = self.index.scan()
        self.project_cfg = self.index.load_project_config()
        if not self.project_cfg.labels:
            for default_lb in ("car", "person", "traffic_sign", "object"):
                self.project_cfg.ensure_label(default_lb)
            self.index.save_project_config(self.project_cfg)

        self.settings.add_recent(str(folder))
        self.settings.save()

        active_lb = self.project_cfg.labels[0].name if self.project_cfg.labels else "object"
        self.canvas.set_project_config(self.project_cfg)
        self.canvas.set_active_label(active_lb)
        self.inspector.set_project_config(self.project_cfg, active_lb)
        self.filmstrip.set_entries(self.entries, 0 if self.entries else -1)

        self.breadcrumb.setText(f"{folder.name}  ({layout.format.upper()} • {len(self.entries)} images)")
        self.st_msg.setText(f"Opened {folder.name} — {layout.details}")

        if self.entries:
            self.load_image(0)
            self.switch_mode("annotate")
        else:
            self.current_idx = -1
            self.current_doc = None
            self.canvas.set_image(None)
            self.canvas.set_shapes([])
            self.inspector.set_shapes([])
            self.switch_mode("home")

        self.home_screen.update_state(
            self.settings.recent_projects, self.index.summary_counts(), self._last_health_score
        )

    def load_image(self, idx: int) -> None:
        if not self.entries or idx < 0 or idx >= len(self.entries):
            return
        if self.dirty and self.current_doc is not None and self.settings.autosave:
            self.save_current(show_status=False)

        self.current_idx = idx
        entry = self.entries[idx]
        self.undo_stack.clear()

        pm = QPixmap(str(entry.abs_path))
        self.canvas.set_image(pm, fit=True)

        json_path = entry.abs_path.with_suffix(".json")
        if json_path.exists():
            try:
                doc = read_labelme(json_path)
            except Exception as exc:
                self.st_msg.setText(f"Error reading JSON: {exc}")
                doc = AnnotationDoc(
                    image_path=entry.abs_path.name,
                    image_width=pm.width(),
                    image_height=pm.height(),
                )
        else:
            doc = AnnotationDoc(
                image_path=entry.abs_path.name,
                image_width=pm.width(),
                image_height=pm.height(),
            )
        if not pm.isNull():
            doc.image_width = pm.width()
            doc.image_height = pm.height()

        # Ensure discovered labels exist in project config
        for s in doc.shapes:
            if s.label:
                self.project_cfg.ensure_label(s.label)
        self.inspector.refresh_labels()

        self.current_doc = doc
        self.dirty = False
        self.canvas.set_shapes(doc.shapes)
        self.inspector.set_shapes(doc.shapes)
        self.filmstrip.set_current_index(idx)
        self.st_index.setText(f"{idx + 1} / {len(self.entries)}")
        self.breadcrumb.setText(
            f"{self.dataset_root.name if self.dataset_root else ''} / {entry.rel_path}"
        )

    def save_current(self, show_status: bool = True) -> bool:
        if self.current_doc is None or self.current_idx < 0 or self.current_idx >= len(self.entries):
            return False
        entry = self.entries[self.current_idx]
        json_path = entry.abs_path.with_suffix(".json")

        # External edit check
        if json_path.exists() and is_externally_modified(self.current_doc, json_path):
            ans = QMessageBox.question(
                self,
                "External Modification Detected",
                f"{json_path.name} was modified by another program.\n\nReload from disk instead of overwriting?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self.load_image(self.current_idx)
                return False

        try:
            write_labelme(
                self.current_doc,
                json_path,
                backup_store=self.backups,
                base_dir=self.dataset_root,
                check_external=False,
                embed_image_data=self.project_cfg.embed_image_data,
                image_file=entry.abs_path,
                backup_reason="save",
            )
        except ExternalModificationError as exc:
            QMessageBox.warning(self, "Save Blocked", str(exc))
            return False
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", f"Could not save {json_path.name}:\n{exc}")
            return False

        self.dirty = False
        entry.json_path = json_path
        entry.shape_count = len(self.current_doc.shapes)
        entry.labels = self.current_doc.labels_used()
        if entry.shape_count > 0 and entry.status == ImageStatus.TODO:
            entry.status = ImageStatus.DONE
        if self.index:
            self.index.update_image_entry(
                entry.rel_path,
                status=entry.status,
                shape_count=entry.shape_count,
                labels=entry.labels,
                width=self.current_doc.image_width,
                height=self.current_doc.image_height,
                has_json=1,
            )
        self.filmstrip.refresh_entry(self.current_idx)
        if show_status:
            self.st_msg.setText(f"Saved {json_path.name} (atomic + backup)")
        return True

    def _autosave_tick(self) -> None:
        if self.dirty and self.settings.autosave:
            self.save_current(show_status=False)
            self.st_msg.setText("Autosaved")

    def prev_image(self) -> None:
        if self.entries and self.current_idx > 0:
            self.load_image(self.current_idx - 1)

    def next_image(self) -> None:
        if self.entries and self.current_idx < len(self.entries) - 1:
            self.load_image(self.current_idx + 1)

    # ------------------------------------------------------------------
    # Editing, Undo/Redo, Boolean Toolkit
    # ------------------------------------------------------------------

    def _push_shapes_snapshot(self, description: str, before: list[Shape], after: list[Shape]) -> None:
        def _apply(state: list[Shape]) -> None:
            if self.current_doc is None:
                return
            self.current_doc.shapes = [s.clone() for s in state]
            self.dirty = True
            self.canvas.set_shapes(self.current_doc.shapes)
            self.inspector.set_shapes(self.current_doc.shapes, self.canvas.selected_uids())

        self.undo_stack.push(
            UndoCommand(
                description=description,
                do_fn=lambda: _apply(after),
                undo_fn=lambda: _apply(before),
            ),
            execute=True,
        )
        self.st_msg.setText(description)

    def _on_shape_created(self, shape: Shape) -> None:
        if self.current_doc is None:
            return
        before = [s.clone() for s in self.current_doc.shapes]
        after = before + [shape]
        self._push_shapes_snapshot(f"Add {shape.shape_type} '{shape.label}'", before, after)
        self.canvas.select_uids([shape.uid])

    def _on_shapes_changed(self, description: str) -> None:
        if self.current_doc is None:
            return
        self.dirty = True
        self.inspector.set_shapes(self.current_doc.shapes, self.canvas.selected_uids())
        self.st_msg.setText(description)

    def _on_selection_changed(self, uids: list[str]) -> None:
        if self.current_doc is None:
            return
        self.inspector.set_shapes(self.current_doc.shapes, uids)
        if len(uids) == 1:
            s = next((x for x in self.current_doc.shapes if x.uid == uids[0]), None)
            self.inspector.update_smart_stats(s)

    def _on_label_selected(self, name: str) -> None:
        self.canvas.set_active_label(name)
        sel = set(self.canvas.selected_uids())
        if sel and self.current_doc is not None:
            before = [s.clone() for s in self.current_doc.shapes]
            after = [s.clone() for s in self.current_doc.shapes]
            for s in after:
                if s.uid in sel:
                    s.label = name
            self._push_shapes_snapshot(f"Relabel to '{name}'", before, after)

    def _on_label_added(self, name: str) -> None:
        self.project_cfg.ensure_label(name)
        if self.index:
            self.index.save_project_config(self.project_cfg)
        self.canvas.set_project_config(self.project_cfg)
        self.canvas.set_active_label(name)
        self.inspector.set_project_config(self.project_cfg, name)
        self.st_msg.setText(f"Added label '{name}'")

    def _on_status_button(self, status_str: str, advance: bool = False) -> None:
        if self.current_idx < 0 or self.current_idx >= len(self.entries):
            return
        entry = self.entries[self.current_idx]
        try:
            st = ImageStatus(status_str)
        except ValueError:
            return
        entry.status = st
        if self.index:
            self.index.set_status(entry.rel_path, st)
        self.filmstrip.refresh_entry(self.current_idx)
        self.st_msg.setText(f"Marked {Path(entry.rel_path).name} as {st.value.upper()}")
        if advance and self.current_idx < len(self.entries) - 1:
            self.next_image()

    def delete_selected_shapes(self) -> None:
        if self.current_doc is None:
            return
        sel = set(self.canvas.selected_uids())
        if not sel:
            return
        before = [s.clone() for s in self.current_doc.shapes]
        after = [s.clone() for s in before if s.uid not in sel]
        self._push_shapes_snapshot(f"Delete {len(sel)} shape(s)", before, after)
        self.canvas.select_uids([])

    def _on_split_line(self, line_pts: list[list[float]]) -> None:
        if self.current_doc is None:
            return
        sel = set(self.canvas.selected_uids())
        targets = [s for s in self.current_doc.shapes if not sel or s.uid in sel]
        if not targets:
            return
        before = [s.clone() for s in self.current_doc.shapes]
        after: list[Shape] = []
        did_split = False
        for s in before:
            if s.uid in {t.uid for t in targets} and s.shape_type in ("polygon", "rectangle"):
                pieces = split_shape(s, line_pts)
                if len(pieces) > 1:
                    did_split = True
                after.extend(pieces)
            else:
                after.append(s)
        if did_split:
            self._push_shapes_snapshot("Split shape", before, after)
        else:
            self.st_msg.setText("Split line did not cross a polygon")

    def _on_boolean_action(self, op: str) -> None:
        if self.current_doc is None:
            return
        before = [s.clone() for s in self.current_doc.shapes]
        sel_uids = set(self.canvas.selected_uids())
        selected = [s for s in before if s.uid in sel_uids]
        unselected = [s for s in before if s.uid not in sel_uids]

        if op == "merge_overlaps":
            after = merge_same_label_overlaps(before)
            self._push_shapes_snapshot("Merge same-label overlaps", before, after)
            return

        if not selected:
            self.st_msg.setText(f"Select shape(s) first to run {op.upper()}")
            return

        new_shapes: list[Shape] = []
        if op == "union":
            if len(selected) < 2:
                self.st_msg.setText("Select 2+ shapes for Union")
                return
            new_shapes = bool_union(selected)
        elif op == "subtract":
            if len(selected) < 2:
                self.st_msg.setText("Select base shape + cutter shape(s) for Subtract")
                return
            new_shapes = bool_subtract(selected[0], selected[1:])
        elif op == "intersect":
            if len(selected) < 2:
                self.st_msg.setText("Select 2+ shapes for Intersect")
                return
            new_shapes = bool_intersect(selected)
        elif op == "xor":
            if len(selected) < 2:
                self.st_msg.setText("Select 2+ shapes for XOR")
                return
            new_shapes = bool_xor(selected)
        elif op == "smooth":
            new_shapes = [smooth_shape(s, iterations=1) for s in selected]
        elif op == "simplify":
            new_shapes = [simplify_shape(s, tolerance=3.0) for s in selected]
        elif op == "hull":
            for s in selected:
                new_shapes.extend(convex_hull(s))
        elif op == "bbox":
            new_shapes = [bbox_from_polygon(s) for s in selected]
        elif op == "expand":
            for s in selected:
                new_shapes.extend(expand_shrink(s, 6.0))
        elif op == "shrink":
            for s in selected:
                new_shapes.extend(expand_shrink(s, -6.0))
        elif op == "rect_to_poly":
            new_shapes = [rect_to_polygon(s) for s in selected]
        else:
            return

        if not new_shapes:
            self.st_msg.setText(f"{op.upper()} produced an empty shape")
            return

        after = unselected + new_shapes
        self._push_shapes_snapshot(f"Boolean: {op.upper()}", before, after)
        self.canvas.select_uids([s.uid for s in new_shapes])

    def undo(self) -> None:
        desc = self.undo_stack.undo()
        if desc:
            self.st_msg.setText(f"Undo: {desc}")

    # ------------------------------------------------------------------
    # Polygon point add/remove + AnnotationEditorPro ported tools
    # ------------------------------------------------------------------

    def _on_polygon_point_action(self, action: str) -> None:
        if action == "add":
            ok = self.canvas.add_point_to_selected()
            if not ok:
                self.st_msg.setText("Select a polygon first (or click directly on any edge)")
        elif action == "remove":
            ok = self.canvas.remove_point_from_selected()
            if not ok:
                self.st_msg.setText("Select a polygon with >3 points (or Shift+Click / Right-Click vertex)")

    def _on_view_toggle(self, key: str, enabled: bool) -> None:
        if key == "show_labels":
            self.canvas.show_labels = enabled
            self.canvas.viewport().update()
        elif key == "show_all" and self.current_doc is not None:
            for s in self.current_doc.shapes:
                s.visible = enabled
            self.canvas.viewport().update()
            self.inspector.set_shapes(self.current_doc.shapes, self.canvas.selected_uids())

    def copy_selected_shapes(self) -> None:
        if self.current_doc is None:
            return
        sel = set(self.canvas.selected_uids())
        chosen = [s.clone(new_id=True) for s in self.current_doc.shapes if s.uid in sel]
        if not chosen:
            self.st_msg.setText("Select shape(s) first to copy")
            return
        self._clipboard_shapes = chosen
        self.st_msg.setText(f"Copied {len(chosen)} shape(s) to clipboard")

    def paste_shapes(self) -> None:
        if self.current_doc is None or not self._clipboard_shapes:
            self.st_msg.setText("Clipboard is empty")
            return
        before = [s.clone() for s in self.current_doc.shapes]
        pasted = [s.clone(new_id=True) for s in self._clipboard_shapes]
        after = before + pasted
        self._push_shapes_snapshot(f"Paste {len(pasted)} shape(s)", before, after)
        self.canvas.select_uids([s.uid for s in pasted])

    def edit_selected_label_dialog(self) -> None:
        if self.current_doc is None or not self.canvas.selected_uids():
            self.st_msg.setText("Select a shape first, then press Ctrl+E")
            return
        existing = [lb.name for lb in self.project_cfg.labels]
        dlg = LabelPickerDialog(existing, "Change Label", self)
        if dlg.exec() and dlg.get_label():
            new_lb = dlg.get_label()
            self._on_label_added(new_lb)
            self._on_label_selected(new_lb)

    def _selected_shapes_list(self) -> list[Shape]:
        if self.current_doc is None:
            return []
        sel = set(self.canvas.selected_uids())
        return [s.clone() for s in self.current_doc.shapes if s.uid in sel]

    def _on_pro_action(self, action: str) -> None:
        pad = float(self.inspector.spin_pad.value())
        if action == "copy_sel":
            self.copy_selected_shapes()
            return
        if action == "paste_sel":
            self.paste_shapes()
            return
        if not self.dataset_root or not self.entries:
            self.st_msg.setText("Open a dataset folder first")
            return

        if action == "organize":
            box = QMessageBox(self)
            box.setWindowTitle("Organize Dataset")
            box.setText("Choose a dataset organization operation:")
            box.setInformativeText(
                "MERGE: Move files from Images/Jsons subfolders up to parent.\n"
                "SEGREGATE: Separate files into Images/ and Jsons/ subfolders."
            )
            btn_merge = box.addButton("MERGE", QMessageBox.ButtonRole.ActionRole)
            btn_seg = box.addButton("SEGREGATE", QMessageBox.ButtonRole.ActionRole)
            box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is btn_merge:
                n = merge_dataset_folders(self.dataset_root)
                QMessageBox.information(self, "Merge Complete", f"Moved {n} file(s) back to parent folders.")
                self.open_folder(self.dataset_root)
            elif box.clickedButton() is btn_seg:
                n = segregate_dataset(self.dataset_root)
                QMessageBox.information(self, "Segregate Complete", f"Moved {n} file(s) into Images/ & Jsons/ folders.")
                self.open_folder(self.dataset_root)
            return

        if action == "validate_txt":
            fp, _ = QFileDialog.getOpenFileName(self, "Select Allowed Labels TXT", "", "Text Files (*.txt)")
            if not fp:
                return
            allowed = {line.strip() for line in Path(fp).read_text(encoding="utf-8").splitlines() if line.strip()}
            findings = validate_labels_allowlist(self.entries, allowed)
            msg = f"Checked {len(self.entries)} frames against {len(allowed)} allowed labels.\n\n"
            msg += "\n".join(findings[:40]) if findings else "All labels are valid!"
            QMessageBox.information(self, "Label Allowlist Validation", msg)
            return

        if action == "motion_qc":
            MotionQualityDialog(self.entries, parent=self).exec()
            return

        if self.dirty:
            self.save_current(show_status=False)

        sel_shapes = self._selected_shapes_list()
        if action in ("copy_all", "copy_upcoming", "del_all", "del_upcoming", "apply_label_all", "continuity", "restore_deleted") and not sel_shapes:
            self.st_msg.setText(f"Select shape(s) first to run {action}")
            return

        if action == "copy_all":
            others = [e for i, e in enumerate(self.entries) if i != self.current_idx]
            cnt, _ = copy_shapes_to_entries(others, sel_shapes, pad=pad, backup_store=self.backups, base_dir=self.dataset_root)
            self.st_msg.setText(f"Copied to {cnt} frame(s)")
            self._rescan_dataset()
        elif action == "copy_upcoming":
            upcoming = self.entries[self.current_idx + 1:]
            cnt, _ = copy_shapes_to_entries(upcoming, sel_shapes, pad=pad, backup_store=self.backups, base_dir=self.dataset_root)
            self.st_msg.setText(f"Copied to {cnt} upcoming frame(s)")
            self._rescan_dataset()
        elif action == "del_all":
            cnt, deleted = delete_matching_from_entries(self.entries, sel_shapes, pad=pad, backup_store=self.backups, base_dir=self.dataset_root)
            self._last_deleted_frames = deleted
            self.st_msg.setText(f"Deleted matching shapes from {cnt} frame(s)")
            self._rescan_dataset()
        elif action == "del_upcoming":
            upcoming = self.entries[self.current_idx + 1:]
            cnt, deleted = delete_matching_from_entries(upcoming, sel_shapes, pad=pad, backup_store=self.backups, base_dir=self.dataset_root)
            self._last_deleted_frames = deleted
            self.st_msg.setText(f"Deleted matching shapes from {cnt} upcoming frame(s)")
            self._rescan_dataset()
        elif action == "restore_deleted":
            if not self._last_deleted_frames:
                self.st_msg.setText("No recently deleted frames to restore to")
                return
            targets = [e for e in self.entries if e.rel_path in set(self._last_deleted_frames)]
            cnt, _ = copy_shapes_to_entries(targets, sel_shapes, pad=pad, backup_store=self.backups, base_dir=self.dataset_root)
            self.st_msg.setText(f"Restored to {cnt} frame(s)")
            self._rescan_dataset()
        elif action == "apply_label_all":
            existing = [lb.name for lb in self.project_cfg.labels]
            dlg = LabelPickerDialog(existing, "Apply Label to All Matching Shapes", self)
            if not dlg.exec() or not dlg.get_label():
                return
            new_lb = dlg.get_label()
            cnt, _ = apply_label_to_matching_entries(
                self.entries, sel_shapes[0], sel_shapes[0].label, new_lb,
                pad=pad, backup_store=self.backups, base_dir=self.dataset_root,
            )
            self._on_label_added(new_lb)
            self.st_msg.setText(f"Applied label '{new_lb}' across {cnt} frame(s)")
            self._rescan_dataset()
        elif action == "continuity":
            cur_dir = Path(self.entries[self.current_idx].rel_path).parent
            same_dir = [e for e in self.entries if Path(e.rel_path).parent == cur_dir]
            rep = check_continuity(same_dir, sel_shapes, pad=pad)
            box = QMessageBox(self)
            box.setWindowTitle("Continuity Check")
            box.setText(
                f"Frames checked: {rep.frames_checked}\n"
                f"Missing in: {len(rep.missing_all)} frame(s)\n"
                f"Internal gaps: {len(rep.gaps)}\n"
                f"Needs review: {len(rep.review)}"
            )
            details = [f"MISSING {k}" for k in rep.missing_all] + [f"REVIEW {r}" for r in rep.review]
            if details:
                box.setDetailedText("\n".join(details[:80]))
            if not rep.missing_all:
                box.exec()
                return
            btn_gaps = box.addButton(f"Paste Gaps Only ({len(rep.gaps)})", QMessageBox.ButtonRole.AcceptRole) if rep.gaps else None
            btn_all = box.addButton(f"Paste All Missing ({len(rep.missing_all)})", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            chosen = None
            if box.clickedButton() is btn_all:
                chosen = rep.missing_all
            elif btn_gaps is not None and box.clickedButton() is btn_gaps:
                chosen = rep.gaps
            if chosen:
                lookup = {e.rel_path: e for e in same_dir}
                total_upd = 0
                for rel, shs in chosen.items():
                    if rel in lookup:
                        c, _ = copy_shapes_to_entries([lookup[rel]], shs, pad=pad, backup_store=self.backups, base_dir=self.dataset_root)
                        total_upd += c
                self.st_msg.setText(f"Continuity paste updated {total_upd} frame(s)")
                self._rescan_dataset()

    def redo(self) -> None:
        desc = self.undo_stack.redo()
        if desc:
            self.st_msg.setText(f"Redo: {desc}")

    def _update_undo_state(self) -> None:
        self.btn_undo.setEnabled(self.undo_stack.can_undo())
        self.btn_redo.setEnabled(self.undo_stack.can_redo())

    def _on_cursor_moved(self, x: float, y: float) -> None:
        self.st_coords.setText(f"x: {int(x)}  y: {int(y)}")

    def _on_zoom_changed(self, z: float) -> None:
        self.st_zoom.setText(f"{int(round(z * 100))}%")

    # ------------------------------------------------------------------
    # Command Palette
    # ------------------------------------------------------------------

    def open_command_palette(self) -> None:
        commands = [
            ("Open Folder…", "Ctrl+O", self.choose_folder),
            ("Open Demo Dataset", "", self.open_or_generate_demo),
            ("Save Annotations", "Ctrl+S", lambda: self.save_current(True)),
            ("Mode: Home Health Board", "", lambda: self.switch_mode("home")),
            ("Mode: Annotate Studio", "", lambda: self.switch_mode("annotate")),
            ("Mode: Review Grid", "", lambda: self.switch_mode("review")),
            ("Mode: QC Health Engine", "", lambda: self.switch_mode("qc")),
            ("Mode: Data Explorer", "", lambda: self.switch_mode("explorer")),
            ("Mode: Batch Builder", "", lambda: self.switch_mode("batch")),
            ("Mode: Video Studio", "", lambda: self.switch_mode("video")),
            ("Tool: Select / Edit", "V", lambda: self.select_tool("select")),
            ("Tool: Polygon", "P", lambda: self.select_tool("polygon")),
            ("Tool: Rectangle", "R", lambda: self.select_tool("rectangle")),
            ("Tool: Freehand Lasso", "Q", lambda: self.select_tool("lasso")),
            ("Tool: Split Shape", "S", lambda: self.select_tool("split")),
            ("Boolean: Union Selected", "", lambda: self._on_boolean_action("union")),
            ("Boolean: Subtract Selected", "", lambda: self._on_boolean_action("subtract")),
            ("Boolean: Intersect Selected", "", lambda: self._on_boolean_action("intersect")),
            ("Boolean: XOR Selected", "", lambda: self._on_boolean_action("xor")),
            ("Boolean: Smooth Selected", "", lambda: self._on_boolean_action("smooth")),
            ("Boolean: Simplify Selected", "", lambda: self._on_boolean_action("simplify")),
            ("Boolean: Merge Same-Label Overlaps", "", lambda: self._on_boolean_action("merge_overlaps")),
            ("Toggle Dark / Light Theme", "Ctrl+Shift+T", self.toggle_theme),
            ("Toggle Magnifier Loupe", "Z", lambda: self.btn_loupe.toggle()),
            ("Toggle Ghost Layer", "G", lambda: self.btn_ghost.toggle()),
            ("Time Machine (Restore Backup)", "", self.open_time_machine),
            ("Export Dataset (YOLO / COCO / VOC / CSV)", "", self.open_export_dialog),
            ("Fit Image to View", "0", self.canvas.fit_to_view),
            ("Keyboard Shortcut Cheat-Sheet", "?", lambda: ShortcutCheatSheet(self).exec()),
            ("Help & Quick Tour", "F1", lambda: QuickTourDialog(self).exec()),
        ]
        CommandPalette(commands, self).exec()
