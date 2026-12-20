"""Right Inspector panel: Labels, Layers, Smart Stats, and Boolean Toolkit."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from annota.core.models import ProjectConfig, Shape


def _color_dot(hex_color: str, size: int = 12) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(hex_color)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c if c.isValid() else QColor("#3B82F6"))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


class InspectorPanel(QFrame):
    """Right-side Figma/Linear-style inspector."""

    label_selected = Signal(str)
    label_added = Signal(str)
    layer_selected = Signal(str)  # shape uid
    layer_deleted = Signal(str)
    layer_visibility_toggled = Signal(str)
    boolean_action = Signal(str)  # union, subtract, intersect, xor, smooth, simplify, hull, bbox, expand, shrink, merge_overlaps, fill_gaps, rect_to_poly, flip_x
    status_button_clicked = Signal(str)  # done, flagged, rejected
    polygon_point_action = Signal(str)  # add, remove
    view_toggle = Signal(str, bool)  # show_labels, show_all
    pro_action = Signal(str)  # copy_sel, paste_sel, copy_all, copy_upcoming, del_all, del_upcoming, apply_label_all, continuity, restore_deleted, organize, validate_txt, motion_qc

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Inspector")
        self.setFixedWidth(268)
        self._config = ProjectConfig()
        self._shapes: list[Shape] = []
        self._active_label = ""
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # --- Image Status Quick Actions ---
        st_lbl = QLabel("IMAGE STATUS")
        st_lbl.setObjectName("SectionTitle")
        layout.addWidget(st_lbl)

        st_row = QHBoxLayout()
        st_row.setSpacing(5)
        self.btn_done = QPushButton("Done")
        self.btn_done.setToolTip("Mark image done (Ctrl+Enter)")
        self.btn_done.clicked.connect(lambda: self.status_button_clicked.emit("done"))
        self.btn_flag = QPushButton("Flag")
        self.btn_flag.setToolTip("Flag image for review (F)")
        self.btn_flag.clicked.connect(lambda: self.status_button_clicked.emit("flagged"))
        self.btn_reject = QPushButton("Reject")
        self.btn_reject.clicked.connect(lambda: self.status_button_clicked.emit("rejected"))
        for b in (self.btn_done, self.btn_flag, self.btn_reject):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            st_row.addWidget(b)
        layout.addLayout(st_row)

        # --- Labels Section ---
        lb_hdr = QLabel("LABELS")
        lb_hdr.setObjectName("SectionTitle")
        layout.addWidget(lb_hdr)

        add_row = QHBoxLayout()
        add_row.setSpacing(5)
        self.label_input = QLineEdit()
        self.label_input.setPlaceholderText("New label name...")
        self.label_input.returnPressed.connect(self._on_add_label)
        add_btn = QPushButton("+")
        add_btn.setFixedWidth(30)
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._on_add_label)
        add_row.addWidget(self.label_input)
        add_row.addWidget(add_btn)
        layout.addLayout(add_row)

        self.label_list = QListWidget()
        self.label_list.setMaximumHeight(165)
        self.label_list.itemClicked.connect(self._on_label_clicked)
        layout.addWidget(self.label_list)

        # --- Layers / Shapes Section ---
        ly_hdr_row = QHBoxLayout()
        ly_hdr = QLabel("LAYERS")
        ly_hdr.setObjectName("SectionTitle")
        self.layer_count_badge = QLabel("0")
        self.layer_count_badge.setObjectName("Badge")
        ly_hdr_row.addWidget(ly_hdr)
        ly_hdr_row.addStretch()
        ly_hdr_row.addWidget(self.layer_count_badge)
        layout.addLayout(ly_hdr_row)

        self.layer_list = QListWidget()
        self.layer_list.setMaximumHeight(160)
        self.layer_list.itemClicked.connect(self._on_layer_clicked)
        layout.addWidget(self.layer_list)

        # --- Polygon Point Add / Remove + View Toggles ---
        pt_row = QHBoxLayout()
        pt_row.setSpacing(4)
        self.btn_add_pt = QPushButton("+ Add Point")
        self.btn_add_pt.setToolTip("Insert a vertex on the longest edge (or click any edge directly)")
        self.btn_add_pt.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        self.btn_add_pt.clicked.connect(lambda: self.polygon_point_action.emit("add"))
        self.btn_rm_pt = QPushButton("− Remove Point")
        self.btn_rm_pt.setToolTip("Remove last vertex (or Shift+Click / Right-Click any vertex)")
        self.btn_rm_pt.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        self.btn_rm_pt.clicked.connect(lambda: self.polygon_point_action.emit("remove"))
        pt_row.addWidget(self.btn_add_pt)
        pt_row.addWidget(self.btn_rm_pt)
        layout.addLayout(pt_row)

        vt_row = QHBoxLayout()
        self.chk_show_labels = QCheckBox("Labels")
        self.chk_show_labels.setChecked(True)
        self.chk_show_labels.toggled.connect(lambda v: self.view_toggle.emit("show_labels", v))
        self.chk_show_all = QCheckBox("Annotations")
        self.chk_show_all.setChecked(True)
        self.chk_show_all.toggled.connect(lambda v: self.view_toggle.emit("show_all", v))
        vt_row.addWidget(self.chk_show_labels)
        vt_row.addWidget(self.chk_show_all)
        layout.addLayout(vt_row)

        # --- Pro Frame-Ops (ported from AnnotationEditorPro) ---
        pro_hdr = QLabel("FRAME BATCH & TOOLS")
        pro_hdr.setObjectName("SectionTitle")
        layout.addWidget(pro_hdr)

        pro_card = QFrame()
        pro_card.setObjectName("Card")
        pro_v = QVBoxLayout(pro_card)
        pro_v.setContentsMargins(6, 6, 6, 6)
        pro_v.setSpacing(5)

        pad_row = QHBoxLayout()
        pad_lbl = QLabel("Match Pad:")
        pad_lbl.setObjectName("Secondary")
        self.spin_pad = QSpinBox()
        self.spin_pad.setRange(0, 100)
        self.spin_pad.setValue(10)
        self.spin_pad.setSuffix(" px")
        pad_row.addWidget(pad_lbl)
        pad_row.addWidget(self.spin_pad)
        pro_v.addLayout(pad_row)

        pro_grid = QGridLayout()
        pro_grid.setSpacing(4)
        pro_btns = [
            ("Copy (Ctrl+C)", "copy_sel"),
            ("Paste (Ctrl+V)", "paste_sel"),
            ("Copy→All", "copy_all"),
            ("Copy→Next", "copy_upcoming"),
            ("Del→All", "del_all"),
            ("Del→Next", "del_upcoming"),
            ("Label→All", "apply_label_all"),
            ("Continuity", "continuity"),
            ("Organize", "organize"),
            ("TXT Check", "validate_txt"),
            ("Motion QC", "motion_qc"),
            ("Restore Del", "restore_deleted"),
        ]
        for idx, (txt, key) in enumerate(pro_btns):
            b = QPushButton(txt)
            b.setStyleSheet("padding: 4px 4px; font-size: 11px;")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.pro_action.emit(k))
            pro_grid.addWidget(b, idx // 2, idx % 2)
        pro_v.addLayout(pro_grid)
        layout.addWidget(pro_card)

        # --- Boolean & Geometry Toolkit ---
        bt_hdr = QLabel("BOOLEAN & GEOMETRY")
        bt_hdr.setObjectName("SectionTitle")
        layout.addWidget(bt_hdr)

        bt_card = QFrame()
        bt_card.setObjectName("Card")
        grid = QGridLayout(bt_card)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(4)

        ops = [
            ("Union", "union", "Merge selected shapes"),
            ("Subtract", "subtract", "Cut 2nd shape from 1st"),
            ("Intersect", "intersect", "Keep overlap only"),
            ("XOR", "xor", "Symmetric difference"),
            ("Smooth", "smooth", "Chaikin corner smoothing"),
            ("Simplify", "simplify", "Douglas-Peucker simplify"),
            ("Hull", "hull", "Convex hull"),
            ("To BBox", "bbox", "Convert to bounding box"),
            ("Expand +6", "expand", "Grow shape by 6px"),
            ("Shrink -6", "shrink", "Shrink shape by 6px"),
            ("Merge Dup", "merge_overlaps", "Merge same-label overlaps"),
            ("Rect→Poly", "rect_to_poly", "Convert rectangle to polygon"),
        ]
        for idx, (text, key, tip) in enumerate(ops):
            btn = QPushButton(text)
            btn.setToolTip(tip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("padding: 4px 4px; font-size: 11px;")
            btn.clicked.connect(lambda _=False, k=key: self.boolean_action.emit(k))
            grid.addWidget(btn, idx // 2, idx % 2)
        layout.addWidget(bt_card)

        # --- Smart Inspector Card ---
        si_hdr = QLabel("SMART INSPECTOR")
        si_hdr.setObjectName("SectionTitle")
        layout.addWidget(si_hdr)

        self.stats_card = QFrame()
        self.stats_card.setObjectName("Card")
        sc_layout = QVBoxLayout(self.stats_card)
        sc_layout.setContentsMargins(9, 8, 9, 8)
        sc_layout.setSpacing(3)
        self.stats_label = QLabel("Hover or select a shape to inspect area, perimeter, vertices, and type.")
        self.stats_label.setObjectName("Secondary")
        self.stats_label.setWordWrap(True)
        sc_layout.addWidget(self.stats_label)
        layout.addWidget(self.stats_card)

        layout.addStretch()
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    # --- Public updates ---

    def set_project_config(self, cfg: ProjectConfig, active_label: str = "") -> None:
        self._config = cfg
        if active_label:
            self._active_label = active_label
        self.refresh_labels()

    def refresh_labels(self) -> None:
        self.label_list.clear()
        for lb in self._config.labels:
            item = QListWidgetItem(_color_dot(lb.color), lb.name)
            item.setData(Qt.ItemDataRole.UserRole, lb.name)
            self.label_list.addItem(item)
            if lb.name == self._active_label:
                self.label_list.setCurrentItem(item)

    def set_active_label(self, name: str) -> None:
        self._active_label = name
        for i in range(self.label_list.count()):
            it = self.label_list.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == name:
                self.label_list.setCurrentItem(it)
                break

    def set_shapes(self, shapes: list[Shape], selected_uids: list[str] | None = None) -> None:
        self._shapes = shapes
        sel = set(selected_uids or [])
        self.layer_count_badge.setText(str(len(shapes)))
        self.layer_list.blockSignals(True)
        self.layer_list.clear()
        for s in shapes:
            col = self._config.color_for(s.label)
            prefix = "◉ " if s.visible else "○ "
            suffix = f"  [{s.shape_type[:4]}]"
            if s.confidence is not None:
                suffix += f" {int(s.confidence * 100)}%"
            item = QListWidgetItem(_color_dot(col), f"{prefix}{s.label}{suffix}")
            item.setData(Qt.ItemDataRole.UserRole, s.uid)
            self.layer_list.addItem(item)
            if s.uid in sel:
                item.setSelected(True)
        self.layer_list.blockSignals(False)

    def update_smart_stats(self, shape: Optional[Shape]) -> None:
        if shape is None:
            self.stats_label.setText("Hover or select a shape to inspect area, perimeter, vertices, and type.")
            return
        xmin, ymin, xmax, ymax = shape.bbox()
        w, h = xmax - xmin, ymax - ymin
        area = shape.area_approx()
        perim = shape.perimeter()
        holes_info = f"\nHoles: {len(shape.holes)}" if shape.holes else ""
        conf_info = f"\nConfidence: {shape.confidence:.2f}" if shape.confidence is not None else ""
        self.stats_label.setText(
            f"<b>{shape.label}</b> ({shape.shape_type})<br/>"
            f"Vertices: {len(shape.points)} &nbsp;•&nbsp; Box: {w:.0f}×{h:.0f}px<br/>"
            f"Area: {area:,.0f} px² &nbsp;•&nbsp; Perim: {perim:,.0f} px"
            f"{holes_info.replace(chr(10), '<br/>')}"
            f"{conf_info.replace(chr(10), '<br/>')}"
        )

    def _on_add_label(self) -> None:
        name = self.label_input.text().strip()
        if not name:
            return
        self.label_input.clear()
        self.label_added.emit(name)

    def _on_label_clicked(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.ItemDataRole.UserRole)
        if name:
            self._active_label = name
            self.label_selected.emit(name)

    def _on_layer_clicked(self, item: QListWidgetItem) -> None:
        uid = item.data(Qt.ItemDataRole.UserRole)
        if uid:
            self.layer_selected.emit(uid)
