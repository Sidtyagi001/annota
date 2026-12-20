"""Design system tokens and QSS stylesheet generator (Dark + Light themes).

Inspired by Figma + Linear + VS Code:
- Crisp hairline borders
- Single customizable accent colour
- Rounded cards and controls
- Subtle depth hierarchy between canvas, panels, and elevated surfaces
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeTokens:
    name: str
    bg_app: str
    bg_canvas: str
    bg_panel: str
    bg_card: str
    bg_elevated: str
    bg_hover: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    success: str
    warning: str
    danger: str
    info: str
    scrollbar: str


def build_tokens(mode: str = "dark", accent: str = "#3B82F6") -> ThemeTokens:
    if mode == "light":
        return ThemeTokens(
            name="light",
            bg_app="#F4F5F7",
            bg_canvas="#E5E7EB",
            bg_panel="#FFFFFF",
            bg_card="#F9FAFB",
            bg_elevated="#FFFFFF",
            bg_hover="#EEF2F6",
            border="#E2E8F0",
            border_strong="#CBD5E1",
            text_primary="#0F172A",
            text_secondary="#475569",
            text_muted="#94A3B8",
            accent=accent,
            accent_hover="#2563EB",
            accent_soft="rgba(59, 130, 246, 0.14)",
            success="#10B981",
            warning="#F59E0B",
            danger="#EF4444",
            info="#06B6D4",
            scrollbar="#CBD5E1",
        )
    return ThemeTokens(
        name="dark",
        bg_app="#0D0F14",
        bg_canvas="#080A0E",
        bg_panel="#12151C",
        bg_card="#181C26",
        bg_elevated="#1E2330",
        bg_hover="#232938",
        border="#232836",
        border_strong="#323A4E",
        text_primary="#F1F5F9",
        text_secondary="#94A3B8",
        text_muted="#64748B",
        accent=accent,
        accent_hover="#60A5FA",
        accent_soft="rgba(59, 130, 246, 0.18)",
        success="#10B981",
        warning="#F59E0B",
        danger="#EF4444",
        info="#06B6D4",
        scrollbar="#2E3548",
    )


def build_qss(t: ThemeTokens) -> str:
    return f"""
    * {{
        font-family: "Segoe UI", "Inter", "SF Pro Text", sans-serif;
        font-size: 12px;
        color: {t.text_primary};
        outline: none;
    }}

    QMainWindow, QDialog {{
        background-color: {t.bg_app};
    }}

    QWidget#CentralRoot, QStackedWidget {{
        background-color: {t.bg_app};
    }}

    QWidget {{
        background-color: transparent;
    }}

    /* --- Top Header Bar --- */
    QFrame#TopBar {{
        background-color: {t.bg_panel};
        border-bottom: 1px solid {t.border};
    }}

    QLabel#BrandTitle {{
        font-size: 14px;
        font-weight: 700;
        letter-spacing: 1.5px;
        color: {t.text_primary};
    }}

    QLabel#Breadcrumb {{
        color: {t.text_secondary};
        font-size: 12px;
    }}

    QPushButton#ModeTab {{
        background-color: transparent;
        color: {t.text_secondary};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px 11px;
        font-weight: 500;
        font-size: 11px;
        letter-spacing: 0.4px;
    }}
    QPushButton#ModeTab:hover {{
        background-color: {t.bg_hover};
        color: {t.text_primary};
    }}
    QPushButton#ModeTab:checked {{
        background-color: {t.accent_soft};
        color: {t.accent_hover if t.name == "dark" else t.accent};
        border: 1px solid {t.accent};
        font-weight: 600;
    }}

    /* --- Left Tool Rail --- */
    QFrame#ToolRail {{
        background-color: {t.bg_panel};
        border-right: 1px solid {t.border};
    }}

    QToolButton#ToolBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 6px;
        margin: 1px 0px;
    }}
    QToolButton#ToolBtn:hover {{
        background-color: {t.bg_hover};
        border-color: {t.border_strong};
    }}
    QToolButton#ToolBtn:checked {{
        background-color: {t.accent_soft};
        border: 1px solid {t.accent};
    }}

    /* --- Right Inspector --- */
    QFrame#Inspector {{
        background-color: {t.bg_panel};
        border-left: 1px solid {t.border};
    }}

    /* --- Bottom Filmstrip --- */
    QFrame#Filmstrip {{
        background-color: {t.bg_panel};
        border-top: 1px solid {t.border};
    }}

    /* --- Cards & Panels --- */
    QFrame#Card {{
        background-color: {t.bg_card};
        border: 1px solid {t.border};
        border-radius: 10px;
    }}
    QFrame#Card:hover {{
        border-color: {t.border_strong};
    }}

    QLabel#SectionTitle {{
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.9px;
        color: {t.text_muted};
        padding: 4px 2px 2px 2px;
    }}

    QLabel#Muted {{
        color: {t.text_muted};
    }}

    QLabel#Secondary {{
        color: {t.text_secondary};
    }}

    QLabel#Badge {{
        background-color: {t.bg_elevated};
        border: 1px solid {t.border};
        border-radius: 10px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
        color: {t.text_secondary};
    }}

    /* --- Buttons --- */
    QPushButton {{
        background-color: {t.bg_elevated};
        color: {t.text_primary};
        border: 1px solid {t.border_strong};
        border-radius: 7px;
        padding: 6px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {t.bg_hover};
        border-color: {t.accent};
    }}
    QPushButton:pressed {{
        background-color: {t.accent_soft};
    }}
    QPushButton:disabled {{
        color: {t.text_muted};
        background-color: {t.bg_card};
        border-color: {t.border};
    }}

    QPushButton#PrimaryBtn {{
        background-color: {t.accent};
        color: #FFFFFF;
        border: 1px solid {t.accent};
        font-weight: 600;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {t.accent_hover};
        border-color: {t.accent_hover};
    }}

    QPushButton#DangerBtn {{
        background-color: rgba(239, 68, 68, 0.14);
        color: {t.danger};
        border: 1px solid rgba(239, 68, 68, 0.45);
    }}
    QPushButton#DangerBtn:hover {{
        background-color: {t.danger};
        color: #FFFFFF;
    }}

    QPushButton#GhostBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px 8px;
        color: {t.text_secondary};
    }}
    QPushButton#GhostBtn:hover {{
        background-color: {t.bg_hover};
        color: {t.text_primary};
    }}

    /* --- Inputs --- */
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {t.bg_card};
        color: {t.text_primary};
        border: 1px solid {t.border_strong};
        border-radius: 7px;
        padding: 5px 8px;
        selection-background-color: {t.accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{
        border-color: {t.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {t.bg_elevated};
        border: 1px solid {t.border_strong};
        border-radius: 6px;
        selection-background-color: {t.accent_soft};
    }}

    /* --- Lists, Trees, Tables --- */
    QListWidget, QTreeWidget, QTableWidget {{
        background-color: {t.bg_card};
        border: 1px solid {t.border};
        border-radius: 8px;
        padding: 3px;
        gridline-color: {t.border};
    }}
    QListWidget::item {{
        border-radius: 6px;
        padding: 5px 8px;
        margin: 1px 0px;
    }}
    QListWidget::item:hover {{
        background-color: {t.bg_hover};
    }}
    QListWidget::item:selected {{
        background-color: {t.accent_soft};
        color: {t.text_primary};
        border: 1px solid {t.accent};
    }}
    QHeaderView::section {{
        background-color: {t.bg_elevated};
        color: {t.text_secondary};
        border: none;
        border-bottom: 1px solid {t.border};
        padding: 6px 8px;
        font-weight: 600;
        font-size: 11px;
    }}

    /* --- Status Bar --- */
    QStatusBar {{
        background-color: {t.bg_panel};
        border-top: 1px solid {t.border};
        color: {t.text_secondary};
        font-size: 11px;
    }}
    QStatusBar::item {{
        border: none;
    }}

    /* --- Tabs --- */
    QTabWidget::pane {{
        border: 1px solid {t.border};
        border-radius: 8px;
        background-color: {t.bg_panel};
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {t.text_secondary};
        padding: 6px 12px;
        border-bottom: 2px solid transparent;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: {t.text_primary};
        border-bottom: 2px solid {t.accent};
    }}

    /* --- Progress Bar --- */
    QProgressBar {{
        background-color: {t.bg_card};
        border: 1px solid {t.border};
        border-radius: 5px;
        text-align: center;
        height: 10px;
    }}
    QProgressBar::chunk {{
        background-color: {t.accent};
        border-radius: 4px;
    }}

    /* --- Scrollbars --- */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {t.scrollbar};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {t.scrollbar};
        border-radius: 4px;
        min-width: 24px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}

    /* --- Menus & Tooltips --- */
    QMenu {{
        background-color: {t.bg_elevated};
        border: 1px solid {t.border_strong};
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 18px 6px 10px;
        border-radius: 5px;
    }}
    QMenu::item:selected {{
        background-color: {t.accent_soft};
    }}
    QToolTip {{
        background-color: {t.bg_elevated};
        color: {t.text_primary};
        border: 1px solid {t.border_strong};
        border-radius: 6px;
        padding: 5px 8px;
        font-size: 11px;
    }}
    QSplitter::handle {{
        background-color: {t.border};
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {t.border_strong};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
        background: {t.accent};
    }}
    """
