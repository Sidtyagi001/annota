"""Crisp procedural SVG icon library for ANNOTA (zero external icon assets needed)."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVGS: dict[str, str] = {
    "select": '<path d="M5 3l14 9-7 1.5L9 21 5 3z" stroke="{c}" stroke-width="2" fill="none" stroke-linejoin="round"/>',
    "polygon": '<polygon points="12,3 20,9 17,20 7,20 4,9" stroke="{c}" stroke-width="2" fill="none" stroke-linejoin="round"/><circle cx="12" cy="3" r="1.5" fill="{c}"/><circle cx="20" cy="9" r="1.5" fill="{c}"/><circle cx="17" cy="20" r="1.5" fill="{c}"/><circle cx="7" cy="20" r="1.5" fill="{c}"/><circle cx="4" cy="9" r="1.5" fill="{c}"/>',
    "rectangle": '<rect x="4" y="6" width="16" height="12" rx="1.5" stroke="{c}" stroke-width="2" fill="none"/>',
    "rotated_rect": '<g transform="rotate(-18 12 12)"><rect x="4" y="7" width="16" height="10" rx="1.5" stroke="{c}" stroke-width="2" fill="none"/></g>',
    "circle": '<circle cx="12" cy="12" r="8" stroke="{c}" stroke-width="2" fill="none"/>',
    "ellipse": '<ellipse cx="12" cy="12" rx="9" ry="5.5" stroke="{c}" stroke-width="2" fill="none"/>',
    "line": '<line x1="5" y1="19" x2="19" y2="5" stroke="{c}" stroke-width="2" stroke-linecap="round"/><circle cx="5" cy="19" r="1.8" fill="{c}"/><circle cx="19" cy="5" r="1.8" fill="{c}"/>',
    "linestrip": '<polyline points="3,18 9,8 15,15 21,6" stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "point": '<circle cx="12" cy="12" r="3" fill="{c}"/><line x1="12" y1="3" x2="12" y2="7" stroke="{c}" stroke-width="2" stroke-linecap="round"/><line x1="12" y1="17" x2="12" y2="21" stroke="{c}" stroke-width="2" stroke-linecap="round"/><line x1="3" y1="12" x2="7" y2="12" stroke="{c}" stroke-width="2" stroke-linecap="round"/><line x1="17" y1="12" x2="21" y2="12" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "lasso": '<path d="M12 4c5 0 8 3 8 7s-4 6-8 6c-5 0-8-2.5-8-6.5S7 4 12 4z" stroke="{c}" stroke-width="2" fill="none" stroke-dasharray="3 2"/><circle cx="12" cy="17" r="2" fill="{c}"/>',
    "split": '<rect x="3" y="6" width="18" height="12" rx="1.5" stroke="{c}" stroke-width="1.8" fill="none" stroke-opacity="0.65"/><line x1="3" y1="19" x2="21" y2="5" stroke="{c}" stroke-width="2.2" stroke-linecap="round"/>',
    "union": '<circle cx="9.5" cy="12" r="5.5" stroke="{c}" stroke-width="2" fill="{c}" fill-opacity="0.22"/><circle cx="14.5" cy="12" r="5.5" stroke="{c}" stroke-width="2" fill="{c}" fill-opacity="0.22"/>',
    "subtract": '<rect x="4" y="6" width="11" height="11" rx="1" stroke="{c}" stroke-width="2" fill="{c}" fill-opacity="0.25"/><rect x="10" y="10" width="10" height="9" rx="1" stroke="{c}" stroke-width="1.8" fill="none" stroke-dasharray="2.5 2"/>',
    "intersect": '<circle cx="9.5" cy="12" r="5.5" stroke="{c}" stroke-width="1.6" fill="none"/><circle cx="14.5" cy="12" r="5.5" stroke="{c}" stroke-width="1.6" fill="none"/><path d="M12 7.5a5.5 5.5 0 0 1 0 9a5.5 5.5 0 0 1 0-9z" fill="{c}"/>',
    "xor": '<rect x="4" y="6" width="10" height="10" stroke="{c}" stroke-width="2" fill="{c}" fill-opacity="0.25"/><rect x="10" y="10" width="10" height="9" stroke="{c}" stroke-width="2" fill="{c}" fill-opacity="0.25"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" stroke="{c}" stroke-width="2" fill="none" stroke-linejoin="round"/>',
    "save": '<path d="M5 4h11l3 3v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z" stroke="{c}" stroke-width="2" fill="none"/><rect x="8" y="4" width="7" height="5" stroke="{c}" stroke-width="1.6" fill="none"/><rect x="7" y="14" width="10" height="6" stroke="{c}" stroke-width="1.6" fill="none"/>',
    "undo": '<path d="M9 14L4 9l5-5" stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M4 9h10a6 6 0 1 1 0 12h-2" stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "redo": '<path d="M15 14l5-5-5-5" stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M20 9H10a6 6 0 1 0 0 12h2" stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "snap": '<path d="M7 4v7a5 5 0 0 0 10 0V4" stroke="{c}" stroke-width="2.2" fill="none" stroke-linecap="round"/><line x1="7" y1="4" x2="7" y2="7" stroke="{c}" stroke-width="3"/><line x1="17" y1="4" x2="17" y2="7" stroke="{c}" stroke-width="3"/>',
    "loupe": '<circle cx="11" cy="11" r="6" stroke="{c}" stroke-width="2" fill="none"/><line x1="15.5" y1="15.5" x2="20" y2="20" stroke="{c}" stroke-width="2.2" stroke-linecap="round"/>',
    "sun": '<circle cx="12" cy="12" r="4" stroke="{c}" stroke-width="2" fill="none"/><line x1="12" y1="2" x2="12" y2="5" stroke="{c}" stroke-width="2" stroke-linecap="round"/><line x1="12" y1="19" x2="12" y2="22" stroke="{c}" stroke-width="2" stroke-linecap="round"/><line x1="2" y1="12" x2="5" y2="12" stroke="{c}" stroke-width="2" stroke-linecap="round"/><line x1="19" y1="12" x2="22" y2="12" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "search": '<circle cx="11" cy="11" r="7" stroke="{c}" stroke-width="2" fill="none"/><line x1="16.5" y1="16.5" x2="21" y2="21" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "ghost": '<path d="M6 20v-8a6 6 0 1 1 12 0v8l-2-2-2 2-2-2-2 2-2-2-2 2z" stroke="{c}" stroke-width="1.9" fill="none" stroke-linejoin="round"/><circle cx="9.5" cy="11" r="1" fill="{c}"/><circle cx="14.5" cy="11" r="1" fill="{c}"/>',
    "history": '<circle cx="12" cy="12" r="8" stroke="{c}" stroke-width="2" fill="none"/><polyline points="12,7 12,12 16,14" stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "logo": '<rect x="2" y="2" width="20" height="20" rx="5" fill="{c}"/><polygon points="12,6 18,17 14.5,17 12,12 9.5,17 6,17" fill="#FFFFFF"/>',
}


def make_icon(name: str, color: str = "#CBD5E1", size: int = 20) -> QIcon:
    body = _SVGS.get(name, _SVGS["select"]).format(c=color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}">{body}</svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(QSize(size, size))
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    return QIcon(pm)


def make_pixmap(name: str, color: str = "#3B82F6", size: int = 24) -> QPixmap:
    return make_icon(name, color=color, size=size).pixmap(size, size)


def make_app_icon(color: str = "#3B82F6") -> QIcon:
    """Build a multi-resolution ANNOTA application icon for window titlebar & taskbar."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(make_pixmap("logo", color=color, size=sz))
    return icon
