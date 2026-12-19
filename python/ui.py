"""Every PySide6 widget in MyDiary, plus the theme they wear.

Imports everything it needs from ``main.py``, which knows nothing about
Qt. That one-way direction is what keeps the two modules free of an
import cycle."""

from __future__ import annotations

import main

import gc
import os
import random

from PySide6.QtCore import QDate, QEvent, QLocale, QRect, QRectF, QSettings, QSize, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QCloseEvent, QColor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QKeySequence, QPainter, QPalette, QPen, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QAbstractItemView, QAbstractScrollArea, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QStatusBar, QTableWidget, QTableWidgetItem, QTextEdit, QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget
from dataclasses import dataclass
from pathlib import Path
from main import ALL_PERIODS, CREDENTIALS_URL, DAY, DiaryEntry, DriveAuthError, DriveSync, DriveSyncError, EncryptionDowngradeError, GRANULARITY_LABELS, IMPORT_ALL, ImportPlan, LocalStorage, MIN_PASSWORD_LENGTH, MONTH, NotEncryptedError, PasswordTooShortError, SKIP_EXISTING, SyncReport, WordImportError, WrongPasswordError, YEAR, analyse, count_words, is_encrypted, is_encrypted_header, now_iso, plan_import, read_entries, run_import, today_str, unlock_storage, validate_password


# --------------------------------------------------------------------------
# theme.py
# --------------------------------------------------------------------------

"""Shared Qt helpers: locale, fonts, styling, word-count formatting.

Design notes
------------
The app is monochrome: black text on white, with a scale of greys for
borders, fills and hover states. Hierarchy comes from weight, size and spacing
rather than colour, which keeps a diary readable for long sessions and prints
cleanly. Everything is set in Arial, with sensible cross-platform fallbacks.

Greys are picked so that every foreground/background pair clears WCAG AA
(4.5:1 for resting text, 3.5:1 for transient hover states); the test suite
asserts this so a future tweak cannot quietly make text unreadable.
"""


import os
from dataclasses import dataclass

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QPalette,
    QTextBlockFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QApplication, QWidget

# --- palette ---------------------------------------------------------------

# Pure white for anything that holds content.
BACKGROUND_COLOR = "#ffffff"
# Light grey for window chrome, panels and headers.
SURFACE_COLOR = "#f7f7f7"
SURFACE_ALT_COLOR = "#efefef"
# Selection and hover fills, darkest to lightest.
SELECTION_COLOR = "#e4e4e4"
HOVER_COLOR = "#f0f0f0"
BORDER_COLOR = "#dcdcdc"
BORDER_STRONG_COLOR = "#b4b4b4"
# Black body text, grey for secondary information.
TEXT_COLOR = "#000000"
TEXT_MUTED_COLOR = "#5a5a5a"
TEXT_ON_DARK_COLOR = "#ffffff"
AXIS_COLOR = "#b4b4b4"

# Backwards-compatible aliases used elsewhere in the app.
MUTED_BG = SURFACE_ALT_COLOR
HIGHLIGHT_BG = SELECTION_COLOR
WINDOW_COLOR = SURFACE_COLOR
ACCENT_COLOR = TEXT_COLOR
ACCENT_DARK_COLOR = TEXT_COLOR

THEME_LIGHT = "light"
THEME_DARK = "dark"
THEME_LABELS = {
    THEME_LIGHT: "Light",
    THEME_DARK: "Dark",
}
THEME_SETTING_KEY = "appearance/theme"
AUTO_LOCK_SETTING_KEY = "security/auto_lock_minutes"
DEFAULT_AUTO_LOCK_MINUTES = 15
MIN_AUTO_LOCK_MINUTES = 0
MAX_AUTO_LOCK_MINUTES = 240

# Soft dark palette (charcoal/slate grey, never pure #000000).
DARK_BACKGROUND_COLOR = "#25262b"
DARK_SURFACE_COLOR = "#1c1d21"
DARK_SURFACE_ALT_COLOR = "#2f3137"
DARK_SELECTION_COLOR = "#3e424b"
DARK_HOVER_COLOR = "#34373f"
DARK_BORDER_COLOR = "#383a42"
DARK_BORDER_STRONG_COLOR = "#505460"
DARK_TEXT_COLOR = "#e6e8ec"
DARK_TEXT_MUTED_COLOR = "#9ba0aa"
DARK_ACCENT_COLOR = "#d8dce3"
DARK_TEXT_ON_ACCENT_COLOR = "#1c1d21"

_current_theme = THEME_LIGHT


def current_theme() -> str:
    return _current_theme


def set_current_theme(theme: str) -> None:
    global _current_theme
    _current_theme = THEME_DARK if theme == THEME_DARK else THEME_LIGHT


def load_theme(settings) -> str:
    if settings is None:
        return THEME_LIGHT
    val = str(settings.value(THEME_SETTING_KEY, THEME_LIGHT) or THEME_LIGHT).strip().lower()
    return THEME_DARK if val == THEME_DARK else THEME_LIGHT


def save_theme(settings, theme: str) -> None:
    if settings is None:
        return
    settings.setValue(THEME_SETTING_KEY, THEME_DARK if theme == THEME_DARK else THEME_LIGHT)
    settings.sync()


def load_auto_lock_minutes(settings) -> int:
    if settings is None:
        return DEFAULT_AUTO_LOCK_MINUTES
    raw = settings.value(AUTO_LOCK_SETTING_KEY, DEFAULT_AUTO_LOCK_MINUTES)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_AUTO_LOCK_MINUTES
    return min(max(value, MIN_AUTO_LOCK_MINUTES), MAX_AUTO_LOCK_MINUTES)


def save_auto_lock_minutes(settings, minutes: int) -> None:
    if settings is None:
        return
    clamped = min(max(int(minutes), MIN_AUTO_LOCK_MINUTES), MAX_AUTO_LOCK_MINUTES)
    settings.setValue(AUTO_LOCK_SETTING_KEY, clamped)
    settings.sync()


def theme_colors(theme: str | None = None) -> dict[str, str]:
    active = theme or _current_theme
    if active == THEME_DARK:
        return {
            "bg": DARK_BACKGROUND_COLOR,
            "surface": DARK_SURFACE_COLOR,
            "surface_alt": DARK_SURFACE_ALT_COLOR,
            "selection": DARK_SELECTION_COLOR,
            "hover": DARK_HOVER_COLOR,
            "border": DARK_BORDER_COLOR,
            "border_strong": DARK_BORDER_STRONG_COLOR,
            "text": DARK_TEXT_COLOR,
            "text_muted": DARK_TEXT_MUTED_COLOR,
            "accent": DARK_ACCENT_COLOR,
            "text_on_accent": DARK_TEXT_ON_ACCENT_COLOR,
            "btn_hover": "#c5cad3",
            "btn_pressed": "#b3b8c2",
        }
    return {
        "bg": BACKGROUND_COLOR,
        "surface": SURFACE_COLOR,
        "surface_alt": SURFACE_ALT_COLOR,
        "selection": SELECTION_COLOR,
        "hover": HOVER_COLOR,
        "border": BORDER_COLOR,
        "border_strong": BORDER_STRONG_COLOR,
        "text": TEXT_COLOR,
        "text_muted": TEXT_MUTED_COLOR,
        "accent": TEXT_COLOR,
        "text_on_accent": TEXT_ON_DARK_COLOR,
        "btn_hover": "#242424",
        "btn_pressed": "#3d3d3d",
    }

# QDate.toString() only reliably accepts the Qt format syntax in PySide6, so we
# go through ISODate (yyyy-MM-dd) which is byte-identical to models.DATE_FORMAT.
QT_DATE_FORMAT = "yyyy-MM-dd"

# The whole UI is English. Without this, a zh_HK/zh_TW system locale makes Qt
# render QDateEdit digits as CJK compatibility ideographs (U+3022 and friends),
# so "2026-09-26" appears as mojibake.
APP_LOCALE = "en_US"


def apply_locale() -> None:
    """Force English formatting for dates and numbers before any widget exists."""
    QLocale.setDefault(QLocale(APP_LOCALE))


def str_to_qdate(text: str) -> QDate:
    return QDate.fromString(text, Qt.DateFormat.ISODate)


def qdate_to_str(value: QDate) -> str:
    return value.toString(Qt.DateFormat.ISODate)


# --- fonts -----------------------------------------------------------------

# Latin faces, in order of preference. Arial is what the diary is specified to
# use, the rest are metric-compatible or broadly available stand-ins.
PREFERRED_FONTS = [
    "Arial",
    "Helvetica",
    "Liberation Sans",
    "Segoe UI",
    "DejaVu Sans",
    "Times New Roman",
]

# Arial contains no CJK glyphs, so Qt has to substitute *something* for Chinese
# text. Left to itself it picks per machine and per run, which is why the body
# used to change typeface mid-paragraph. Naming the candidates explicitly, in a
# fixed order, makes the substitution deliberate and identical on every machine.
CJK_FALLBACK_FONTS = [
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "PingFang SC",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "Hiragino Sans GB",
    "SimHei",
    "SimSun",
    "Songti SC",
]

# Set MYDIARY_FONT to a single family to render Latin *and* Chinese in one
# typeface, e.g. "Microsoft YaHei". Only worth doing if you would rather have
# one consistent face than Arial for English.
FORCED_FONT = os.environ.get("MYDIARY_FONT", "").strip()

# Arial has a tall x-height, so a slightly smaller point size reads the same as
# a serif face would at the next size up.
BODY_FONT_SIZE = 9
WRITING_FONT_SIZE = 10

# Point size per label role, so headings stay prominent without a second
# typeface. Roles are applied by apply_role_fonts().
ROLE_SIZES = {
    "title": 14,
    "subtitle": 9,
    "statValue": 14,
    "heading": 12,
}

_font_stack: list[str] | None = None
_cached_sorted_families: list[str] | None = None


def cached_font_families() -> list[str]:
    """Query and sort system font families once per session."""
    global _cached_sorted_families
    if _cached_sorted_families is not None:
        return _cached_sorted_families
    if QApplication.instance() is None:
        return []
    _cached_sorted_families = sorted(QFontDatabase.families())
    return _cached_sorted_families


def _resolve_font_stack() -> list[str]:
    """Ordered families handed to QFont.setFamilies().

    Qt walks this list per character and takes the first family that actually
    has the glyph, so English lands on Arial and Chinese on the first available
    CJK face. Filtering to installed families up front keeps the resolution
    identical everywhere instead of leaving it to the platform's font-linking.
    """
    global _font_stack
    if _font_stack is not None:
        return _font_stack

    if FORCED_FONT:
        _font_stack = [FORCED_FONT]
        return _font_stack

    wanted = PREFERRED_FONTS + CJK_FALLBACK_FONTS
    # QFontDatabase needs a live QGuiApplication; asking before one exists
    # aborts the process, so keep the full list and let Qt substitute.
    if QApplication.instance() is None:
        _font_stack = list(wanted)
        return _font_stack

    installed = set(cached_font_families())
    if not installed:
        # A headless Qt build reports no families at all. Passing the full list
        # is harmless: Qt ignores names it cannot resolve.
        _font_stack = list(wanted)
        return _font_stack

    _font_stack = [name for name in wanted if name in installed]
    if not _font_stack:
        _font_stack = [QFont().defaultFamily() or "Arial"]
    return _font_stack


def pick_font_family() -> str:
    """The family used for English text, for logging and for tests."""
    return _resolve_font_stack()[0]


def resolve_font_stack() -> list[str]:
    """The ordered family list the app renders with, for callers that show it."""
    return list(_resolve_font_stack())


def build_font(size: int = BODY_FONT_SIZE, bold: bool = False) -> QFont:
    font = QFont()
    font.setFamilies(_resolve_font_stack())
    font.setPointSize(size)
    font.setBold(bold)
    return font


# --- user text styles -------------------------------------------------------

# Bounds for the Settings dialog. 8pt is still legible and 28pt is a heading;
# outside those the app stops looking like the rest of the interface.
MIN_STYLE_SIZE = 8
MAX_STYLE_SIZE = 28
DEFAULT_LINE_SPACING = 1.0
MIN_LINE_SPACING = 0.8
MAX_LINE_SPACING = 3.0
LINE_SPACING_STEP = 0.1

# QSettings keys. The prefix keeps the writer's choices apart from the window
# geometry, which lives in the same store.
TITLE_STYLE_PREFIX = "style/title"
BODY_STYLE_PREFIX = "style/body"


@dataclass(frozen=True)
class TextStyle:
    """A user-chosen typeface for the title field or the body editor.

    Empty or zero values mean "leave it alone", so a fresh install and a
    half-filled settings file both fall back to the shared stack and the role's
    normal point size rather than to an arbitrary number.
    """

    family: str = ""        # "" -> the shared font stack
    size: int = 0           # 0   -> the role's default size
    line_spacing: float = 0.0  # 0.0 -> single spacing

    def font(self, default_size: int, bold: bool = False) -> QFont:
        """The QFont this style asks for, given the role's default size."""
        font = build_font(self.size or default_size, bold)
        if self.family:
            # Keep the CJK fallbacks after the chosen face, so Chinese still
            # renders when the chosen family is Latin-only, as Arial is.
            font.setFamilies([self.family] + _resolve_font_stack())
        return font

    def line_height_px(self, default_size: int) -> int:
        """Line height in pixels for a QTextEdit, or 0 for the font default.

        Qt 6.9 in this PySide6 build exposes neither QFont line spacing nor any
        working per-block line height for QPlainTextEdit, so line spacing is
        applied as an explicit pixel height on each block instead.
        """
        if self.line_spacing <= 0:
            return 0
        font = self.font(default_size)
        return max(
            MIN_LINE_HEIGHT_PX,
            int(round(QFontMetrics(font).lineSpacing() * self.line_spacing)),
        )

    def is_default(self) -> bool:
        return not (self.family or self.size or self.line_spacing)


# Anything under this is unreadable, whatever the multiplier says.
MIN_LINE_HEIGHT_PX = 8

_title_style = TextStyle()
_body_style = TextStyle()


def set_text_styles(title: TextStyle, body: TextStyle) -> None:
    """Remember the user's choices so apply_role_fonts() can pick them up."""
    global _title_style, _body_style
    _title_style, _body_style = title, body


def title_style() -> TextStyle:
    return _title_style


def body_style() -> TextStyle:
    return _body_style


def reset_text_styles() -> None:
    set_text_styles(TextStyle(), TextStyle())


def _style_value(value, fallback):
    if value is None:
        return fallback
    try:
        return type(fallback)(value)
    except (TypeError, ValueError):
        return fallback


def load_text_styles(settings) -> tuple[TextStyle, TextStyle]:
    """Read both styles from QSettings, ignoring anything unusable."""

    def read(prefix: str) -> TextStyle:
        return TextStyle(
            family=str(settings.value(f"{prefix}/family", "") or ""),
            size=_style_value(settings.value(f"{prefix}/size"), 0),
            line_spacing=_style_value(
                settings.value(f"{prefix}/line_spacing"), 0.0
            ),
        )

    title, body = read(TITLE_STYLE_PREFIX), read(BODY_STYLE_PREFIX)
    title = TextStyle(
        title.family,
        min(max(title.size, 0), MAX_STYLE_SIZE),
        min(max(title.line_spacing, 0.0), MAX_LINE_SPACING),
    )
    body = TextStyle(
        body.family,
        min(max(body.size, 0), MAX_STYLE_SIZE),
        min(max(body.line_spacing, 0.0), MAX_LINE_SPACING),
    )
    return title, body


def save_text_styles(settings, title: TextStyle, body: TextStyle) -> None:
    for prefix, style in (
        (TITLE_STYLE_PREFIX, title),
        (BODY_STYLE_PREFIX, body),
    ):
        settings.setValue(f"{prefix}/family", style.family)
        settings.setValue(f"{prefix}/size", style.size)
        settings.setValue(f"{prefix}/line_spacing", style.line_spacing)
    settings.sync()


def apply_line_height(editor, line_height: int) -> None:
    """Set an explicit line height on every block of a QTextEdit.

    ``line_height`` of 0 restores the font's own single spacing. New text has to
    be handled too, so callers connect this to the editor's change signal; a
    diary is small enough that walking its blocks costs nothing, and doing it on
    every keystroke keeps what is on screen correct.

    Writing a block format emits ``textChanged`` again, so blocks whose format
    already matches are left alone. Without that check the caller would recurse
    until the interpreter gave up.
    """
    if not hasattr(editor, "document"):
        return
    height = float(line_height or 0.0)
    mode = (
        QTextBlockFormat.FixedHeight.value
        if line_height
        else QTextBlockFormat.SingleHeight.value
    )
    document = editor.document()
    block = document.begin()
    while block.isValid():
        current = block.blockFormat()
        if (
            int(current.lineHeightType()) != mode
            or abs(current.lineHeight() - height) > 0.01
        ):
            cursor = QTextCursor(block)
            fmt = QTextBlockFormat(current)
            fmt.setLineHeight(height, mode)
            cursor.setBlockFormat(fmt)
        block = block.next()


# --- style sheet -----------------------------------------------------------

def build_style_sheet(c: dict[str, str]) -> str:
    return f"""
QMainWindow, QDialog {{
    background: {c["surface"]}; color: {c["text"]};
}}
QWidget {{
    color: {c["text"]};
    font-size: {BODY_FONT_SIZE}pt;
}}

/* --- toolbar --- */
QToolBar {{
    background: {c["bg"]};
    border: none;
    border-bottom: 1px solid {c["border"]};
    padding: 6px 12px;
    spacing: 6px;
}}
QToolBar QToolButton {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 6px;
    padding: 5px 12px;
    margin: 0 1px;
    font-weight: 500;
}}
QToolBar QToolButton:hover {{
    background: {c["hover"]}; border-color: {c["border_strong"]};
}}
QToolBar QToolButton:pressed {{ background: {c["selection"]}; }}
QToolBar QToolButton:disabled {{
    background: {c["surface"]}; color: {c["text_muted"]};
    border-color: {c["border"]};
}}
QToolBar::separator {{
    background: {c["border"]}; width: 1px; margin: 4px 6px;
}}

/* --- text inputs ---
   QTextEdit appears in the selector list because the body editor is one, and
   the role rules below set point sizes in code rather than here, so that a
   size chosen in Settings is not overwritten by the style sheet. */
QLineEdit, QDateEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 6px;
    padding: 4px 8px;
    selection-background-color: {c["selection"]};
    selection-color: {c["text"]};
}}
QLineEdit:hover, QDateEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {c["border_strong"]};
}}
QLineEdit:focus, QDateEdit:focus, QPlainTextEdit:focus,
QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {c["accent"]};
}}
QLineEdit:disabled, QDateEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    background: {c["surface"]}; color: {c["text_muted"]};
}}
/* The entry title reads as a document heading rather than a form field. The
   family, size and weight come from apply_role_fonts() so Settings can change
   them; only the padding and border are decided here. */
QLineEdit[role="heading"] {{
    font-weight: bold;
    padding: 5px 8px;
    border-radius: 6px;
}}
/* Diary text gets a touch more size, since it is what gets read. */
QPlainTextEdit[role="writing"], QTextEdit[role="writing"] {{
    padding: 12px 14px;
    border-radius: 8px;
}}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox::down-arrow {{
    width: 0; height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {c["text"]};
    margin-right: 7px;
}}
QComboBox QAbstractItemView {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 6px;
    padding: 4px;
    outline: none;
    selection-background-color: {c["selection"]};
    selection-color: {c["text"]};
}}

/* --- entry list & directory tree --- */
QListWidget, QTreeWidget {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
    outline: none;
    padding: 3px;
}}
QTreeWidget {{
    show-decoration-selected: 1;
}}
QListWidget::item {{
    padding: 4px 7px;
    border-radius: 5px;
    color: {c["text"]};
    border-left: 2px solid transparent;
}}
QTreeWidget::item {{
    padding: 3px 4px;
    border-radius: 4px;
    color: {c["text"]};
}}
QListWidget::item:hover, QTreeWidget::item:hover {{
    background: {c["hover"]}; color: {c["text"]};
}}
QTreeWidget::branch:hover {{
    background: {c["hover"]};
}}
QListWidget::item:selected {{
    background: {c["selection"]};
    color: {c["text"]};
    border-left: 2px solid {c["accent"]};
}}
QTreeWidget::item:selected {{
    background: {c["selection"]};
    color: {c["text"]};
}}
QTreeWidget::branch:selected {{
    background: {c["selection"]};
}}
QListWidget::item:selected:hover, QTreeWidget::item:selected:hover {{
    background: {c["selection"]}; color: {c["text"]};
}}

/* --- cards & dividers --- */
QFrame[role="card"] {{
    background: {c["bg"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
}}
QFrame[role="divider"] {{
    background: {c["border"]};
    border: none;
}}

/* --- buttons --- */
QPushButton {{
    background: {c["accent"]};
    color: {c["text_on_accent"]};
    border: 1px solid {c["accent"]};
    border-radius: 6px;
    padding: 5px 14px;
    font-weight: 600;
}}
QPushButton:hover {{ background: {c["btn_hover"]}; border-color: {c["btn_hover"]}; }}
QPushButton:pressed {{ background: {c["btn_pressed"]}; }}
QPushButton:disabled {{
    background: {c["surface"]};
    color: {c["text_muted"]};
    border-color: {c["border"]};
}}
QPushButton[flat="true"] {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border_strong"]};
    font-weight: 600;
}}
QPushButton[flat="true"]:hover {{
    background: {c["hover"]}; border-color: {c["accent"]};
}}
QPushButton[danger="true"] {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["accent"]};
}}
QPushButton[danger="true"]:hover {{ background: {c["accent"]}; color: {c["text_on_accent"]}; }}
QPushButton[role="iconBtn"] {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 5px;
    padding: 2px 7px;
    font-weight: 600;
}}
QPushButton[role="iconBtn"]:hover {{
    background: {c["hover"]}; border-color: {c["border_strong"]};
}}
QPushButton[role="iconBtn"]:pressed {{
    background: {c["selection"]};
}}

/* --- containers --- */
QGroupBox {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
    margin-top: 11px;
    padding: 10px 9px 9px 9px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 1px 6px;
    color: {c["text"]};
    font-weight: 600;
}}
QTabWidget::pane {{
    border: 1px solid {c["border"]};
    border-radius: 8px;
    background: {c["bg"]};
    top: -1px;
}}
QTabBar::tab {{
    background: {c["surface"]};
    color: {c["text_muted"]};
    padding: 5px 13px;
    border: 1px solid {c["border"]};
    border-bottom: 2px solid transparent;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    background: {c["bg"]};
    color: {c["text"]};
    border-bottom: 2px solid {c["accent"]};
}}
QTabBar::tab:hover:!selected {{ background: {c["hover"]}; }}

/* --- tables --- */
QTableWidget {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
    gridline-color: {c["surface_alt"]};
    alternate-background-color: {c["surface"]};
    selection-background-color: {c["selection"]};
    selection-color: {c["text"]};
}}
QHeaderView::section {{
    background: {c["surface_alt"]};
    color: {c["text"]};
    border: none;
    border-bottom: 2px solid {c["accent"]};
    padding: 5px 8px;
    font-weight: 600;
}}

/* --- labels ---
   Point sizes per role are applied by apply_role_fonts() because the font
   database cannot be queried while this module is imported. */
QLabel {{ background: transparent; color: {c["text"]}; }}
QLabel[role="title"] {{ font-weight: bold; color: {c["text"]}; }}
QLabel[role="subtitle"] {{ color: {c["text_muted"]}; font-weight: 600; }}
QLabel[role="hint"] {{ color: {c["text_muted"]}; }}
QLabel[role="error"] {{ color: {c["text"]}; font-weight: 600; }}
QLabel[role="statValue"] {{ font-weight: bold; color: {c["text"]}; }}
QLabel[role="statLabel"] {{ color: {c["text_muted"]}; }}
QLabel[role="badge"] {{
    background: {c["surface_alt"]}; color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 5px; padding: 2px 8px;
}}

/* --- status / progress --- */
QStatusBar {{
    background: {c["surface"]};
    color: {c["text_muted"]};
    border-top: 1px solid {c["border"]};
}}
QStatusBar::item {{ border: none; }}
QProgressBar {{
    border: 1px solid {c["border"]};
    border-radius: 6px;
    background: {c["bg"]};
    color: {c["text"]};
    text-align: center;
    font-weight: 600;
}}
QProgressBar::chunk {{
    background: {c["accent"]}; border-radius: 4px;
}}

/* --- misc --- */
QCheckBox, QRadioButton {{ color: {c["text"]}; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 13px; height: 13px; }}
QMenu {{
    background: {c["bg"]};
    color: {c["text"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 6px;
    padding: 4px;
}}
QMenu::item {{ padding: 5px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c["selection"]}; color: {c["text"]}; }}
QMenu::separator {{ height: 1px; background: {c["border"]}; margin: 3px 6px; }}
QScrollBar:vertical {{ background: transparent; width: 7px; margin: 2px; }}
QScrollBar::handle:vertical {{
    background: {c["border_strong"]}; border-radius: 3px; min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{ background: {c["text_muted"]}; }}
QScrollBar:horizontal {{ background: transparent; height: 7px; margin: 2px; }}
QScrollBar::handle:horizontal {{
    background: {c["border_strong"]}; border-radius: 3px; min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{ background: {c["text_muted"]}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{
    background: {c["accent"]}; color: {c["text_on_accent"]};
    border: none; border-radius: 4px; padding: 4px 8px;
}}
QSplitter::handle {{ background: {c["border"]}; }}
QSplitter::handle:horizontal {{ width: 2px; }}
QSplitter::handle:vertical {{ height: 2px; }}
"""


STYLE_SHEET = build_style_sheet(theme_colors(THEME_LIGHT))
DARK_STYLE_SHEET = build_style_sheet(theme_colors(THEME_DARK))


def apply_role_fonts(root: QWidget) -> None:
    """Give every widget the shared font stack, and each labelled role its size.

    Two passes, and the order matters. First the widgets that carry a `role` get
    their point size and weight; then every other widget has the family list
    forced onto whatever font it already resolved to, keeping its size.

    The second pass is not redundant. A few widget classes quietly resolve their
    own font from the system UI face instead of inheriting the application font
    (QListWidget does this on a Chinese Windows, landing on Microsoft YaHei UI),
    so list entries and tooltips would be set in a different typeface from the
    editor. Forcing the family list everywhere is what makes the app look like
    one typeface instead of several.

    The two roles the user can change from Settings, "heading" (the entry title)
    and "writing" (the body editor), take their family and size from
    :func:`set_text_styles` when the user has chosen something. Everything else
    keeps the shared stack, so changing the body never restyles the sidebar.
    """
    chosen = {title_style(), body_style()}
    uses_user_style = not all(style.is_default() for style in chosen)

    stack = _resolve_font_stack()
    stack_tuple = tuple(stack)
    for widget in root.findChildren(QWidget):
        role = widget.property("role")
        if role == "writing":
            size, bold = WRITING_FONT_SIZE, False
            if uses_user_style:
                widget.setFont(body_style().font(size, bold))
            else:
                widget.setFont(build_font(size, bold))
        elif role in ROLE_SIZES:
            size, bold = ROLE_SIZES[role], role != "subtitle"
            if uses_user_style and role == "heading":
                widget.setFont(title_style().font(size, bold))
            else:
                widget.setFont(build_font(size, bold))
        else:
            font = widget.font()
            if tuple(font.families()) != stack_tuple:
                font.setFamilies(stack)
                widget.setFont(font)
    font = root.font()
    font.setFamilies(stack)
    root.setFont(font)


def apply_theme(app, theme: str | None = None) -> None:
    apply_locale()
    if theme is not None:
        set_current_theme(theme)
    active = current_theme()
    c = theme_colors(active)

    app.setFont(build_font(BODY_FONT_SIZE))
    app.setStyleSheet(DARK_STYLE_SHEET if active == THEME_DARK else STYLE_SHEET)

    palette = app.palette()
    role = QPalette.ColorRole
    disabled = QPalette.ColorGroup.Disabled
    muted = QColor(c["text_muted"])
    bg = QColor(c["bg"])
    fg = QColor(c["text"])
    soft = QColor(c["selection"])
    accent = QColor(c["accent"])
    on_accent = QColor(c["text_on_accent"])

    palette.setColor(role.Window, QColor(c["surface"]))
    palette.setColor(role.WindowText, fg)
    palette.setColor(role.Base, bg)
    palette.setColor(role.AlternateBase, QColor(c["surface"]))
    palette.setColor(role.Text, fg)
    palette.setColor(role.Button, accent)
    palette.setColor(role.ButtonText, on_accent)
    palette.setColor(role.Highlight, soft)
    palette.setColor(role.HighlightedText, fg)
    palette.setColor(role.ToolTipBase, accent)
    palette.setColor(role.ToolTipText, on_accent)
    palette.setColor(role.PlaceholderText, muted)
    palette.setColor(disabled, role.WindowText, muted)
    palette.setColor(disabled, role.Text, muted)
    palette.setColor(disabled, role.ButtonText, muted)
    palette.setColor(disabled, role.HighlightedText, fg)
    app.setPalette(palette)


def format_number(value: int) -> str:
    return f"{value:,}"


def format_decimal(value: float) -> str:
    return f"{value:,.1f}"


# --------------------------------------------------------------------------
# scroll_dialog.py
# --------------------------------------------------------------------------

"""Dialog base class whose whole body scrolls with the mouse wheel.

Why this exists
---------------
Every dialog in the app used to be a fixed layout sized by whatever the screen
allowed. When the content did not fit, the least flexible widget lost: in the
Statistics window the Breakdown table ended up about 60px tall, so it showed one
or two rows and reading it meant scrolling a table to read a table.

Making the dialog body scrollable fixes two problems at once. The window can be
small and still reach all of its content, and every widget inside it can ask for
the height it actually needs instead of being squeezed to fit.

Wheel handling
--------------
Scrolling still has to feel right when the pointer is over a widget that scrolls
on its own, such as the Breakdown table. The rule is the one file managers use:

* if the widget under the pointer can still scroll in the direction the wheel is
  turning, that widget scrolls;
* once it reaches its end, the event is chained to the dialog's own scroll area,
  which carries on from the top or the bottom.

So a table still behaves like a table, and when it is exhausted the dialog takes
over and reveals the rest of the page.
"""


from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QDialog,
    QFrame,
    QLayout,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

# Three wheel notches per step, which is a comfortable amount of travel.
WHEEL_LINES = 3
# Largest share of the screen a dialog may take when fitting itself to content.
SCREEN_FRACTION = 0.88


class ScrollableDialog(QDialog):
    """A QDialog that scrolls its body, with footers held in place.

    Subclasses build their content into :meth:`body_layout` instead of calling
    ``QVBoxLayout(self)``, then call :meth:`finish_body` once at the end.
    Anything passed to :meth:`pin_footer` sits below the scroll area and stays
    put while the rest of the dialog scrolls, which is where buttons belong.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        # A horizontal scrollbar can only ever produce a squashed, unreadable
        # view, so it is never offered.
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._content = QWidget()
        self._body_layout = QVBoxLayout(self._content)
        self._body_layout.setContentsMargins(16, 16, 16, 16)
        self._body_layout.setSpacing(12)
        self._scroll.setWidget(self._content)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._scroll, 1)

        # A stylesheet makes Qt measure widgets one event loop turn late, so the
        # fit is repeated then. Parented to the dialog, so it dies with it.
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.timeout.connect(self.fit_to_content)

        self._watched = False
        self._fitted_once = False

    # ------------------------------------------------------------------ build

    def body_layout(self) -> QVBoxLayout:
        """The scrollable content's layout; build the dialog's body into this.

        Deliberately not stored under a plain name like ``_body``: subclasses
        have their own body-of-the-dialog concepts, and a private attribute here
        would be a collision waiting to happen.
        """
        return self._body_layout

    def pin_footer(self, footer: QWidget | QLayout) -> None:
        """Hold a widget or layout fixed below the scrolling area."""
        root = self.layout()
        if isinstance(footer, QWidget):
            root.addWidget(footer)
        else:
            root.addLayout(footer)

    def finish_body(self) -> None:
        """Single-pass watch + relax stretching, then size to content."""
        watch = not self._watched
        if watch:
            self._watched = True
            self.installEventFilter(self)
            self._scroll.viewport().installEventFilter(self)
            self._content.installEventFilter(self)
        for widget in self._content.findChildren(QWidget):
            if watch:
                widget.installEventFilter(self)
                viewport = getattr(widget, "viewport", None)
                if callable(viewport):
                    viewport().installEventFilter(self)
            policy = widget.sizePolicy()
            vertical = policy.verticalPolicy()
            if vertical in (QSizePolicy.Expanding, QSizePolicy.MinimumExpanding):
                policy.setVerticalPolicy(QSizePolicy.Preferred)
                widget.setSizePolicy(policy)
            widget.updateGeometry()
        self.fit_to_content()
        self._fitted_once = True

    # ------------------------------------------------------------------ sizing

    @staticmethod
    def _available() -> tuple[int, int]:
        screen = QApplication.primaryScreen()
        if screen is None:  # headless Qt reports no screen at all
            return (1600, 1200)
        area = screen.availableGeometry()
        return (
            int(area.width() * SCREEN_FRACTION),
            int(area.height() * SCREEN_FRACTION),
        )

    def fit_to_content(self) -> None:
        """Grow the dialog to show its content, never past the screen.

        The layouts are activated first on purpose. A dialog builds its body in
        __init__, long before Qt has resolved fonts and metrics, so the content
        measures as empty and the dialog would open far too small -- which is
        what made the Breakdown table a couple of rows tall. Measuring after
        activation, and again once the dialog is shown, gives the real size.
        """
        for layout in (self.layout(), self._content.layout()):
            if layout is not None:
                layout.invalidate()
                layout.activate()
        self._content.adjustSize()
        hint = self._content.sizeHint()
        available_w, available_h = self._available()
        self.resize(
            max(self.minimumWidth(), min(hint.width(), available_w)),
            max(self.minimumHeight(), min(hint.height(), available_h)),
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._fitted_once:
            self.fit_to_content()
            self._fitted_once = True
        else:
            self._fit_timer.start(0)

    # ------------------------------------------------------------------- wheel

    def _inner_scroller(
        self, obj: QWidget | None
    ) -> tuple[QWidget | None, int, int]:
        """Nearest scrollable ancestor of ``obj`` that is not our own area.

        Returns the scrollbar and its limits, so the caller can tell whether it
        has any room left to move in either direction.
        """
        node = obj
        while node is not None and node is not self and node is not self._scroll:
            if isinstance(node, QAbstractScrollArea):
                bar = node.verticalScrollBar()
                if bar.maximum() > bar.minimum():
                    return bar, bar.minimum(), bar.maximum()
            node = node.parentWidget()
        return None, 0, 0

    def _scroll_body(self, delta: int) -> bool:
        """Move the dialog's own scroll area. Positive delta scrolls down."""
        bar = self._scroll.verticalScrollBar()
        step = bar.singleStep() or 20
        before = bar.value()
        bar.setValue(before + delta * step * WHEEL_LINES)
        return bar.value() != before

    def eventFilter(self, obj, event) -> bool:
        if event is not None and event.type() == QEvent.Type.Wheel:
            wheel = event
            delta = wheel.angleDelta().y()
            if not delta:  # a trackpad reports pixels instead of notches
                delta = wheel.pixelDelta().y()
            if delta:
                bar, low, high = self._inner_scroller(obj)
                if bar is not None:
                    at_top = bar.value() <= low
                    at_bottom = bar.value() >= high
                    if (delta < 0 and not at_top) or (delta > 0 and not at_bottom):
                        return False  # the child still has somewhere to go
                if self._scroll_body(delta):
                    wheel.accept()
                    return True
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------ helpers

    @property
    def scroll_area(self) -> QScrollArea:
        return self._scroll

    @property
    def content(self) -> QWidget:
        return self._content


__all__ = ["ScrollableDialog", "SCREEN_FRACTION", "WHEEL_LINES"]


# --------------------------------------------------------------------------
# password_dialog.py
# --------------------------------------------------------------------------

"""Dialogs for setting, changing and removing the encryption password."""


from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QWidget,
)


MODE_SET = "set"
MODE_CHANGE = "change"
MODE_REMOVE = "remove"
# Asking for the password to *open* the diary. The stored key format is
# identical to MODE_REMOVE, so the two share a code path, but the wording and
# the follow-up action differ and must not be conflated.
MODE_UNLOCK = "unlock"

_TITLES = {
    MODE_SET: "Set Password",
    MODE_CHANGE: "Change Password",
    MODE_REMOVE: "Remove Password",
    MODE_UNLOCK: "Unlock Diary",
}

# Modes that only need the existing password typed once.
_UNLOCK_ONLY = (MODE_UNLOCK, MODE_REMOVE)

_CONFIRM_SOURCE = "The password is the only way to decrypt your diary. " \
    "If you forget it, the entries cannot be recovered."

# One line of context per mode. Unlock gets neither the "this is the only copy"
# warning nor the "your diary will be unprotected" warning: it is neither
# setting nor removing anything, it is just a login.
_INTROS = {
    MODE_UNLOCK: "Enter your password to open the diary.",
    MODE_REMOVE: "The diary will be stored without encryption. "
                 "Anyone with access to the database file can read it.",
}


class PasswordDialog(ScrollableDialog):
    """Collects the current and new password for a password operation.

    Returns the password to use, or ``None`` when the user cancels.
    """

    def __init__(self, parent: QWidget | None, mode: str = MODE_SET) -> None:
        # ``parent`` must be a QWidget or None. A QApplication is a QObject and
        # is not accepted by QDialog, so callers with no window yet must pass
        # None rather than the application object.
        super().__init__(parent)
        self.mode = mode
        self.result_password: str | None = None
        self.current_password: str | None = None

        self.setWindowTitle(_TITLES.get(mode, "Password"))
        self.setModal(True)
        self.setMinimumWidth(400)

        layout = self.body_layout()
        layout.setSpacing(10)

        intro = QLabel(_INTROS.get(mode, _CONFIRM_SOURCE))
        intro.setWordWrap(True)
        intro.setProperty("role", "hint")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(8)

        if mode == MODE_CHANGE:
            self.current_edit = self._add_password_row(
                form, "Current password"
            )
        elif mode in _UNLOCK_ONLY:
            self.current_edit = self._add_password_row(
                form, "Password"
            )

        if mode in (MODE_SET, MODE_CHANGE):
            self.password_edit = self._add_password_row(
                form, "New password"
            )
            self.confirm_edit = self._add_password_row(form, "Confirm password")
            self.show_box = QCheckBox("Show password")
            self.show_box.toggled.connect(self._toggle_visibility)
            form.addRow("", self.show_box)

        layout.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setProperty("role", "error")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        # Ok and Cancel stay put while the rest of the dialog scrolls, which
        # matters on a small screen or at a large text size.
        self.pin_footer(buttons)

        self.finish_body()

        first = self._first_edit()
        if first is not None:
            first.setFocus()

    def _first_edit(self) -> QLineEdit | None:
        """The field the caret should start in, for whichever mode this is."""
        for edit in (getattr(self, "current_edit", None),
                     getattr(self, "password_edit", None)):
            if edit is not None:
                return edit
        return None

    def _add_password_row(self, form: QFormLayout, label: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setEchoMode(QLineEdit.Password)
        edit.setPlaceholderText(
            f"At least {MIN_PASSWORD_LENGTH} characters"
        )
        form.addRow(label, edit)
        return edit

    def _toggle_visibility(self, visible: bool) -> None:
        mode = QLineEdit.Normal if visible else QLineEdit.Password
        for edit in self._password_edits():
            edit.setEchoMode(mode)

    def _password_edits(self) -> list[QLineEdit]:
        return [
            edit
            for edit in (
                getattr(self, "current_edit", None),
                getattr(self, "password_edit", None),
                getattr(self, "confirm_edit", None),
            )
            if edit is not None
        ]

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(True)

    def _on_accept(self) -> None:
        if self.mode in _UNLOCK_ONLY:
            current = self.current_edit.text() if hasattr(self, "current_edit") else ""
            self.current_password = current
            if not current:
                self._show_error("Please enter your password.")
                return
            self.result_password = current
            self.accept()
            return

        current = self.current_edit.text() if hasattr(self, "current_edit") else ""
        self.current_password = current
        password = self.password_edit.text()
        if self.mode == MODE_CHANGE and not current:
            self._show_error("Please enter your current password.")
            return
        if not password:
            self._show_error("Please enter a new password.")
            return
        if password != self.confirm_edit.text():
            self._show_error("The two passwords do not match.")
            return
        try:
            validate_password(password)
        except PasswordTooShortError as exc:
            self._show_error(str(exc))
            return
        self.result_password = password
        self.accept()


def ask_old_password(
    parent: QWidget | None, title: str = "Password Required"
) -> str | None:
    """Prompt for the existing password. Returns ``None`` if cancelled."""
    dialog = PasswordDialog(parent, MODE_UNLOCK)
    dialog.setWindowTitle(title)
    if dialog.exec() != QDialog.Accepted:
        return None
    return dialog.result_password


def run_password_dialog(parent: QWidget | None, mode: str) -> tuple[str | None, str | None]:
    """Run the dialog, returning ``(current_password, new_password)``.

    ``parent`` is a QWidget to centre on, or ``None`` when no window exists yet.
    ``current_password`` is ``None`` unless the mode asked for it, and
    ``new_password`` is ``None`` for :data:`MODE_REMOVE` and :data:`MODE_UNLOCK`.
    The whole tuple is ``(None, None)`` when the user cancels.
    """
    dialog = PasswordDialog(parent, mode)
    if dialog.exec() != QDialog.Accepted:
        return None, None
    if mode in _UNLOCK_ONLY:
        return dialog.result_password, None
    return dialog.current_password, dialog.result_password


__all__ = [
    "PasswordDialog",
    "ask_old_password",
    "run_password_dialog",
    "MODE_SET",
    "MODE_CHANGE",
    "MODE_REMOVE",
    "WrongPasswordError",
]


# --------------------------------------------------------------------------
# settings_dialog.py
# --------------------------------------------------------------------------

"""Settings for the entry title and the body editor, with a live preview.

The dialog edits two independent styles, title and body. Each has a family, a
point size and a line spacing, and the preview underneath shows exactly what
the main window will look like, updating as the controls are touched rather
than on OK. Nothing is written to QSettings until the user accepts, so
Cancel really does cancel.
"""


from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


SETTINGS_WINDOW_TITLE = "Settings"
# The entry title is the "heading" role, so that is the size it falls back to.
TITLE_DEFAULT_SIZE = ROLE_SIZES["heading"]
BODY_DEFAULT_SIZE = WRITING_FONT_SIZE

PREVIEW_TITLE = "A quiet afternoon"
PREVIEW_BODY = (
    "The rain kept up all morning, so I stayed in and finally finished the "
    "book I started in spring. It is not a book I would recommend, but it was "
    "good company, and that has turned out to matter more than I expected."
)
# Enough of the sample to show the spacing, not so much that the preview needs
# its own scrollbar.
PREVIEW_LINES = 5
PREVIEW_FAMILIES = 40


class _StyleControls:
    """The three widgets for one style, wired to a change callback."""

    def __init__(self, default_size: int) -> None:
        self.family = QComboBox()
        self.family.setEditable(False)
        self.family.setMaxVisibleItems(PREVIEW_FAMILIES)
        self.size = QSpinBox()
        self.size.setRange(MIN_STYLE_SIZE, MAX_STYLE_SIZE)
        self.size.setSuffix(" pt")
        self.line_spacing = QDoubleSpinBox()
        self.line_spacing.setRange(MIN_LINE_SPACING, MAX_LINE_SPACING)
        self.line_spacing.setDecimals(1)
        self.line_spacing.setSingleStep(LINE_SPACING_STEP)
        self.line_spacing.setSuffix(" x")
        self.default_size = default_size

    def populate_families(self) -> None:
        """Offer the app's own stack first, then everything installed."""
        self.family.clear()
        self.family.addItem("(app default)", "")
        for name in resolve_font_stack():
            self.family.addItem(name, name)
        seen = {self.family.itemData(i) for i in range(self.family.count())}
        # A stable order matters: Qt reports families in whatever order the
        # platform has them, and a list that reshuffles between machines is
        # impossible to use.
        for name in cached_font_families():
            if name and name not in seen:
                self.family.addItem(name, name)
                seen.add(name)

    def current(self) -> TextStyle:
        return TextStyle(
            family=self.family.currentData() or "",
            size=int(self.size.value()),
            line_spacing=round(float(self.line_spacing.value()), 1),
        )

    def load(self, style: TextStyle) -> None:
        """Show a stored style. A zero means the role's normal size."""
        index = self.family.findData(style.family or "")
        self.family.setCurrentIndex(index if index >= 0 else 0)
        self.size.setValue(style.size or self.default_size)
        self.line_spacing.setValue(
            style.line_spacing or DEFAULT_LINE_SPACING
        )

    def connect(self, slot) -> None:
        self.family.currentIndexChanged.connect(slot)
        self.size.valueChanged.connect(slot)
        self.line_spacing.valueChanged.connect(slot)


class SettingsDialog(ScrollableDialog):
    """Appearance, text styles, auto-lock timeout, Drive settings, and Export."""

    def __init__(
        self,
        parent: QWidget | None,
        settings,
        on_drive_settings=None,
        on_export=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self._on_drive_settings = on_drive_settings
        self._on_export = on_export
        self.setWindowTitle(SETTINGS_WINDOW_TITLE)
        self.setModal(True)
        self.setMinimumWidth(560)

        self._title = _StyleControls(TITLE_DEFAULT_SIZE)
        self._body = _StyleControls(BODY_DEFAULT_SIZE)
        self._title.populate_families()
        self._body.populate_families()

        self._build_ui()
        stored_title, stored_body = load_text_styles(settings)
        self._title.load(stored_title)
        self._body.load(stored_body)
        self._update_preview()
        self.finish_body()

    # ------------------------------------------------------------------ ui

    def _build_ui(self) -> None:
        root = self.body_layout()

        title = QLabel(SETTINGS_WINDOW_TITLE)
        title.setProperty("role", "title")
        root.addWidget(title)

        intro = QLabel(
            "These settings affect the entry title and the diary text. "
            "Everything else in the app keeps its own typeface."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "hint")
        root.addWidget(intro)

        root.addWidget(self._build_theme_group())
        root.addWidget(self._build_security_group())
        if self._on_drive_settings is not None or self._on_export is not None:
            root.addWidget(self._build_data_group())
        root.addWidget(self._build_group("Entry title", self._title))
        root.addWidget(self._build_group("Diary text", self._body))

        note = QLabel(
            "Line spacing applies to the diary text. The title is a single "
            "line, so its spacing only shows if the text is ever long enough "
            "to be clipped."
        )
        note.setWordWrap(True)
        note.setProperty("role", "hint")
        root.addWidget(note)

        root.addWidget(self._build_preview())
        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(16, 0, 16, 12)
        self.reset_btn = QPushButton("Reset")
        self.reset_btn.setProperty("flat", "true")
        self.reset_btn.clicked.connect(self.reset)
        buttons.addWidget(self.reset_btn)
        buttons.addStretch(1)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        buttons.addWidget(box)
        self.pin_footer(buttons)

        self._title.connect(self._update_preview)
        self._body.connect(self._update_preview)

    def _build_theme_group(self) -> QWidget:
        box = QGroupBox("Appearance")
        form = QFormLayout(box)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.theme_combo = QComboBox()
        for key in (THEME_LIGHT, THEME_DARK):
            self.theme_combo.addItem(THEME_LABELS[key], key)
        stored_theme = load_theme(self.settings)
        idx = self.theme_combo.findData(stored_theme)
        self.theme_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.theme_combo.currentIndexChanged.connect(self._update_preview)
        form.addRow("Theme", self.theme_combo)
        return box

    def _build_security_group(self) -> QWidget:
        box = QGroupBox("Security")
        form = QFormLayout(box)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.auto_lock_spin = QSpinBox()
        self.auto_lock_spin.setRange(MIN_AUTO_LOCK_MINUTES, MAX_AUTO_LOCK_MINUTES)
        self.auto_lock_spin.setSuffix(" min")
        self.auto_lock_spin.setSpecialValueText("Off (never)")
        self.auto_lock_spin.setValue(load_auto_lock_minutes(self.settings))
        self.auto_lock_spin.setToolTip(
            "Automatically lock an encrypted diary after this many idle minutes (0 to disable)."
        )
        form.addRow("Auto-lock after", self.auto_lock_spin)
        return box

    def _build_data_group(self) -> QWidget:
        box = QGroupBox("Data & Sync")
        row = QHBoxLayout(box)
        row.setSpacing(8)
        if self._on_drive_settings is not None:
            self.drive_settings_btn = QPushButton("Drive Settings...")
            self.drive_settings_btn.setProperty("flat", "true")
            self.drive_settings_btn.clicked.connect(self._on_drive_settings)
            row.addWidget(self.drive_settings_btn)
        if self._on_export is not None:
            self.export_data_btn = QPushButton("Export...")
            self.export_data_btn.setProperty("flat", "true")
            self.export_data_btn.clicked.connect(self._on_export)
            row.addWidget(self.export_data_btn)
        row.addStretch(1)
        return box

    def _build_group(self, caption: str, controls: _StyleControls) -> QWidget:
        box = QGroupBox(caption)
        form = QFormLayout(box)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.addRow("Font", controls.family)
        form.addRow("Size", controls.size)
        form.addRow("Line spacing", controls.line_spacing)
        return box

    def _build_preview(self) -> QWidget:
        box = QGroupBox("Preview")
        layout = QVBoxLayout(box)
        layout.setSpacing(7)

        self.preview_title = QLabel(PREVIEW_TITLE)
        self.preview_title.setProperty("role", "heading")
        self.preview_title.setWordWrap(True)
        layout.addWidget(self.preview_title)

        self.preview_body = QTextEdit()
        self.preview_body.setReadOnly(True)
        self.preview_body.setProperty("role", "writing")
        self.preview_body.setPlainText(PREVIEW_BODY)
        layout.addWidget(self.preview_body)

        return box

    # -------------------------------------------------------------- preview

    def _update_preview(self) -> None:
        """Re-render the sample with whatever is currently selected.

        The preview goes through the same TextStyle code path as the main
        window, so what is shown here is what will be applied.
        """
        title, body = self._title.current(), self._body.current()
        self.preview_title.setFont(
            title.font(TITLE_DEFAULT_SIZE, bold=True)
        )
        self.preview_body.setFont(body.font(BODY_DEFAULT_SIZE))
        line_height = body.line_height_px(BODY_DEFAULT_SIZE)
        apply_line_height(self.preview_body, line_height)
        # Show a fixed number of lines, so widening the spacing grows the
        # sample rather than just showing fewer words in the same box.
        rendered = line_height or self.preview_body.fontMetrics().lineSpacing()
        self.preview_body.setFixedHeight(int(rendered * PREVIEW_LINES) + 16)
        self.preview_body.viewport().update()

    def reset(self) -> None:
        idx = self.theme_combo.findData(THEME_LIGHT)
        self.theme_combo.setCurrentIndex(idx if idx >= 0 else 0)
        if hasattr(self, "auto_lock_spin"):
            self.auto_lock_spin.setValue(DEFAULT_AUTO_LOCK_MINUTES)
        self._title.load(TextStyle())
        self._body.load(TextStyle())
        self._update_preview()

    # ---------------------------------------------------------------- accept

    def styles(self) -> tuple[TextStyle, TextStyle]:
        return self._title.current(), self._body.current()

    def accept(self) -> None:
        title, body = self.styles()
        # Keep the defaults as defaults, so a reset really is a reset and a
        # future change to the app's own sizes is picked up.
        title = TextStyle(
            title.family,
            0 if title.size == TITLE_DEFAULT_SIZE else title.size,
            0.0 if title.line_spacing == DEFAULT_LINE_SPACING
            else title.line_spacing,
        )
        body = TextStyle(
            body.family,
            0 if body.size == BODY_DEFAULT_SIZE else body.size,
            0.0 if body.line_spacing == DEFAULT_LINE_SPACING
            else body.line_spacing,
        )
        save_text_styles(self.settings, title, body)
        set_text_styles(title, body)
        if hasattr(self, "auto_lock_spin"):
            save_auto_lock_minutes(self.settings, int(self.auto_lock_spin.value()))
        chosen_theme = self.theme_combo.currentData() or THEME_LIGHT
        save_theme(self.settings, chosen_theme)
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, chosen_theme)
        super().accept()


def run_settings_dialog(
    parent: QWidget | None,
    settings,
    on_drive_settings=None,
    on_export=None,
) -> bool:
    """Show the dialog; True when the user accepted it."""
    dialog = SettingsDialog(
        parent,
        settings,
        on_drive_settings=on_drive_settings,
        on_export=on_export,
    )
    return dialog.exec() == QDialog.Accepted


__all__ = [
    "SettingsDialog",
    "run_settings_dialog",
    "SETTINGS_WINDOW_TITLE",
    "TITLE_DEFAULT_SIZE",
    "BODY_DEFAULT_SIZE",
]


# --------------------------------------------------------------------------
# sync_dialog.py
# --------------------------------------------------------------------------

"""Google Drive connection settings + background sync worker."""


import os

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)



class SyncThread(QThread):
    progress = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        storage: LocalStorage,
        direction: str = "upload",
        parent=None,
        auto_connect: bool = True,
    ) -> None:
        super().__init__(parent)
        self.storage = storage
        # "upload" or "download": which way the user asked for. There is no
        # automatic two-way sync, so this is never a guess.
        self.direction = direction
        self.auto_connect = auto_connect
        self.report: SyncReport | None = None

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            sync = DriveSync(self.storage)
            if not sync.connect_from_saved():
                if not self.auto_connect:
                    self.failed.emit("Not connected to Google Drive yet")
                    return
                self.progress.emit("Waiting for browser authorisation...")
                sync.connect()
            action = sync.upload if self.direction == "upload" else sync.download
            self.report = action(progress=self.progress.emit)
            self.finished_ok.emit(self.report)
        except (DriveAuthError, DriveSyncError) as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - always report to the UI
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class SyncDialog(ScrollableDialog):
    def __init__(self, parent, storage: LocalStorage) -> None:
        super().__init__(parent)
        self.storage = storage
        self.status_message = ""
        self.setWindowTitle("Google Drive Sync")
        self.setMinimumWidth(520)

        self._build_ui()
        self.refresh_status()
        self.finish_body()

    def _build_ui(self) -> None:
        root = self.body_layout()
        root.setSpacing(12)

        title = QLabel("Google Drive Sync")
        title.setProperty("role", "title")
        root.addWidget(title)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        root.addWidget(self._build_local_group())
        root.addWidget(self._build_remote_group())

        self.hint_label = QLabel("")
        self.hint_label.setWordWrap(True)
        self.hint_label.setProperty("role", "hint")
        root.addWidget(self.hint_label)
        root.addStretch(1)

        # The buttons stay put while the rest of the window scrolls.
        buttons = QHBoxLayout()
        buttons.setContentsMargins(16, 0, 16, 12)
        self.connect_btn = QPushButton("Connect Google Drive")
        self.connect_btn.clicked.connect(self._connect)
        buttons.addWidget(self.connect_btn)

        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.setProperty("flat", "true")
        self.disconnect_btn.clicked.connect(self._disconnect)
        buttons.addWidget(self.disconnect_btn)

        self.open_btn = QPushButton("Open cloud folder")
        self.open_btn.setProperty("flat", "true")
        self.open_btn.clicked.connect(self._open_folder)
        buttons.addWidget(self.open_btn)

        buttons.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        self.pin_footer(buttons)

    def _build_local_group(self) -> QGroupBox:
        box = QGroupBox("This device")
        layout = QVBoxLayout(box)
        self.local_path_label = QLabel("")
        self.local_path_label.setWordWrap(True)
        self.local_path_label.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.local_path_label)
        self.local_count_label = QLabel("")
        layout.addWidget(self.local_count_label)
        return box

    def _build_remote_group(self) -> QGroupBox:
        box = QGroupBox("Cloud")
        layout = QVBoxLayout(box)
        self.remote_label = QLabel("")
        self.remote_label.setWordWrap(True)
        layout.addWidget(self.remote_label)
        self.last_transfer_label = QLabel("")
        self.last_transfer_label.setWordWrap(True)
        layout.addWidget(self.last_transfer_label)
        return box

    def _last_transfer_text(self) -> str:
        """When the cloud copy was last written or read from this device."""
        state = DriveSync(self.storage).last_transfer()
        bits = []
        for key, label in (("last_upload", "Uploaded"), ("last_download", "Downloaded")):
            stamp = state.get(key)
            if stamp:
                bits.append(f"{label}: {stamp}")
        if not bits:
            return "Nothing has been uploaded or downloaded from this device yet."
        return "This device - " + ", ".join(bits)

    # -------------------------------------------------------------- actions

    def refresh_status(self) -> None:
        entry_count = self.storage.count()
        words = self.storage.total_words()
        self.local_path_label.setText(f"Location: {self.storage.db_path}")
        self.local_count_label.setText(
            f"{entry_count:,} entries, {words:,} words"
        )

        secrets = main.find_client_secrets()
        env_ready = bool(
            os.environ.get("GOOGLE_CLIENT_ID")
            and os.environ.get("GOOGLE_CLIENT_SECRET")
        )
        connected = DriveSync(self.storage).is_authenticated()

        if connected:
            self.status_label.setText(
                "Status: connected. Use Sync in the toolbar to upload or "
                "download."
            )
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            self.open_btn.setEnabled(True)
            self.hint_label.setText(
                f"Cloud folder: \"{main.DRIVE_FOLDER_NAME}\" at the root of "
                "your Google Drive"
            )
        else:
            self.status_label.setText("Status: not connected to Google Drive.")
            self.connect_btn.setEnabled(True)
            self.disconnect_btn.setEnabled(False)
            self.open_btn.setEnabled(False)
            if secrets or env_ready:
                self.hint_label.setText(
                    "Click \"Connect Google Drive\" and a browser window will open "
                    "for authorisation. The token is then stored locally, so you "
                    "only sign in once."
                )
            else:
                self.hint_label.setText(
                    "OAuth credentials are not set up yet.\n"
                    "1. Create a project in Google Cloud Console and enable the "
                    "Google Drive API\n"
                    "2. Create an OAuth 2.0 client ID (Desktop app) and download "
                    "the JSON\n"
                    "3. Save it as client_secrets.json in the python folder, or set "
                    "the GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET environment "
                    f"variables\n\nCredentials page: {CREDENTIALS_URL}"
                )
        self.remote_label.setText(
            f"The cloud folder holds one file, {main.DB_FILENAME}. "
            "Use Upload in the toolbar to put this device's copy there, and "
            "Download to replace this device's copy with the cloud one."
        )
        self.last_transfer_label.setText(self._last_transfer_text())

    def _connect(self) -> None:
        self.connect_btn.setEnabled(False)
        self.setCursor(Qt.BlankCursor)
        try:
            sync = DriveSync(self.storage)
            sync.connect()
        except (DriveAuthError, DriveSyncError) as exc:
            QMessageBox.warning(self, "Connection Failed", str(exc))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Connection Failed", f"{type(exc).__name__}: {exc}")
        finally:
            self.unsetCursor()
            self.refresh_status()

    def _disconnect(self) -> None:
        confirm = QMessageBox.question(
            self,
            "Disconnect",
            "Remove the Google credentials stored on this device?\n"
            "(No diary entries are deleted, on this device or in the cloud)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        DriveSync(self.storage).disconnect()
        self.refresh_status()
        self.status_message = "Disconnected from Google Drive"

    def _open_folder(self) -> None:
        sync = DriveSync(self.storage)
        try:
            if not sync.connect_from_saved():
                QMessageBox.information(
                    self, "Not Connected", "Connect to Google Drive first."
                )
                return
            sync.open_folder_in_browser()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Cannot Open", f"{type(exc).__name__}: {exc}")


__all__ = ["SyncDialog", "SyncThread"]


# --------------------------------------------------------------------------
# analysis_window.py
# --------------------------------------------------------------------------

"""Word-count analysis: by year / month / day with totals and averages."""


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


CHART_HEIGHT = 300
MAX_TICKS = 24
# A row is 26px (see _build_table) and the header a little over that. Showing a
# handful of rows without scrolling is the whole point of the window, so the
# table asks for a sensible height and lets the dialog scroll if it cannot have
# it. It used to be left to absorb whatever was left over, which could be a few
# pixels, and that is what made the window unreadable.
TABLE_VISIBLE_ROWS = 6
ROW_HEIGHT = 26
HEADER_HEIGHT = 30
TABLE_MIN_HEIGHT = HEADER_HEIGHT + TABLE_VISIBLE_ROWS * ROW_HEIGHT

# Sorting must compare the numbers, not the text. A cell shows "1,000,000", and
# comparing those strings puts "9" above "12,000", which is what made the
# Breakdown columns look unsortable. Each cell therefore also carries the real
# value to order by, and compares on that.
SORT_ROLE = Qt.ItemDataRole.UserRole + 1


class _SortableItem(QTableWidgetItem):
    """A cell that orders on a hidden key rather than on its own text."""

    def __init__(self, text: str, sort_key=None) -> None:
        super().__init__(text)
        self.sort_key = sort_key if sort_key is not None else text
        # Stored as well as kept on the instance, so a key survives anything
        # that rebuilds the item's data.
        self.setData(SORT_ROLE, self.sort_key)

    def __lt__(self, other) -> bool:
        if isinstance(other, _SortableItem):
            mine, theirs = self.sort_key, other.sort_key
            if isinstance(mine, str) != isinstance(theirs, str):
                # Never let a text key and a number key be compared directly.
                return isinstance(mine, str)
            if isinstance(mine, (int, float)) and isinstance(
                theirs, (int, float)
            ):
                return mine < theirs
            return (str(mine), self.text()) < (str(theirs), other.text())
        return super().__lt__(other)


class AnalysisWindow(ScrollableDialog):
    def __init__(self, parent, entries_provider) -> None:
        super().__init__(parent)
        self.entries_provider = entries_provider
        self.setWindowTitle("Statistics")
        self.setMinimumWidth(760)

        self._build_ui()
        apply_role_fonts(self)
        self.refresh()
        self.finish_body()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Now that the table has been laid out its real chrome is known, so the
        # row request can be made exact and the window re-fitted around it.
        self._restore_table_height()
        self.fit_to_content()

    # ------------------------------------------------------------------ ui

    def _build_ui(self) -> None:
        root = self.body_layout()

        controls = QHBoxLayout()
        controls.setSpacing(8)

        controls.addWidget(self._hint("Period"))
        self.period_combo = QComboBox()
        self.period_combo.setMinimumWidth(120)
        self.period_combo.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.period_combo)

        controls.addSpacing(10)
        controls.addWidget(self._hint("Group by"))
        self.granularity_combo = QComboBox()
        for key in (YEAR, MONTH, DAY):
            self.granularity_combo.addItem(GRANULARITY_LABELS[key], key)
        self.granularity_combo.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.granularity_combo)

        controls.addStretch(1)
        reload_button = QPushButton("Refresh")
        reload_button.clicked.connect(self.refresh)
        controls.addWidget(reload_button)
        root.addLayout(controls)

        self.span_label = QLabel("")
        self.span_label.setProperty("role", "hint")
        root.addWidget(self.span_label)

        root.addWidget(self._build_stat_cards())
        root.addWidget(self._build_chart())
        root.addWidget(self._build_table())
        root.addStretch(1)

    def _hint(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("role", "hint")
        return label

    def _build_stat_cards(self) -> QWidget:
        box = QGroupBox("Overview")
        grid = QGridLayout(box)
        grid.setContentsMargins(14, 10, 14, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        self.stat_labels: dict[str, QLabel] = {}
        cards = [
            ("total", "Total words"),
            ("entries", "Total entries"),
            ("avg_entry", "Average per entry"),
            ("avg_active", "Average per writing day"),
            ("avg_calendar", "Average per calendar day"),
            ("active_days", "Days with entries"),
            ("best", "Busiest period"),
        ]
        for index, (key, caption) in enumerate(cards):
            value = QLabel("-")
            value.setProperty("role", "statValue")
            label = QLabel(caption)
            label.setProperty("role", "statLabel")
            cell = QVBoxLayout()
            cell.setSpacing(0)
            cell.addWidget(value)
            cell.addWidget(label)
            holder = QWidget()
            holder.setLayout(cell)
            grid.addWidget(holder, 0, index)
            self.stat_labels[key] = value
        return box

    def _build_chart(self) -> QWidget:
        box = QGroupBox("Word count distribution")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 10, 8, 8)

        import pyqtgraph as pg

        self.plot = pg.PlotWidget(background="w")
        self.plot.setMinimumHeight(CHART_HEIGHT)
        self.plot.showGrid(x=False, y=True, alpha=0.25)
        self.plot.getPlotItem().setLabel("left", "Words")
        self.plot.getAxis("left").setPen(pg.mkPen(AXIS_COLOR))
        self.plot.getAxis("bottom").setPen(pg.mkPen(AXIS_COLOR))
        self.plot.getAxis("left").setTextPen(pg.mkPen(TEXT_MUTED_COLOR))
        self.plot.getAxis("bottom").setTextPen(pg.mkPen(TEXT_MUTED_COLOR))
        self.bars = pg.BarGraphItem(
            x=[], height=[], width=0.7, brush=TEXT_COLOR, pen=TEXT_COLOR
        )
        self.plot.addItem(self.bars)
        self.value_text = pg.TextItem("", anchor=(0, 1), color=TEXT_COLOR)
        self.plot.addItem(self.value_text)
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        layout.addWidget(self.plot)
        self._bar_series: list[tuple[int, int, str]] = []
        return box

    def _build_table(self) -> QWidget:
        box = QGroupBox("Breakdown")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 10, 8, 8)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Period", "Entries", "Words", "Avg per entry", "Share"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in (1, 2, 3, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.table.setSortingEnabled(True)
        # The busiest period first, until the reader picks a column.
        self._sort_section = 2
        self._sort_order = Qt.DescendingOrder
        self.table.horizontalHeader().sortIndicatorChanged.connect(
            self._remember_sort
        )
        # Ask for room rather than take what is left over. The dialog scrolls,
        # so a short window costs a scrollbar instead of an unusable table.
        self.table.setMinimumHeight(TABLE_MIN_HEIGHT)
        self.table.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Preferred
        )
        layout.addWidget(self.table)
        return box

    # -------------------------------------------------------------- refresh

    def refresh(self) -> None:
        entries: list[DiaryEntry] = self.entries_provider()
        self._sync_period_combo(entries)

        period = self.period_combo.currentData() or ALL_PERIODS
        granularity = self.granularity_combo.currentData() or YEAR
        mapping = {e.id: e for e in entries}
        stats = analyse(mapping, granularity, period)

        self.span_label.setText(
            f"Range: {stats.span_label}  -  "
            f"{format_number(stats.calendar_days)} calendar days, "
            f"{format_number(stats.active_days)} with entries "
            f"({GRANULARITY_LABELS[granularity].lower()})"
        )

        self.stat_labels["total"].setText(format_number(stats.total_words))
        self.stat_labels["entries"].setText(format_number(stats.total_entries))
        self.stat_labels["avg_entry"].setText(
            format_decimal(stats.average_per_entry)
        )
        self.stat_labels["avg_active"].setText(
            format_decimal(stats.average_per_active_day)
        )
        self.stat_labels["avg_calendar"].setText(
            format_decimal(stats.average_per_calendar_day)
        )
        self.stat_labels["active_days"].setText(
            format_number(stats.active_days)
        )
        best = stats.best_bucket
        self.stat_labels["best"].setText(
            f"{best.label}  {format_number(best.words)}" if best else "-"
        )

        self._update_chart(stats)
        self._update_table(stats)

    def _sync_period_combo(self, entries: list[DiaryEntry]) -> None:
        current = self.period_combo.currentData()
        years = sorted(
            {e.date[:4] for e in entries if len(e.date) >= 4}, reverse=True
        )
        wanted = [ALL_PERIODS] + [y for y in years if y.isdigit()]
        existing = [
            self.period_combo.itemData(i)
            for i in range(self.period_combo.count())
        ]
        if existing == wanted:
            return
        self.period_combo.blockSignals(True)
        self.period_combo.clear()
        for value in wanted:
            self.period_combo.addItem(
                "All years" if value == ALL_PERIODS else value, value
            )
        index = self.period_combo.findData(
            current if current in wanted else ALL_PERIODS
        )
        self.period_combo.setCurrentIndex(max(index, 0))
        self.period_combo.blockSignals(False)

    def _update_chart(self, stats) -> None:
        buckets = stats.buckets
        if not buckets:
            self.bars.setOpts(x=[], height=[])
            self._bar_series = []
            self.value_text.setText("")
            self.plot.getPlotItem().setLabel("bottom", "No data")
            return

        ordered = list(reversed(buckets))  # oldest on the left
        xs = list(range(len(ordered)))
        heights = [b.words for b in ordered]
        self.bars.setOpts(x=xs, height=heights)
        self._bar_series = [
            (index, bucket.words, bucket.label)
            for index, bucket in enumerate(ordered)
        ]

        step = max(1, len(ordered) // MAX_TICKS)
        ticks = [
            (index, bucket.label)
            for index, bucket in enumerate(ordered)
            if index % step == 0 or index == len(ordered) - 1
        ]
        bottom = self.plot.getAxis("bottom")
        bottom.setTicks([ticks])
        bottom.setLabel("")
        self.plot.setXRange(-0.8, len(ordered) - 0.2, padding=0.02)
        self.plot.enableAutoRange(axis="y")

    def _on_mouse_moved(self, scene_pos) -> None:
        if not self._bar_series:
            self.value_text.setText("")
            return
        point = self.plot.getViewBox().mapSceneToView(scene_pos)
        best = None
        for index, words, label in self._bar_series:
            if abs(point.x() - index) <= 0.5:
                best = (index, words, label)
                break
        if best is None:
            self.value_text.setText("")
            return
        index, words, label = best
        self.value_text.setText(f"{label}\n{format_number(words)} words")
        self.value_text.setPos(index, words)
        self.value_text.setTextWidth(160)

    def _update_table(self, stats) -> None:
        self.table.setRowCount(0)
        if not stats.buckets:
            self.table.setRowCount(1)
            item = QTableWidgetItem("No entries match the current filter")
            item.setForeground(Qt.black)
            self.table.setItem(0, 0, item)
            self._restore_table_height()
            return

        total = stats.total_words or 1
        self.table.setRowCount(len(stats.buckets))
        self.table.setSortingEnabled(False)
        for row, bucket in enumerate(stats.buckets):
            share = bucket.words / total * 100
            values = [
                bucket.label,
                format_number(bucket.entries),
                format_number(bucket.words),
                format_decimal(bucket.average_per_entry),
                f"{share:.1f}%",
            ]
            # What the column means, as a number, for the sort. The period uses
            # the ISO key so that months and days order chronologically rather
            # than alphabetically.
            sort_keys = [
                bucket.key,
                bucket.entries,
                bucket.words,
                bucket.average_per_entry,
                share,
            ]
            for column, text in enumerate(values):
                cell = _SortableItem(text, sort_keys[column])
                if column in (2, 4):
                    cell.setTextAlignment(
                        Qt.AlignRight | Qt.AlignVCenter
                    )
                self.table.setItem(row, column, cell)
        self.table.setSortingEnabled(True)
        # Sorting is remembered rather than asked of the header, because
        # rebuilding the table throws the cells away and the reader's choice
        # should survive a change of period.
        self.table.sortItems(self._sort_section, self._sort_order)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)

    def _remember_sort(self, section: int, order) -> None:
        self._sort_section = int(section)
        self._sort_order = order
        self._restore_table_height()

    def _restore_table_height(self) -> None:
        """Re-assert the table's request; resizing rows can otherwise clear it.

        The request is for TABLE_VISIBLE_ROWS rows to be *readable*, so the frame
        and the style sheet's margins are added on. A table 186px tall shows
        four of its own rows, not six, which is the difference between a list
        you can scan and one you have to scroll to read.
        """
        chrome = max(0, self.table.height() - self.table.viewport().height())
        self.table.setMinimumHeight(TABLE_MIN_HEIGHT + chrome)
        self.table.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Preferred
        )


# --------------------------------------------------------------------------
# import_window.py
# --------------------------------------------------------------------------

"""Import a password-protected Word diary into the database.

The window is deliberately two steps: *Preview* opens the file and lists what
it holds, and only then can *Import* be pressed. Decrypting a diary and reading
it takes long enough on a large file that doing it behind one button leaves the
user unsure whether anything is happening, and an import is easier to cancel
while it is still just a list.

Nothing is written until *Import* is pressed, and a wrong password only ever
costs a preview.
"""


from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


IMPORT_WINDOW_TITLE = "Import from Word"
FILE_FILTER = "Word documents (*.docx);;All files (*)"

#: Rows shown in the preview before it stops growing. A diary has thousands of
#: entries; the point of the list is to confirm the parse, not to read it.
MAX_PREVIEW_ROWS = 500

DATE_COLUMN, TITLE_COLUMN, WORDS_COLUMN = 0, 1, 2
# Enough preview rows to judge the import at a glance, without needing a
# scrollbar. The window scrolls, so a short screen costs a scrollbar rather
# than a one-row table.
PREVIEW_VISIBLE_ROWS = 5
PREVIEW_MIN_HEIGHT = 30 + PREVIEW_VISIBLE_ROWS * 26

POLICY_LABELS = {
    SKIP_EXISTING: "Skip entries already in the diary",
    IMPORT_ALL: "Import every entry (may create duplicates)",
}


class ReadThread(QThread):
    """Decrypt and parse the document off the UI thread."""

    read_ok = Signal(object)  # list[DiaryEntry]
    failed = Signal(str)

    def __init__(self, path: Path, password: str, parent=None) -> None:
        super().__init__(parent)
        self.path = path
        self.password = password

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            self.read_ok.emit(read_entries(self.path, self.password))
        except WordImportError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - always report to the UI
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ImportWindow(ScrollableDialog):
    """Choose a Word file, unlock it, then import it into the diary."""

    def __init__(self, parent, storage: LocalStorage) -> None:
        super().__init__(parent)
        self.storage = storage
        self.entries: list[DiaryEntry] = []
        self.plan: ImportPlan | None = None
        self.imported = 0
        self.status_message = ""
        self.file_ready = False

        self._thread: ReadThread | None = None

        self.setWindowTitle(IMPORT_WINDOW_TITLE)
        self.setMinimumWidth(720)

        self._build_ui()
        apply_role_fonts(self)
        self.finish_body()

    # -------------------------------------------------------------------- ui

    def _build_ui(self) -> None:
        root = self.body_layout()
        root.setSpacing(10)

        title = QLabel("Import from Word")
        title.setProperty("role", "title")
        root.addWidget(title)

        intro = QLabel(
            "Open a Word diary, unlock it, and add the entries it holds to "
            "this diary. Existing entries are never changed or deleted."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "hint")
        root.addWidget(intro)

        root.addWidget(self._build_file_group())
        root.addWidget(self._build_preview_group())
        root.addStretch(1)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setProperty("role", "hint")
        root.addWidget(self.status_label)

        # Close and Import stay put while the rest of the window scrolls.
        buttons = QHBoxLayout()
        buttons.setContentsMargins(16, 0, 16, 12)
        buttons.setSpacing(6)
        buttons.addStretch(1)
        self.cancel_btn = QPushButton("Close")
        self.cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_btn)
        self.import_btn = QPushButton("Import")
        self.import_btn.setDefault(True)
        self.import_btn.clicked.connect(self.run_import)
        buttons.addWidget(self.import_btn)
        self.pin_footer(buttons)

        self._update_buttons()

    def _build_file_group(self) -> QGroupBox:
        box = QGroupBox("Source")
        layout = QVBoxLayout(box)
        layout.setSpacing(7)

        file_row = QHBoxLayout()
        file_row.setSpacing(6)
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText("No file chosen")
        self.browse_btn = QPushButton("Choose File...")
        self.browse_btn.clicked.connect(self.choose_file)
        file_row.addWidget(self.path_edit, 1)
        file_row.addWidget(self.browse_btn)
        layout.addLayout(file_row)

        password_row = QHBoxLayout()
        password_row.setSpacing(6)
        password_row.addWidget(QLabel("Password"))
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setPlaceholderText("Leave empty if not encrypted")
        self.password_edit.returnPressed.connect(self.preview)
        self.password_edit.textChanged.connect(self._update_buttons)
        password_row.addWidget(self.password_edit, 1)
        self.show_box = QCheckBox("Show")
        self.show_box.toggled.connect(self._toggle_visibility)
        password_row.addWidget(self.show_box)
        layout.addLayout(password_row)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.preview_btn = QPushButton("Preview")
        self.preview_btn.clicked.connect(self.preview)
        actions.addWidget(self.preview_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.file_hint = QLabel("")
        self.file_hint.setWordWrap(True)
        self.file_hint.setProperty("role", "hint")
        layout.addWidget(self.file_hint)

        return box

    def _build_preview_group(self) -> QGroupBox:
        box = QGroupBox("Preview")
        layout = QVBoxLayout(box)
        layout.setSpacing(7)

        self.preview_label = QLabel("Choose a Word file and press Preview.")
        self.preview_label.setWordWrap(True)
        layout.addWidget(self.preview_label)

        policy_row = QHBoxLayout()
        policy_row.setSpacing(6)
        policy_row.addWidget(QLabel("Existing entries"))
        self.policy_combo = QComboBox()
        for key, text in POLICY_LABELS.items():
            self.policy_combo.addItem(text, key)
        self.policy_combo.currentIndexChanged.connect(self._replan)
        policy_row.addWidget(self.policy_combo, 1)
        layout.addLayout(policy_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Date", "Title", "Words"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(DATE_COLUMN, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(TITLE_COLUMN, QHeaderView.Stretch)
        header.setSectionResizeMode(WORDS_COLUMN, QHeaderView.ResizeToContents)
        self.table.setMinimumHeight(PREVIEW_MIN_HEIGHT)
        self.table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.table)

        return box

    def _toggle_visibility(self, visible: bool) -> None:
        self.password_edit.setEchoMode(
            QLineEdit.Normal if visible else QLineEdit.Password
        )

    # --------------------------------------------------------------- actions

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a Word file", "", FILE_FILTER
        )
        if not path:
            return
        self.set_path(Path(path))

    def set_path(self, path: Path) -> None:
        """Show ``path`` as the chosen file and clear the previous preview."""
        self.path_edit.setText(str(path))
        self.entries = []
        self.plan = None
        self._fill_table([])
        self.preview_label.setText("Press Preview to read the file.")
        self._describe_encryption(path)
        self._update_buttons()

    def _describe_encryption(self, path: Path) -> None:
        if not path.is_file():
            self.file_ready = False
            self.file_hint.setText("That file no longer exists.")
            self.file_hint.setProperty("role", "error")
            self.password_edit.setEnabled(False)
            return
        try:
            encrypted = is_encrypted_header(path)
        except WordImportError as exc:
            self.file_ready = False
            self.file_hint.setText(str(exc))
            self.file_hint.setProperty("role", "error")
            self.password_edit.setEnabled(False)
            return
        self.file_ready = True
        self.file_hint.setProperty("role", "hint")
        if encrypted:
            self.file_hint.setText(
                "This document is encrypted. Enter its password."
            )
        else:
            self.file_hint.setText(
                "This document is not encrypted, so the password is ignored."
            )
        self.password_edit.setEnabled(encrypted)

    def preview(self) -> None:
        if not self.file_ready or self._thread is not None:
            return
        self._set_busy(True, "Reading the file...")
        self._thread = ReadThread(
            self._chosen_path(), self.password_edit.text(), self
        )
        self._thread.read_ok.connect(self._on_read_ok)
        self._thread.failed.connect(self._on_read_failed)
        self._thread.finished.connect(self._on_read_finished)
        self._thread.start()

    def _on_read_ok(self, entries: list) -> None:
        self.entries = list(entries)
        self._replan()
        self._fill_table(self.entries)
        if len(self.entries) > MAX_PREVIEW_ROWS:
            self.status_label.setText(
                f"Showing the first {format_number(MAX_PREVIEW_ROWS)} of "
                f"{format_number(len(self.entries))} entries. All of them "
                "are imported."
            )

    def _on_read_failed(self, message: str) -> None:
        self.entries = []
        self.plan = None
        self._fill_table([])
        self.preview_label.setText("Could not read the file.")
        self.status_message = "Read failed"
        QMessageBox.warning(self, "Cannot Read File", message)

    def _on_read_finished(self) -> None:
        self._thread = None
        self._set_busy(False)

    def _replan(self) -> None:
        if not self.entries:
            self.plan = None
            return
        self.plan = plan_import(
            self.storage,
            self.entries,
            policy=self.policy_combo.currentData(),
            source=self._chosen_path(),
        )
        self.preview_label.setText(self._plan_text())
        self._update_buttons()

    def _plan_text(self) -> str:
        if self.plan is None:
            return ""
        text = (
            f"{format_number(self.plan.parsed)} entries found, "
            f"{format_number(self.plan.to_add)} to add"
        )
        if self.plan.duplicate_count:
            text += (
                f", {format_number(self.plan.duplicate_count)} already in "
                "the diary"
            )
        return text + f". Total: {format_number(self.plan.total_words)} words."

    def run_import(self) -> None:
        if self.plan is None or not self.plan.added:
            return
        confirm = QMessageBox.question(
            self,
            "Import Entries",
            f"Add {format_number(self.plan.to_add)} entries to the diary?\n"
            f"({self.storage.db_path})\n\n"
            "Existing entries are left as they are.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if confirm != QMessageBox.Yes:
            return

        self._set_busy(True, "Importing...")
        try:
            self.imported = run_import(self.storage, self.plan)
        except Exception as exc:  # noqa: BLE001 - always report to the UI
            self._set_busy(False)
            QMessageBox.critical(
                self, "Import Failed", f"{type(exc).__name__}: {exc}"
            )
            return

        self.status_message = (
            f"Imported {self.imported} entries from "
            f"{self.plan.source.name if self.plan.source else 'the Word file'}"
        )
        self.entries.clear()
        self.plan = None
        gc.collect()
        QMessageBox.information(
            self, "Import Complete", self.status_message + "."
        )
        self.accept()

    # --------------------------------------------------------------- helpers

    def _chosen_path(self) -> Path | None:
        text = self.path_edit.text().strip()
        return Path(text) if text else None

    def _fill_table(self, entries: list[DiaryEntry]) -> None:
        shown = entries[:MAX_PREVIEW_ROWS]
        self.table.setRowCount(len(shown))
        for row, entry in enumerate(shown):
            for column, text in enumerate(
                (
                    entry.date,
                    entry.display_title,
                    format_number(entry.word_count),
                )
            ):
                item = QTableWidgetItem(text)
                if column == TITLE_COLUMN:
                    item.setToolTip(entry.display_title)
                self.table.setItem(row, column, item)

    def _set_busy(self, busy: bool, message: str = "") -> None:
        """Disable everything the user could click while a read is running."""
        for widget in (
            self.browse_btn,
            self.preview_btn,
            self.show_box,
            self.policy_combo,
        ):
            widget.setEnabled(not busy)
        if busy:
            self.setCursor(Qt.WaitCursor)
            if message:
                self.status_label.setText(message)
        else:
            self.unsetCursor()
            self._update_buttons()

    def _update_buttons(self) -> None:
        busy = self._thread is not None
        self.preview_btn.setEnabled(self.file_ready and not busy)
        can_import = self.plan is not None and bool(self.plan.added) and not busy
        self.import_btn.setEnabled(can_import)
        self.import_btn.setText(
            "Import"
            if self.plan is None
            else f"Import ({format_number(self.plan.to_add)})"
        )


__all__ = ["ImportWindow", "ReadThread", "IMPORT_WINDOW_TITLE", "FILE_FILTER"]


# --------------------------------------------------------------------------
# export_dialog.py
# --------------------------------------------------------------------------

"""Choose what to export, in which format, and where it should go.

The dialog is a thin shell over :mod:`main`'s exporter: every control maps to a
field on :class:`main.ExportOptions`, and the live summary calls the same
:func:`main.select_entries` the writer will use, so the count shown is the count
that lands in the file. Nothing is written until Export is pressed, and a large
PDF runs on a worker thread rather than freezing the window.
"""


EXPORT_WINDOW_TITLE = "Export Diary"
EXPORT_MIN_WIDTH = 680

SCOPE_LABELS = {
    main.SCOPE_ALL: "All entries",
    main.SCOPE_FILTERED: "Current search results",
    main.SCOPE_RANGE: "Date range",
}
SCOPE_CHOICES = (main.SCOPE_ALL, main.SCOPE_FILTERED, main.SCOPE_RANGE)

EXPORT_SORT_LABELS = {
    main.EXPORT_SORT_DATE_ASC: "Date (oldest first)",
    main.EXPORT_SORT_DATE_DESC: "Date (newest first)",
    main.EXPORT_SORT_TITLE_ASC: "Title (A-Z)",
    main.EXPORT_SORT_TITLE_DESC: "Title (Z-A)",
    main.EXPORT_SORT_WORDS_ASC: "Word count (fewest first)",
    main.EXPORT_SORT_WORDS_DESC: "Word count (most first)",
}
EXPORT_SORT_CHOICES = (
    main.EXPORT_SORT_DATE_ASC,
    main.EXPORT_SORT_DATE_DESC,
    main.EXPORT_SORT_TITLE_ASC,
    main.EXPORT_SORT_TITLE_DESC,
    main.EXPORT_SORT_WORDS_ASC,
    main.EXPORT_SORT_WORDS_DESC,
)

PAGE_LABELS = {main.PAGE_A4: "A4", main.PAGE_LETTER: "Letter"}
PAGE_CHOICES = (main.PAGE_A4, main.PAGE_LETTER)

DELIMITER_LABELS = {
    main.CSV_COMMA: "Comma",
    main.CSV_SEMICOLON: "Semicolon",
    main.CSV_TAB: "Tab",
}

SAVE_FILTERS = {
    main.FORMAT_DOCX: "Word documents (*.docx);;All files (*)",
    main.FORMAT_PDF: "PDF documents (*.pdf);;All files (*)",
    main.FORMAT_CSV: "CSV files (*.csv);;All files (*)",
}

ENCRYPTED_WARNING = (
    "Exported files are not encrypted. Anyone who can open the file can read "
    "the diary, even when the diary itself is password protected."
)


def _setting_bool(value, fallback: bool) -> bool:
    if value is None:
        return fallback
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _setting_int(value, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _setting_float(value, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


class ExportThread(QThread):
    """Write the file off the UI thread."""

    exported = Signal(object)  # main.ExportResult
    failed = Signal(str)

    def __init__(
        self, path: Path, entries, options, parent=None, entry_loader=None
    ) -> None:
        super().__init__(parent)
        self.path = path
        self.entries = entries
        self.options = options
        self.entry_loader = entry_loader

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            self.exported.emit(
                main.export_diary(
                    self.path,
                    self.entries,
                    self.options,
                    entry_loader=self.entry_loader,
                )
            )
        except main.ExportError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - always report to the UI
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ExportDialog(ScrollableDialog):
    """Choose entries, format and options, then write the file."""

    def __init__(
        self,
        parent,
        entries,
        visible_ids=None,
        encrypted: bool = False,
        settings=None,
        entry_loader=None,
    ) -> None:
        super().__init__(parent)
        self.entries = entries
        self.visible_ids = set(visible_ids or ())
        self.encrypted = encrypted
        self.settings = settings
        self.entry_loader = entry_loader
        self.result: main.ExportResult | None = None
        self._thread: ExportThread | None = None
        self._auto_path = True
        self._summary_ok = False

        dates = sorted(
            entry.date
            for entry in (
                entries.values() if isinstance(entries, dict) else entries
            )
            if main.parse_date(entry.date)
        )
        self._first_date = dates[0] if dates else today_str()
        self._last_date = dates[-1] if dates else today_str()

        self.setWindowTitle(EXPORT_WINDOW_TITLE)
        self.setMinimumWidth(EXPORT_MIN_WIDTH)

        self._build_ui()
        apply_role_fonts(self)
        self._load_preferences()
        self._on_format_changed()
        self._on_scope_changed()
        self._update_summary()
        self.finish_body()

    # -------------------------------------------------------------------- ui

    def _build_ui(self) -> None:
        root = self.body_layout()
        root.setSpacing(10)

        title = QLabel(EXPORT_WINDOW_TITLE)
        title.setProperty("role", "title")
        root.addWidget(title)

        intro = QLabel(
            "Write the diary to a Word, PDF or CSV file. The export is a "
            "snapshot of the entries as they are now; the database is not "
            "changed."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "hint")
        root.addWidget(intro)

        if self.encrypted:
            warning = QLabel(ENCRYPTED_WARNING)
            warning.setWordWrap(True)
            warning.setProperty("role", "error")
            root.addWidget(warning)

        root.addWidget(self._build_format_group())
        root.addWidget(self._build_entries_group())

        self._document_group = self._build_document_group()
        self._page_group = self._build_page_group()
        self._csv_group = self._build_csv_group()
        root.addWidget(self._document_group)
        root.addWidget(self._page_group)
        root.addWidget(self._csv_group)
        root.addWidget(self._build_output_group())

        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        self.summary_label.setProperty("role", "hint")
        root.addWidget(self.summary_label)
        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(16, 0, 16, 12)
        buttons.setSpacing(6)
        buttons.addStretch(1)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        buttons.addWidget(self.close_btn)
        self.export_btn = QPushButton("Export")
        self.export_btn.setDefault(True)
        self.export_btn.clicked.connect(self.start_export)
        buttons.addWidget(self.export_btn)
        self.pin_footer(buttons)

    def _build_format_group(self) -> QGroupBox:
        box = QGroupBox("Format")
        form = QFormLayout(box)
        form.setSpacing(8)
        self.format_combo = QComboBox()
        for fmt in main.FORMATS:
            self.format_combo.addItem(main.FORMAT_LABELS[fmt], fmt)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        form.addRow("File type", self.format_combo)
        return box

    def _build_entries_group(self) -> QGroupBox:
        box = QGroupBox("Entries")
        form = QFormLayout(box)
        form.setSpacing(8)

        self.scope_combo = QComboBox()
        for scope in SCOPE_CHOICES:
            self.scope_combo.addItem(SCOPE_LABELS[scope], scope)
        self.scope_combo.currentIndexChanged.connect(self._on_scope_changed)
        form.addRow("Include", self.scope_combo)

        self.range_widget = QWidget()
        range_row = QHBoxLayout(self.range_widget)
        range_row.setContentsMargins(0, 0, 0, 0)
        range_row.setSpacing(6)
        self.from_edit = QDateEdit()
        self.to_edit = QDateEdit()
        for edit in (self.from_edit, self.to_edit):
            edit.setDisplayFormat(QT_DATE_FORMAT)
            edit.setCalendarPopup(True)
            edit.dateChanged.connect(self._update_summary)
        self.from_edit.setDate(str_to_qdate(self._first_date))
        self.to_edit.setDate(str_to_qdate(self._last_date))
        range_row.addWidget(self.from_edit)
        range_row.addWidget(QLabel("to"))
        range_row.addWidget(self.to_edit)
        range_row.addStretch(1)
        form.addRow("Date range", self.range_widget)

        self.sort_combo = QComboBox()
        for order in EXPORT_SORT_CHOICES:
            self.sort_combo.addItem(EXPORT_SORT_LABELS[order], order)
        self.sort_combo.currentIndexChanged.connect(self._update_summary)
        form.addRow("Order", self.sort_combo)

        self.include_empty_check = QCheckBox("Include entries with no title or text")
        self.include_empty_check.toggled.connect(self._update_summary)
        form.addRow("", self.include_empty_check)

        return box

    def _build_document_group(self) -> QGroupBox:
        box = QGroupBox("Document")
        form = QFormLayout(box)
        form.setSpacing(8)

        self.title_edit = QLineEdit(main.APP_NAME)
        form.addRow("Title", self.title_edit)

        self.font_combo = QComboBox()
        seen = set()
        for name in resolve_font_stack():
            if name and name not in seen:
                self.font_combo.addItem(name, name)
                seen.add(name)
        for name in cached_font_families():
            if name and name not in seen:
                self.font_combo.addItem(name, name)
                seen.add(name)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(main.MIN_FONT_SIZE, main.MAX_FONT_SIZE)
        self.size_spin.setSuffix(" pt")
        self.size_spin.setValue(main.DEFAULT_FONT_SIZE)
        self.size_spin.valueChanged.connect(self._update_summary)

        self.summary_check = QCheckBox("Include a summary under the title")
        self.summary_check.setChecked(True)
        self.word_count_check = QCheckBox("Show the word count under each heading")
        self.metadata_check = QCheckBox("Show the created and updated times")
        for check in (
            self.summary_check,
            self.word_count_check,
            self.metadata_check,
        ):
            check.toggled.connect(self._update_summary)

        form.addRow("Font", self.font_combo)
        form.addRow("Size", self.size_spin)
        form.addRow("", self.summary_check)
        form.addRow("", self.word_count_check)
        form.addRow("", self.metadata_check)
        return box

    def _build_page_group(self) -> QGroupBox:
        box = QGroupBox("Page")
        form = QFormLayout(box)
        form.setSpacing(8)

        self.page_combo = QComboBox()
        for size in PAGE_CHOICES:
            self.page_combo.addItem(PAGE_LABELS[size], size)
        self.page_combo.currentIndexChanged.connect(self._update_summary)

        self.margin_spin = QDoubleSpinBox()
        self.margin_spin.setRange(0.0, main.MAX_MARGIN_MM)
        self.margin_spin.setDecimals(0)
        self.margin_spin.setSuffix(" mm")
        self.margin_spin.setValue(main.DEFAULT_MARGIN_MM)
        self.margin_spin.valueChanged.connect(self._update_summary)

        self.page_break_check = QCheckBox("Start each entry on a new page")
        self.page_break_check.toggled.connect(self._update_summary)

        form.addRow("Page size", self.page_combo)
        form.addRow("Margin", self.margin_spin)
        form.addRow("", self.page_break_check)
        return box

    def _build_csv_group(self) -> QGroupBox:
        box = QGroupBox("CSV columns")
        layout = QVBoxLayout(box)
        layout.setSpacing(8)

        grid = QGridLayout()
        grid.setSpacing(5)
        self._column_boxes: dict[str, QCheckBox] = {}
        for index, column in enumerate(main.CSV_COLUMNS):
            check = QCheckBox(main.CSV_LABELS[column])
            check.setChecked(column in main.DEFAULT_CSV_COLUMNS)
            check.toggled.connect(self._update_summary)
            grid.addWidget(check, index // 3, index % 3)
            self._column_boxes[column] = check
        layout.addLayout(grid)

        form = QFormLayout()
        form.setSpacing(8)
        self.delimiter_combo = QComboBox()
        for delimiter in main.CSV_DELIMITERS:
            self.delimiter_combo.addItem(DELIMITER_LABELS[delimiter], delimiter)
        self.delimiter_combo.currentIndexChanged.connect(self._update_summary)
        self.header_check = QCheckBox("Include a header row")
        self.header_check.setChecked(True)
        self.header_check.toggled.connect(self._update_summary)
        form.addRow("Separator", self.delimiter_combo)
        form.addRow("", self.header_check)
        layout.addLayout(form)
        return box

    def _build_output_group(self) -> QGroupBox:
        box = QGroupBox("Output")
        layout = QVBoxLayout(box)
        layout.setSpacing(7)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.path_edit = QLineEdit()
        self.path_edit.textEdited.connect(self._on_path_edited)
        self.browse_btn = QPushButton("Choose...")
        self.browse_btn.clicked.connect(self.choose_path)
        row.addWidget(self.path_edit, 1)
        row.addWidget(self.browse_btn)
        layout.addLayout(row)

        hint = QLabel("The folder and file name the export will be written to.")
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return box

    # --------------------------------------------------------------- actions

    def _on_path_edited(self, _text: str) -> None:
        self._auto_path = False
        self._update_buttons()

    def _on_format_changed(self) -> None:
        if not hasattr(self, "summary_label"):
            return
        fmt = self.format_combo.currentData()
        if self._auto_path or not self.path_edit.text().strip():
            self.path_edit.setText(str(self._default_path(fmt)))
        else:
            current = Path(self.path_edit.text())
            if current.suffix.lower() in main.FORMAT_EXTENSIONS.values():
                self.path_edit.setText(
                    str(current.with_suffix(main.FORMAT_EXTENSIONS[fmt]))
                )
        self._page_group.setVisible(fmt in (main.FORMAT_DOCX, main.FORMAT_PDF))
        self._csv_group.setVisible(fmt == main.FORMAT_CSV)
        self._update_summary()

    def _on_scope_changed(self) -> None:
        if not hasattr(self, "summary_label"):
            return
        self.range_widget.setVisible(
            self.scope_combo.currentData() == main.SCOPE_RANGE
        )
        self._update_summary()

    def _default_path(self, fmt: str) -> Path:
        directory = Path.home()
        if self.settings is not None:
            saved = str(self.settings.value("export/last_dir", "") or "")
            if saved and Path(saved).is_dir():
                directory = Path(saved)
        return directory / f"MyDiary-{today_str()}{main.FORMAT_EXTENSIONS[fmt]}"

    def _options(self) -> main.ExportOptions:
        scope = self.scope_combo.currentData()
        is_range = scope == main.SCOPE_RANGE
        family = self.font_combo.currentData() or resolve_font_stack()[0]
        fallbacks = [family] + [
            name for name in resolve_font_stack() if name != family
        ]
        columns = tuple(
            column
            for column in main.CSV_COLUMNS
            if self._column_boxes[column].isChecked()
        )
        return main.ExportOptions(
            fmt=self.format_combo.currentData(),
            scope=scope,
            entry_ids=self.visible_ids,
            date_from=qdate_to_str(self.from_edit.date()) if is_range else "",
            date_to=qdate_to_str(self.to_edit.date()) if is_range else "",
            sort=self.sort_combo.currentData(),
            include_empty=self.include_empty_check.isChecked(),
            document_title=self.title_edit.text().strip() or main.APP_NAME,
            include_summary=self.summary_check.isChecked(),
            font_families=tuple(fallbacks),
            font_size=int(self.size_spin.value()),
            page_size=self.page_combo.currentData(),
            margin_mm=float(self.margin_spin.value()),
            page_break=self.page_break_check.isChecked(),
            show_word_count=self.word_count_check.isChecked(),
            show_metadata=self.metadata_check.isChecked(),
            delimiter=self.delimiter_combo.currentData(),
            header=self.header_check.isChecked(),
            columns=columns,
        )

    def _update_summary(self) -> None:
        if not hasattr(self, "summary_label"):
            return
        try:
            selected = main.select_entries(self.entries, self._options())
        except main.ExportError as exc:
            self._summary_ok = False
            self.summary_label.setText(str(exc))
            self._update_buttons()
            return

        words = sum(entry.word_count for entry in selected)
        count = format_number(len(selected))
        noun = "entry" if len(selected) == 1 else "entries"
        self.summary_label.setText(
            f"{count} {noun} - {format_number(words)} words will be exported"
            if selected
            else "There are no entries to export."
        )
        self._summary_ok = bool(selected)
        self._update_buttons()

    def _update_buttons(self) -> None:
        if not hasattr(self, "export_btn"):
            return
        busy = self._thread is not None
        columns_ok = (
            self.format_combo.currentData() != main.FORMAT_CSV
            or any(box.isChecked() for box in self._column_boxes.values())
        )
        self.export_btn.setEnabled(self._summary_ok and columns_ok and not busy)
        self.export_btn.setText("Exporting..." if busy else "Export")
        self.close_btn.setEnabled(not busy)
        self.browse_btn.setEnabled(not busy)

    def choose_path(self) -> None:
        fmt = self.format_combo.currentData()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Diary",
            self.path_edit.text() or str(self._default_path(fmt)),
            SAVE_FILTERS[fmt],
        )
        if path:
            self._auto_path = False
            self.path_edit.setText(path)
            self._update_buttons()

    def _target_path(self) -> Path | None:
        raw = self.path_edit.text().strip()
        if not raw:
            QMessageBox.information(
                self, EXPORT_WINDOW_TITLE, "Choose where to save the export."
            )
            return None
        path = Path(raw)
        if path.suffix.lower() not in main.FORMAT_EXTENSIONS.values():
            path = path.with_suffix(
                main.FORMAT_EXTENSIONS[self.format_combo.currentData()]
            )
        self.path_edit.setText(str(path))
        return path

    def start_export(self) -> None:
        if self._thread is not None:
            return
        path = self._target_path()
        if path is None:
            return
        if path.exists():
            answer = QMessageBox.question(
                self,
                "Replace File?",
                f"{path.name} already exists.\nReplace it?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

        options = self._options()
        try:
            selected = main.select_entries(self.entries, options)
        except main.ExportError as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))
            return
        if not selected:
            QMessageBox.information(
                self, EXPORT_WINDOW_TITLE, "There are no entries to export."
            )
            return

        self._save_preferences(options, path)
        self._thread = ExportThread(
            path, self.entries, options, self, entry_loader=self.entry_loader
        )
        self._thread.exported.connect(self._on_exported)
        self._thread.failed.connect(self._on_failed)
        self._thread.finished.connect(self._on_thread_done)
        self._update_buttons()
        self._thread.start()

    def _on_exported(self, result) -> None:
        self.result = result
        self.summary_label.setText(
            f"Exported {format_number(result.entries)} entries to {result.path}"
        )
        QMessageBox.information(
            self,
            "Export Complete",
            f"Exported {format_number(result.entries)} entries to:\n"
            f"{result.path}",
        )
        self.accept()

    def _on_failed(self, message: str) -> None:
        self.summary_label.setText("The export did not finish.")
        QMessageBox.warning(self, "Export Failed", message)

    def _on_thread_done(self) -> None:
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None
        self._update_summary()
        self._update_buttons()

    # ------------------------------------------------------------ preferences

    def _load_preferences(self) -> None:
        if self.settings is None:
            return

        fmt = str(self.settings.value("export/format", main.FORMAT_DOCX) or "")
        index = self.format_combo.findData(fmt)
        if index >= 0:
            self.format_combo.setCurrentIndex(index)

        family = str(self.settings.value("export/font", "") or "")
        index = self.font_combo.findData(family)
        if index >= 0:
            self.font_combo.setCurrentIndex(index)

        self.size_spin.setValue(
            min(
                max(
                    _setting_int(
                        self.settings.value(
                            "export/font_size", main.DEFAULT_FONT_SIZE
                        ),
                        main.DEFAULT_FONT_SIZE,
                    ),
                    main.MIN_FONT_SIZE,
                ),
                main.MAX_FONT_SIZE,
            )
        )

        page = str(self.settings.value("export/page_size", main.PAGE_A4) or "")
        index = self.page_combo.findData(page)
        if index >= 0:
            self.page_combo.setCurrentIndex(index)

        self.margin_spin.setValue(
            min(
                max(
                    _setting_float(
                        self.settings.value(
                            "export/margin_mm", main.DEFAULT_MARGIN_MM
                        ),
                        main.DEFAULT_MARGIN_MM,
                    ),
                    0.0,
                ),
                main.MAX_MARGIN_MM,
            )
        )
        self.page_break_check.setChecked(
            _setting_bool(self.settings.value("export/page_break"), False)
        )
        self.word_count_check.setChecked(
            _setting_bool(self.settings.value("export/word_count"), False)
        )
        self.metadata_check.setChecked(
            _setting_bool(self.settings.value("export/metadata"), False)
        )
        self.summary_check.setChecked(
            _setting_bool(self.settings.value("export/summary"), True)
        )
        self.include_empty_check.setChecked(
            _setting_bool(self.settings.value("export/include_empty"), False)
        )
        self.header_check.setChecked(
            _setting_bool(self.settings.value("export/header"), True)
        )

        delimiter = str(
            self.settings.value("export/delimiter", main.CSV_COMMA) or ""
        )
        index = self.delimiter_combo.findData(delimiter)
        if index >= 0:
            self.delimiter_combo.setCurrentIndex(index)

        saved_columns = str(
            self.settings.value(
                "export/columns", ",".join(main.DEFAULT_CSV_COLUMNS)
            )
            or ""
        )
        wanted = {column for column in saved_columns.split(",") if column}
        for column, check in self._column_boxes.items():
            check.setChecked(column in wanted)

        sort = str(
            self.settings.value("export/sort", main.EXPORT_SORT_DATE_ASC) or ""
        )
        index = self.sort_combo.findData(sort)
        if index >= 0:
            self.sort_combo.setCurrentIndex(index)

    def _save_preferences(
        self, options: main.ExportOptions, path: Path
    ) -> None:
        if self.settings is None:
            return
        self.settings.setValue("export/format", options.fmt)
        self.settings.setValue("export/last_dir", str(path.parent))
        self.settings.setValue("export/font", options.font_families[0])
        self.settings.setValue("export/font_size", options.font_size)
        self.settings.setValue("export/page_size", options.page_size)
        self.settings.setValue("export/margin_mm", options.margin_mm)
        self.settings.setValue("export/page_break", options.page_break)
        self.settings.setValue("export/word_count", options.show_word_count)
        self.settings.setValue("export/metadata", options.show_metadata)
        self.settings.setValue("export/summary", options.include_summary)
        self.settings.setValue("export/include_empty", options.include_empty)
        self.settings.setValue("export/delimiter", options.delimiter)
        self.settings.setValue("export/header", options.header)
        self.settings.setValue("export/columns", ",".join(options.columns))
        self.settings.setValue("export/sort", options.sort)
        self.settings.sync()

    # ------------------------------------------------------------ life cycle

    def reject(self) -> None:
        if self._thread is not None:
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self._thread is not None:
            event.ignore()
            return
        super().closeEvent(event)


__all__ = ["ExportDialog", "ExportThread", "EXPORT_WINDOW_TITLE"]


# --------------------------------------------------------------------------
# main_window.py
# --------------------------------------------------------------------------

"""Main application window: toolbar, calendar + directory sidebar, editor."""


import random

from PySide6.QtCore import QDate, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QFont,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPen,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTextEdit,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)


SORT_DATE_DESC = "date_desc"
SORT_DATE_ASC = "date_asc"
SORT_WORDS_DESC = "words_desc"
SORT_WORDS_ASC = "words_asc"

VIEW_TREE = "tree"
VIEW_LIST = "list"

# Upper bound for the remembered left panel width. Wide enough to be useful on a
# large monitor, narrow enough that the editor always keeps a usable column.
SIDEBAR_MAX_WIDTH = 640

SORT_LABELS = {
    SORT_DATE_DESC: "Date (newest first)",
    SORT_DATE_ASC: "Date (oldest first)",
    SORT_WORDS_DESC: "Word count (most first)",
    SORT_WORDS_ASC: "Word count (fewest first)",
}

WEEKDAY_HEADERS = ("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")


class _CalendarGrid(QWidget):
    """Custom-painted monthly calendar grid with bold + dot entry markers."""

    date_clicked = Signal(QDate)
    date_double_clicked = Signal(QDate)

    HEADER_HEIGHT = 18
    ROW_HEIGHT = 23
    ROWS = 6
    COLS = 7

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        today = QDate.currentDate()
        self._year = today.year()
        self._month = today.month()
        self._selected_date = today
        self._entry_dates: set[str] = set()
        self._hover_index = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self.HEADER_HEIGHT + self.ROWS * self.ROW_HEIGHT + 4)

    def sizeHint(self) -> QSize:
        return QSize(230, self.HEADER_HEIGHT + self.ROWS * self.ROW_HEIGHT + 4)

    def set_month(self, year: int, month: int) -> None:
        if self._year == year and self._month == month:
            return
        self._year = year
        self._month = month
        self._hover_index = -1
        self.update()

    def set_selected_date(self, date_val: QDate) -> None:
        if not date_val.isValid():
            return
        self._selected_date = date_val
        self.update()

    def set_entry_dates(self, dates: set[str]) -> None:
        if dates == self._entry_dates:
            return
        self._entry_dates = set(dates)
        self.update()

    def _start_date(self) -> QDate:
        first = QDate(self._year, self._month, 1)
        # Qt dayOfWeek: Mon=1..Sun=7 -> Sun=0..Sat=6
        offset = first.dayOfWeek() % 7
        return first.addDays(-offset)

    def _cell_date(self, index: int) -> QDate:
        return self._start_date().addDays(index)

    def _index_at(self, pos) -> int:
        y = pos.y() - self.HEADER_HEIGHT
        if y < 0 or y >= self.ROWS * self.ROW_HEIGHT:
            return -1
        col_w = self.width() / self.COLS
        if col_w <= 0:
            return -1
        col = int(pos.x() // col_w)
        row = int(y // self.ROW_HEIGHT)
        if 0 <= col < self.COLS and 0 <= row < self.ROWS:
            return row * self.COLS + col
        return -1

    def mouseMoveEvent(self, event) -> None:
        idx = self._index_at(event.position())
        if idx != self._hover_index:
            self._hover_index = idx
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover_index != -1:
            self._hover_index = -1
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            idx = self._index_at(event.position())
            if idx >= 0:
                clicked = self._cell_date(idx)
                self._selected_date = clicked
                if clicked.year() != self._year or clicked.month() != self._month:
                    self._year = clicked.year()
                    self._month = clicked.month()
                self.update()
                self.date_clicked.emit(clicked)
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            idx = self._index_at(event.position())
            if idx >= 0:
                self.date_double_clicked.emit(self._cell_date(idx))
                return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # noqa: ARG002
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        col_w = self.width() / self.COLS
        base_font = QFont(self.font())
        c = theme_colors()

        # Weekday header row
        header_font = QFont(base_font)
        header_font.setPointSize(max(7, base_font.pointSize() - 1))
        header_font.setBold(False)
        painter.setFont(header_font)
        painter.setPen(QColor(c["text_muted"]))
        for col, name in enumerate(WEEKDAY_HEADERS):
            rect = QRectF(col * col_w, 0, col_w, self.HEADER_HEIGHT)
            painter.drawText(rect, Qt.AlignCenter, name)

        today = QDate.currentDate()
        start = self._start_date()

        for idx in range(self.ROWS * self.COLS):
            row = idx // self.COLS
            col = idx % self.COLS
            cell_date = start.addDays(idx)
            date_str = qdate_to_str(cell_date)
            in_month = (
                cell_date.year() == self._year and cell_date.month() == self._month
            )
            has_entry = date_str in self._entry_dates
            is_selected = cell_date == self._selected_date
            is_today = cell_date == today
            is_hovered = idx == self._hover_index

            x = col * col_w
            y = self.HEADER_HEIGHT + row * self.ROW_HEIGHT
            d = min(col_w - 4.0, self.ROW_HEIGHT - 1.0, 22.0)
            cx = x + col_w / 2.0
            cy = y + self.ROW_HEIGHT / 2.0
            circle_rect = QRectF(cx - d / 2.0, cy - d / 2.0, d, d)

            # Background circle
            if is_selected:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(c["accent"]))
                painter.drawEllipse(circle_rect)
            elif is_hovered:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(c["hover"]))
                painter.drawEllipse(circle_rect)
            elif is_today:
                painter.setPen(QPen(QColor(c["border_strong"]), 1.0))
                painter.setBrush(QColor(c["surface_alt"]))
                painter.drawEllipse(circle_rect)

            # Day number (never bold; dot below indicates entries)
            day_font = QFont(base_font)
            day_font.setBold(False)
            painter.setFont(day_font)

            if is_selected:
                fg = QColor(c["text_on_accent"])
            elif not in_month:
                fg = QColor(c["border_strong"])
            else:
                fg = QColor(c["text"])
            painter.setPen(fg)

            text_rect = (
                circle_rect.adjusted(0, -2.0, 0, -2.0)
                if has_entry
                else circle_rect
            )
            painter.drawText(text_rect, Qt.AlignCenter, str(cell_date.day()))

            # Dot under the date number for days with entries
            if has_entry:
                dot_r = 1.6
                dot_y = circle_rect.bottom() - 3.6
                painter.setPen(Qt.NoPen)
                painter.setBrush(fg)
                painter.drawEllipse(
                    QRectF(cx - dot_r, dot_y - dot_r, dot_r * 2.0, dot_r * 2.0)
                )


class DiaryCalendarWidget(QFrame):
    """Monthly calendar card with navigation and entry indicators."""

    date_selected = Signal(str)
    date_double_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "card")

        today = QDate.currentDate()
        self._year = today.year()
        self._month = today.month()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 4)
        layout.setSpacing(3)

        header = QHBoxLayout()
        header.setSpacing(3)

        self.month_label = QLabel("")
        self.month_label.setProperty("role", "subtitle")
        header.addWidget(self.month_label)
        header.addStretch(1)

        self.prev_btn = QPushButton("<")
        self.prev_btn.setProperty("role", "iconBtn")
        self.prev_btn.setToolTip("Previous month")
        self.prev_btn.setFixedWidth(24)
        self.prev_btn.clicked.connect(self.prev_month)
        header.addWidget(self.prev_btn)

        self.today_btn = QPushButton("Today")
        self.today_btn.setProperty("role", "iconBtn")
        self.today_btn.setToolTip("Jump to today")
        self.today_btn.clicked.connect(self.go_today)
        header.addWidget(self.today_btn)

        self.next_btn = QPushButton(">")
        self.next_btn.setProperty("role", "iconBtn")
        self.next_btn.setToolTip("Next month")
        self.next_btn.setFixedWidth(24)
        self.next_btn.clicked.connect(self.next_month)
        header.addWidget(self.next_btn)

        layout.addLayout(header)

        self.grid = _CalendarGrid(self)
        self.grid.date_clicked.connect(self._on_grid_clicked)
        self.grid.date_double_clicked.connect(self._on_grid_double_clicked)
        layout.addWidget(self.grid)

        self._update_header()

    def _update_header(self) -> None:
        self.month_label.setText(f"{self._year:04d}-{self._month:02d}")

    def prev_month(self) -> None:
        current = QDate(self._year, self._month, 1).addMonths(-1)
        self._year = current.year()
        self._month = current.month()
        self.grid.set_month(self._year, self._month)
        self._update_header()

    def next_month(self) -> None:
        current = QDate(self._year, self._month, 1).addMonths(1)
        self._year = current.year()
        self._month = current.month()
        self.grid.set_month(self._year, self._month)
        self._update_header()

    def go_today(self) -> None:
        today = QDate.currentDate()
        self._year = today.year()
        self._month = today.month()
        self.grid.set_month(self._year, self._month)
        self.grid.set_selected_date(today)
        self._update_header()
        self.date_selected.emit(qdate_to_str(today))

    def set_entry_dates(self, dates: set[str]) -> None:
        self.grid.set_entry_dates(dates)

    def set_selected_date(self, date_str: str) -> None:
        parsed = str_to_qdate(date_str)
        if not parsed.isValid():
            return
        self._year = parsed.year()
        self._month = parsed.month()
        self.grid.set_month(self._year, self._month)
        self.grid.set_selected_date(parsed)
        self._update_header()

    def displayed_year_month(self) -> tuple[int, int]:
        return (self._year, self._month)

    def selected_date_str(self) -> str:
        return qdate_to_str(self.grid._selected_date)

    def _on_grid_clicked(self, clicked: QDate) -> None:
        self._year = clicked.year()
        self._month = clicked.month()
        self._update_header()
        self.date_selected.emit(qdate_to_str(clicked))

    def _on_grid_double_clicked(self, clicked: QDate) -> None:
        self._year = clicked.year()
        self._month = clicked.month()
        self._update_header()
        self.date_double_clicked.emit(qdate_to_str(clicked))


class MainWindow(QMainWindow):
    def __init__(self, storage: LocalStorage | None = None) -> None:
        super().__init__()
        self.storage = storage or LocalStorage()
        self.storage.ensure()
        self.settings = QSettings("MyDiary", "MyDiary")
        # Read the title and body styles before any widget is built, so
        # apply_role_fonts() below picks them up on the first pass.
        set_text_styles(*load_text_styles(self.settings))
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, load_theme(self.settings))

        self._entries: dict[str, DiaryEntry] = self.storage.load_summaries()
        self._current_id: str | None = None
        self._dirty = False
        self._loading = False
        self._syncing = False
        self._saved_title = ""
        self._saved_body = ""
        self._saved_date = today_str()
        # Pristine copy of the open entry, i.e. the state that is on disk. The
        # edit handlers write straight into self._entries, so this snapshot is
        # the only way to put an entry back the way it was on discard.
        self._baseline: DiaryEntry | None = None
        self._refresh_queued = False
        self._applying_line_height = False
        self._expanded_groups: set[str] = set()
        self._tree_initialized = False
        self._hidden_view_dirty = False
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self._refresh_list)

        # Expensive UI work is delayed until typing pauses.  Rebuilding the
        # sidebar, recounting a long entry and formatting every text block on
        # each key press made the editor stutter noticeably.
        self._list_refresh_timer = QTimer(self)
        self._list_refresh_timer.setSingleShot(True)
        self._list_refresh_timer.setInterval(250)
        self._list_refresh_timer.timeout.connect(self._run_queued_refresh)

        self._word_count_timer = QTimer(self)
        self._word_count_timer.setSingleShot(True)
        self._word_count_timer.setInterval(200)
        self._word_count_timer.timeout.connect(self._update_word_count)

        self._line_height_timer = QTimer(self)
        self._line_height_timer.setSingleShot(True)
        self._line_height_timer.setInterval(450)
        self._line_height_timer.timeout.connect(self._apply_body_line_height)

        self._sync_thread: SyncThread | None = None
        self._analysis: AnalysisWindow | None = None
        self._idle_lock_minutes = load_auto_lock_minutes(self.settings)
        self._idle_lock_timer = QTimer(self)
        self._idle_lock_timer.setSingleShot(True)
        self._idle_lock_timer.timeout.connect(self._auto_lock_if_encrypted)
        self._apply_auto_lock_setting()

        self.setWindowTitle(main.APP_TITLE)
        self.resize(1120, 720)
        self.setMinimumSize(840, 540)

        self._build_toolbar()
        self._build_central()
        self._build_statusbar()
        self._build_shortcuts()
        self._restore_state()
        # apply_text_styles() already calls apply_role_fonts(); avoid a full
        # duplicate traversal of every child widget during startup.
        self.apply_text_styles()

        self.search_edit.setText("")
        self._refresh_list()
        self._open_initial_entry()
        self._warn_corrupt_entries()

    # ------------------------------------------------------------------ setup

    def _build_toolbar(self) -> None:
        bar = QToolBar("Main")
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonTextOnly)

        self.action_new = QAction("New Entry", self)
        self.action_new.triggered.connect(self.new_entry)
        bar.addAction(self.action_new)

        self.action_analysis = QAction("Statistics", self)
        self.action_analysis.triggered.connect(self.open_analysis)
        bar.addAction(self.action_analysis)

        self.action_random = QAction("Random Entry", self)
        self.action_random.triggered.connect(self.random_entry)
        bar.addAction(self.action_random)

        bar.addSeparator()

        self.action_settings = QAction("Settings...", self)
        self.action_settings.triggered.connect(self.open_settings_dialog)
        bar.addAction(self.action_settings)

        self.action_upload = QAction("Upload", self)
        self.action_upload.setToolTip(
            "Replace the cloud database with the one on this device"
        )
        self.action_upload.triggered.connect(
            lambda: self.start_transfer("upload")
        )
        bar.addAction(self.action_upload)

        self.action_download = QAction("Download", self)
        self.action_download.setToolTip(
            "Replace the database on this device with the cloud copy"
        )
        self.action_download.triggered.connect(
            lambda: self.start_transfer("download")
        )
        bar.addAction(self.action_download)

        bar.addSeparator()

        self.action_security = QAction("Encryption...", self)
        self.action_security.triggered.connect(self.open_security_dialog)
        bar.addAction(self.action_security)

        self.action_lock_now = QAction("Lock Now", self)
        self.action_lock_now.setToolTip("Lock the encrypted diary immediately")
        self.action_lock_now.triggered.connect(lambda: self._lock_now(prompt_unlock=True))
        self.action_lock_now.setEnabled(self.storage.is_encrypted and not self.storage.is_locked)
        bar.addAction(self.action_lock_now)

        spacer = QWidget()
        spacer.setSizePolicy(
            spacer.sizePolicy().horizontalPolicy().Expanding,
            spacer.sizePolicy().verticalPolicy(),
        )
        bar.addWidget(spacer)

        self.toolbar_hint = QLabel("")
        bar.addWidget(self.toolbar_hint)

        self.addToolBar(bar)
        self.toolbar = bar

    def _build_central(self) -> None:
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(2)

        self.list_panel = self._build_list_panel()
        splitter.addWidget(self.list_panel)
        splitter.addWidget(self._build_editor_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([290, 830])
        self.splitter = splitter
        self.setCentralWidget(splitter)

    def _build_list_panel(self) -> QWidget:
        panel = QWidget()
        panel.setMinimumWidth(210)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 6, 6)
        layout.setSpacing(6)

        self.calendar = DiaryCalendarWidget(panel)
        self.calendar.date_selected.connect(self._on_calendar_date_selected)
        self.calendar.date_double_clicked.connect(
            self._on_calendar_date_double_clicked
        )
        layout.addWidget(self.calendar)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search title, content or date...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._search_timer.start())
        layout.addWidget(self.search_edit)

        sort_row = QHBoxLayout()
        sort_row.setSpacing(6)
        label = QLabel("Sort")
        label.setProperty("role", "hint")
        sort_row.addWidget(label)
        self.sort_combo = QComboBox()
        for key, text in SORT_LABELS.items():
            self.sort_combo.addItem(text, key)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        sort_row.addWidget(self.sort_combo, 1)
        layout.addLayout(sort_row)

        dir_header = QHBoxLayout()
        dir_header.setSpacing(4)
        dir_label = QLabel("Directory")
        dir_label.setProperty("role", "subtitle")
        dir_header.addWidget(dir_label)
        dir_header.addStretch(1)

        self.expand_all_btn = QPushButton("Expand")
        self.expand_all_btn.setProperty("role", "iconBtn")
        self.expand_all_btn.setToolTip("Expand or collapse all folders")
        self.expand_all_btn.clicked.connect(self._toggle_expand_all)
        dir_header.addWidget(self.expand_all_btn)

        self.view_toggle_btn = QPushButton("List")
        self.view_toggle_btn.setProperty("role", "iconBtn")
        self.view_toggle_btn.setToolTip(
            "Switch between Directory tree and flat List view"
        )
        self.view_toggle_btn.clicked.connect(self._toggle_directory_view)
        dir_header.addWidget(self.view_toggle_btn)

        layout.addLayout(dir_header)

        self.dir_stack = QStackedWidget()

        self.tree_widget = QTreeWidget()
        self.tree_widget.setHeaderHidden(True)
        self.tree_widget.setIndentation(9)
        self.tree_widget.setAnimated(True)
        self.tree_widget.setUniformRowHeights(True)
        self.tree_widget.currentItemChanged.connect(
            self._on_tree_selection_changed
        )
        self.tree_widget.itemDoubleClicked.connect(self._on_tree_double_clicked)
        self.tree_widget.itemExpanded.connect(self._on_tree_item_expanded)
        self.tree_widget.itemCollapsed.connect(self._on_tree_item_collapsed)
        self.dir_stack.addWidget(self.tree_widget)

        self.list_widget = QListWidget()
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.currentItemChanged.connect(self._on_selection_changed)
        self.list_widget.itemDoubleClicked.connect(
            lambda _item: self.focus_editor()
        )
        self.dir_stack.addWidget(self.list_widget)

        layout.addWidget(self.dir_stack, 1)

        self.count_label = QLabel("")
        self.count_label.setProperty("role", "statLabel")
        layout.addWidget(self.count_label)

        return panel

    def _build_editor_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 10, 12, 8)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)

        date_lbl = QLabel("Date")
        date_lbl.setProperty("role", "hint")
        header.addWidget(date_lbl)

        self.date_edit = QDateEdit()
        self.date_edit.setDisplayFormat(QT_DATE_FORMAT)
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setFixedWidth(114)
        self.date_edit.dateChanged.connect(self._on_date_edited)
        header.addWidget(self.date_edit)

        title_lbl = QLabel("Title")
        title_lbl.setProperty("role", "hint")
        header.addWidget(title_lbl)

        self.title_edit = QLineEdit()
        self.title_edit.setProperty("role", "heading")
        self.title_edit.setPlaceholderText("Untitled")
        self.title_edit.textChanged.connect(self._on_title_edited)
        header.addWidget(self.title_edit, 1)

        self.save_button = QLabel("Unsaved")
        self.save_button.setProperty("role", "badge")
        self.save_button.setVisible(False)
        header.addWidget(self.save_button)

        self.save_btn = _button("Save", self.save_current)
        self.save_btn.setFixedWidth(68)
        header.addWidget(self.save_btn)

        self.delete_btn = _button("Delete", self.delete_current, flat=True)
        self.delete_btn.setFixedWidth(66)
        self.delete_btn.setProperty("danger", "true")
        header.addWidget(self.delete_btn)

        row = (self.date_edit, self.title_edit, self.save_btn, self.delete_btn)
        row_height = max(widget.sizeHint().height() for widget in row)
        for widget in row:
            widget.setFixedHeight(row_height)

        layout.addLayout(header)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFixedHeight(1)
        line.setProperty("role", "divider")
        layout.addWidget(line)

        self.editor = QTextEdit()
        self.editor.setProperty("role", "writing")
        self.editor.setAcceptRichText(False)
        self.editor.setPlaceholderText(
            "How was your day? Write something down..."
        )
        self.editor.textChanged.connect(self._on_body_changed)
        layout.addWidget(self.editor, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.word_count_label = QLabel("Words: 0")
        self.word_count_label.setProperty("role", "badge")
        footer.addWidget(self.word_count_label)
        layout.addLayout(footer)

        self._update_footer()
        return panel

    def _build_statusbar(self) -> None:
        status = QStatusBar()
        self.setStatusBar(status)
        self.status_left = QLabel(f"Database: {self.storage.db_path}")
        status.addWidget(self.status_left)
        self.status_right = QLabel("")
        status.addPermanentWidget(self.status_right)

    def _build_shortcuts(self) -> None:
        def add(seq: str, slot) -> None:
            action = QAction(self)
            action.setShortcut(QKeySequence(seq))
            action.triggered.connect(slot)
            self.addAction(action)

        add("Ctrl+N", self.new_entry)
        add("Ctrl+S", self.save_current)
        add("Ctrl+F", lambda: self.search_edit.setFocus())
        add("Ctrl+R", self.random_entry)
        add("Ctrl+D", self.delete_current)
        add("Ctrl+U", lambda: self.start_transfer("upload"))
        add("Ctrl+Shift+D", lambda: self.start_transfer("download"))
        add("Ctrl+E", self.open_analysis)
        add("Ctrl+Shift+E", self.open_export_dialog)

    def _restore_state(self) -> None:
        sort_mode = self.settings.value("sort", SORT_DATE_DESC)
        index = self.sort_combo.findData(sort_mode)
        if index >= 0:
            self.sort_combo.setCurrentIndex(index)
        view_mode = str(self.settings.value("directory_view", VIEW_TREE) or VIEW_TREE)
        self.set_directory_view(
            view_mode if view_mode in (VIEW_TREE, VIEW_LIST) else VIEW_TREE
        )
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        state = self.settings.value("splitter")
        if state:
            self.splitter.restoreState(state)
        self._restore_sidebar_width()
        self.current_id_restore = self.settings.value("current_entry", "")

    def _restore_sidebar_width(self) -> None:
        """Re-apply the remembered left panel width.

        QSplitter.saveState() stores a version-tagged blob that Qt throws away
        after an upgrade, so the width is also kept as a plain integer. The blob
        is only trusted once we know it still matches; otherwise the integer is
        authoritative.
        """
        raw = self.settings.value("sidebar_width")
        try:
            width = int(raw)
        except (TypeError, ValueError):
            return
        floor = self.list_panel.minimumWidth()
        # Clamped against a constant rather than the current window width: this
        # runs during __init__, before the window has a real size, and a
        # width-relative cap would read the not-yet-laid-out geometry and throw
        # away the width the user actually chose.
        width = max(floor, min(width, SIDEBAR_MAX_WIDTH))
        sizes = self.splitter.sizes()
        if len(sizes) != 2 or sizes[0] == width:
            return
        self.splitter.setSizes([width, max(1, sizes[1] + sizes[0] - width)])

    def _save_sidebar_width(self) -> None:
        sizes = self.splitter.sizes()
        if sizes:
            self.settings.setValue("sidebar_width", int(sizes[0]))

    # ------------------------------------------------------------ list logic

    def set_directory_view(self, mode: str) -> None:
        is_tree = mode != VIEW_LIST
        self.dir_stack.setCurrentIndex(0 if is_tree else 1)
        self.view_toggle_btn.setText("List" if is_tree else "Tree")
        self.expand_all_btn.setVisible(is_tree)
        self.settings.setValue("directory_view", VIEW_TREE if is_tree else VIEW_LIST)
        if self._hidden_view_dirty and hasattr(self, "tree_widget"):
            self._hidden_view_dirty = False
            self._refresh_list()

    def _toggle_directory_view(self) -> None:
        current = VIEW_TREE if self.dir_stack.currentIndex() == 0 else VIEW_LIST
        self.set_directory_view(VIEW_LIST if current == VIEW_TREE else VIEW_TREE)

    def _toggle_expand_all(self) -> None:
        any_collapsed = False
        for i in range(self.tree_widget.topLevelItemCount()):
            year_item = self.tree_widget.topLevelItem(i)
            if not year_item.isExpanded():
                any_collapsed = True
                break
            for j in range(year_item.childCount()):
                if not year_item.child(j).isExpanded():
                    any_collapsed = True
                    break
            if any_collapsed:
                break
        if any_collapsed:
            self.tree_widget.expandAll()
            self.expand_all_btn.setText("Collapse")
        else:
            self.tree_widget.collapseAll()
            self.expand_all_btn.setText("Expand")

    def _visible_entries(self) -> list[DiaryEntry]:
        needle = self.search_edit.text().strip()
        entries = [
            e for e in self._entries.values() if not needle or e.matches(needle)
        ]
        mode = self.sort_combo.currentData() or SORT_DATE_DESC
        if mode == SORT_DATE_ASC:
            entries.sort(key=lambda e: (e.date, e.created_at))
        elif mode == SORT_WORDS_DESC:
            entries.sort(key=lambda e: (-e.word_count, e.date))
        elif mode == SORT_WORDS_ASC:
            entries.sort(key=lambda e: (e.word_count, e.date))
        else:
            entries.sort(key=lambda e: (e.date, e.created_at), reverse=True)
        return entries

    def _refresh_list(self) -> None:
        previous = self._current_id
        self._loading = True
        is_tree = self.dir_stack.currentIndex() == 0

        self.calendar.set_entry_dates(
            {e.date for e in self._entries.values() if e.date}
        )

        visible = self._visible_entries()
        if is_tree:
            self.tree_widget.setUpdatesEnabled(False)
            self.tree_widget.blockSignals(True)
            try:
                self._rebuild_tree(visible, previous)
            finally:
                self.tree_widget.blockSignals(False)
                self.tree_widget.setUpdatesEnabled(True)
            self._hidden_view_dirty = True
        else:
            self.list_widget.setUpdatesEnabled(False)
            self.list_widget.blockSignals(True)
            try:
                self.list_widget.clear()
                for entry in visible:
                    item = QListWidgetItem(entry.list_text)
                    item.setData(Qt.UserRole, entry.id)
                    if entry.body_loaded and entry.body:
                        preview = entry.body.strip().replace("\n", " ")[:60]
                        item.setToolTip(
                            entry.list_text + (f"\n{preview}..." if preview else "")
                        )
                    else:
                        item.setToolTip(entry.list_text)
                    self.list_widget.addItem(item)
                    if entry.id == previous:
                        self.list_widget.setCurrentItem(item)
            finally:
                self.list_widget.blockSignals(False)
                self.list_widget.setUpdatesEnabled(True)
            self._hidden_view_dirty = True

        total = len(self._entries)
        shown = len(visible)
        needle = self.search_edit.text().strip()
        if needle:
            self.count_label.setText(
                f"Showing {format_number(shown)} of {format_number(total)} entries"
            )
        else:
            self.count_label.setText(
                f"{format_number(total)} "
                f"{'entry' if total == 1 else 'entries'}"
            )
        self._loading = False

    def _rebuild_tree(
        self, visible: list[DiaryEntry], previous_id: str | None
    ) -> None:
        self.tree_widget.clear()
        if not visible:
            return

        mode = self.sort_combo.currentData() or SORT_DATE_DESC
        ascending = mode == SORT_DATE_ASC
        needle = self.search_edit.text().strip()

        by_year: dict[str, dict[str, list[DiaryEntry]]] = {}
        for entry in visible:
            year = entry.date[:4] if len(entry.date) >= 4 and entry.date[:4].isdigit() else "Other"
            month = entry.date[:7] if len(entry.date) >= 7 else year
            by_year.setdefault(year, {}).setdefault(month, []).append(entry)

        year_keys = sorted(by_year.keys(), reverse=not ascending)
        if not self._tree_initialized and year_keys:
            first_year = year_keys[0]
            first_month = sorted(by_year[first_year].keys(), reverse=not ascending)[0]
            self._expanded_groups.add(first_year)
            self._expanded_groups.add(first_month)
            self._tree_initialized = True

        selected_item: QTreeWidgetItem | None = None
        for year in year_keys:
            months = by_year[year]
            year_count = sum(len(items) for items in months.values())
            year_item = QTreeWidgetItem([f"{year}  ({year_count})"])
            year_item.setData(0, Qt.UserRole + 1, year)
            year_font = QFont(self.tree_widget.font())
            year_font.setBold(True)
            year_item.setFont(0, year_font)
            self.tree_widget.addTopLevelItem(year_item)

            expand_year = bool(needle) or (year in self._expanded_groups)

            for month in sorted(months.keys(), reverse=not ascending):
                month_entries = months[month]
                month_item = QTreeWidgetItem(
                    [f"{month}  ({len(month_entries)})"]
                )
                month_item.setData(0, Qt.UserRole + 1, month)
                year_item.addChild(month_item)
                expand_month = bool(needle) or (month in self._expanded_groups)

                for entry in month_entries:
                    entry_item = QTreeWidgetItem(
                        [f"{entry.date}  {entry.display_title}"]
                    )
                    entry_item.setData(0, Qt.UserRole, entry.id)
                    preview = entry.body.strip().replace("\n", " ")[:60]
                    entry_item.setToolTip(
                        0,
                        entry.list_text + (f"\n{preview}..." if preview else ""),
                    )
                    month_item.addChild(entry_item)
                    if entry.id == previous_id:
                        selected_item = entry_item
                        expand_year = True
                        expand_month = True
                        self._expanded_groups.add(year)
                        self._expanded_groups.add(month)

                month_item.setExpanded(expand_month)
            year_item.setExpanded(expand_year)

        if selected_item is not None:
            self.tree_widget.setCurrentItem(selected_item)

    def _on_tree_item_expanded(self, item: QTreeWidgetItem) -> None:
        key = item.data(0, Qt.UserRole + 1)
        if key:
            self._expanded_groups.add(str(key))

    def _on_tree_item_collapsed(self, item: QTreeWidgetItem) -> None:
        key = item.data(0, Qt.UserRole + 1)
        if key:
            self._expanded_groups.discard(str(key))

    def _on_tree_selection_changed(self, current, _previous) -> None:
        if self._loading or current is None:
            return
        entry_id = current.data(0, Qt.UserRole)
        if not entry_id or entry_id == self._current_id:
            return
        if not self._confirm_discard():
            self._loading = True
            if self._current_id is None:
                self.tree_widget.setCurrentItem(None)
                self.list_widget.setCurrentItem(None)
            else:
                self._select_item(self._current_id)
            self._loading = False
            return
        self._load_entry(entry_id)
        self._loading = True
        self._select_list_only(entry_id)
        self._loading = False

    def _on_tree_double_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        if item is not None and item.data(0, Qt.UserRole):
            self.focus_editor()

    def _on_calendar_date_selected(self, date_str: str) -> None:
        matches = [
            e for e in self._visible_entries() if e.date == date_str
        ]
        if not matches:
            all_matches = sorted(
                (e for e in self._entries.values() if e.date == date_str),
                key=lambda e: e.created_at,
            )
            if not all_matches:
                self._set_status(
                    f"No entries on {date_str} (double-click date to create one)"
                )
                return
            if self.search_edit.text().strip():
                self.search_edit.clear()
            matches = all_matches

        target = matches[0]
        if target.id == self._current_id:
            return
        if not self._confirm_discard():
            current = self._current_entry()
            if current is not None:
                self.calendar.set_selected_date(current.date)
            return
        self._load_entry(target.id)
        self._select_item(target.id)
        self._set_status(f"Selected {target.list_text}")

    def _on_calendar_date_double_clicked(self, date_str: str) -> None:
        matches = [e for e in self._entries.values() if e.date == date_str]
        if matches:
            self._on_calendar_date_selected(date_str)
            self.focus_editor()
            return
        if not self._confirm_discard():
            return
        entry = DiaryEntry(date=date_str)
        self._entries[entry.id] = entry
        self._refresh_list()
        self._load_entry(entry.id)
        self._select_item(entry.id)
        self._mark_dirty()
        self.title_edit.setFocus()
        self._set_status(f"New entry: {date_str} (save it when you are done)")

    def _on_sort_changed(self) -> None:
        self.settings.setValue("sort", self.sort_combo.currentData())
        self._refresh_list()

    def _on_selection_changed(self, current, _previous) -> None:
        if self._loading or current is None:
            return
        entry_id = current.data(Qt.UserRole)
        if entry_id == self._current_id:
            return
        if not self._confirm_discard():
            self._loading = True
            if self._current_id is None:
                self.list_widget.setCurrentItem(None)
                self.tree_widget.setCurrentItem(None)
            else:
                self._select_item(self._current_id)
            self._loading = False
            return
        self._load_entry(entry_id)
        self._loading = True
        self._select_tree_only(entry_id)
        self._loading = False

    def _select_list_only(self, entry_id: str) -> None:
        for row in range(self.list_widget.count()):
            item = self.list_widget.item(row)
            if item.data(Qt.UserRole) == entry_id:
                self.list_widget.setCurrentItem(item)
                return

    def _select_tree_only(self, entry_id: str) -> None:
        for i in range(self.tree_widget.topLevelItemCount()):
            year_item = self.tree_widget.topLevelItem(i)
            for j in range(year_item.childCount()):
                month_item = year_item.child(j)
                for k in range(month_item.childCount()):
                    entry_item = month_item.child(k)
                    if entry_item.data(0, Qt.UserRole) == entry_id:
                        year_item.setExpanded(True)
                        month_item.setExpanded(True)
                        self.tree_widget.setCurrentItem(entry_item)
                        return

    def _select_item(self, entry_id: str | None) -> None:
        if not entry_id:
            return
        was_loading = self._loading
        self._loading = True
        try:
            self._select_list_only(entry_id)
            self._select_tree_only(entry_id)
        finally:
            self._loading = was_loading

    # ----------------------------------------------------------- entry logic

    def _open_initial_entry(self) -> None:
        last = getattr(self, "current_id_restore", "")
        if last and last in self._entries:
            self._load_entry(last)
            self._select_item(last)
        elif self.list_widget.count():
            self.list_widget.setCurrentRow(0)
        else:
            self.new_entry()

    def _snapshot_baseline(self, entry: DiaryEntry) -> None:
        """Record the on-disk state of the open entry, for discarding later."""
        self._baseline = entry.clone()
        self._saved_title = entry.title
        self._saved_body = entry.body
        self._saved_date = entry.date

    def _set_editor_text(self, text: str) -> None:
        """Replace the body without upsetting Qt's cursor bookkeeping."""
        input_method = QGuiApplication.inputMethod()
        if input_method is not None and input_method.isVisible():
            input_method.reset()
        self.editor.setPlainText(text)
        self.editor.moveCursor(QTextCursor.MoveOperation.Start)
        self._apply_body_line_height()

    def _evict_plaintext_body(self, entry_id: str | None) -> None:
        """Drop decrypted body from memory once the user leaves an entry."""
        if not entry_id:
            return
        prev = self._entries.get(entry_id)
        if prev is not None and prev.body_loaded:
            prev.cached_word_count = count_words(prev.body)
            prev.body = ""
            prev.body_loaded = False

    def _apply_auto_lock_setting(self) -> None:
        self._idle_lock_minutes = load_auto_lock_minutes(self.settings)
        if self._idle_lock_minutes <= 0:
            self._idle_lock_timer.stop()
            return
        self._idle_lock_timer.setInterval(self._idle_lock_minutes * 60 * 1000)
        if self.storage.is_encrypted and not self.storage.is_locked:
            self._idle_lock_timer.start()
        else:
            self._idle_lock_timer.stop()

    def _reset_idle_timer(self) -> None:
        if (
            self._idle_lock_minutes > 0
            and self.storage.is_encrypted
            and not self.storage.is_locked
        ):
            self._idle_lock_timer.start()
        else:
            self._idle_lock_timer.stop()

    def _warn_corrupt_entries(self) -> None:
        skipped = getattr(self.storage, "skipped_corrupt_ids", None) or []
        if skipped:
            msg = (
                f"{len(skipped)} entr{'y' if len(skipped) == 1 else 'ies'} could "
                "not be decrypted and may be corrupted or tampered with."
            )
            self._set_status(msg)
            QMessageBox.warning(self, "Data Integrity Warning", msg)

    def _load_entry(self, entry_id: str) -> None:
        summary = self._entries.get(entry_id)
        if summary is None:
            return
        previous_id = self._current_id
        if previous_id and previous_id != entry_id:
            self._evict_plaintext_body(previous_id)
        if not summary.body_loaded:
            try:
                loaded = self.storage.load_entry(entry_id)
            except NotEncryptedError:
                QMessageBox.warning(
                    self,
                    "Data Integrity Warning",
                    "This entry could not be decrypted. It may be corrupted or tampered with.",
                )
                return
            if loaded is not None:
                self._entries[entry_id] = loaded
                entry = loaded
            else:
                entry = summary
        else:
            entry = summary
        self._current_id = entry_id
        self._loading = True
        self.date_edit.setDate(str_to_qdate(entry.date))
        self.title_edit.setText(entry.title)
        self._set_editor_text(entry.body)
        self.calendar.set_selected_date(entry.date)
        self._loading = False
        self._snapshot_baseline(entry)
        self._dirty = False
        self.save_button.setVisible(False)
        self._update_footer()
        self.settings.setValue("current_entry", entry_id)
        self._reset_idle_timer()

    def _current_entry(self) -> DiaryEntry | None:
        return self._entries.get(self._current_id) if self._current_id else None

    def _on_date_edited(self) -> None:
        if self._loading:
            return
        entry = self._current_entry()
        if entry is None:
            return
        entry.date = qdate_to_str(self.date_edit.date())
        self.calendar.set_selected_date(entry.date)
        self._mark_dirty(refresh_list=True)

    def _on_title_edited(self) -> None:
        if self._loading:
            return
        entry = self._current_entry()
        if entry is None:
            return
        entry.title = self.title_edit.text()
        self._mark_dirty(refresh_list=True)

    def _on_body_changed(self) -> None:
        if self._applying_line_height:
            return
        if not self._composing():
            self._line_height_timer.start()
        if self._loading:
            return
        entry = self._current_entry()
        if entry is None:
            return
        entry.body = self.editor.toPlainText()
        entry.body_loaded = True
        self._mark_dirty(refresh_list=False, update_footer=False)
        self._word_count_timer.start()
        self._reset_idle_timer()

    @staticmethod
    def _composing() -> bool:
        input_method = QGuiApplication.inputMethod()
        return input_method is not None and input_method.isVisible()

    def _apply_body_line_height(self) -> None:
        if self._applying_line_height:
            return
        self._applying_line_height = True
        try:
            apply_line_height(
                self.editor, body_style().line_height_px(WRITING_FONT_SIZE)
            )
        finally:
            self._applying_line_height = False

    def _mark_dirty(
        self, refresh_list: bool = False, update_footer: bool = True
    ) -> None:
        entry = self._current_entry()
        if entry is None:
            return
        changed = (
            entry.title != self._saved_title
            or entry.body != self._saved_body
            or entry.date != self._saved_date
        )
        self._dirty = changed
        self.save_button.setVisible(changed)
        if changed and refresh_list:
            self._update_current_row()
            self._queue_refresh()
        if update_footer:
            self._update_footer()

    def _update_current_row(self) -> None:
        entry = self._current_entry()
        if entry is None:
            return
        item = self.list_widget.currentItem()
        if item is not None and item.data(Qt.UserRole) == entry.id:
            item.setText(entry.list_text)
        tree_item = self.tree_widget.currentItem()
        if tree_item is not None and tree_item.data(0, Qt.UserRole) == entry.id:
            tree_item.setText(0, f"{entry.date}  {entry.display_title}")

    def _queue_refresh(self) -> None:
        self._refresh_queued = True
        self._list_refresh_timer.start()

    def _run_queued_refresh(self) -> None:
        self._refresh_queued = False
        self._refresh_list()
    def save_current(self) -> bool:
        entry = self._current_entry()
        if entry is None:
            return False
        if entry.is_empty() and self.storage.get(entry.id) is None:
            # Nothing to keep: an entry with no title and no text that was
            # never written to disk is discarded rather than stored.
            self._drop_unsaved_entry(entry.id)
            self._set_status("Discarded an empty entry")
            return False
        date_changed = entry.date != self._saved_date
        entry.updated_at = now_iso()
        entry.cached_word_count = count_words(entry.body)
        self.storage.save(entry)
        self._snapshot_baseline(entry)
        self._dirty = False
        self.save_button.setVisible(False)
        if date_changed:
            self._refresh_list()
            self._select_item(entry.id)
        else:
            self._update_current_row()
            self._hidden_view_dirty = True
        self._update_footer()
        self._set_status(
            f'Saved "{entry.display_title}" '
            f"({format_number(entry.word_count)} words)"
        )
        return True

    def new_entry(self) -> None:
        if not self._confirm_discard():
            return
        entry = DiaryEntry(date=today_str())
        self._entries[entry.id] = entry
        self._refresh_list()
        self._load_entry(entry.id)
        self._select_item(entry.id)
        self._mark_dirty()
        self.title_edit.setFocus()
        self._set_status(f"New entry: {entry.date} (save it when you are done)")

    def delete_current(self) -> None:
        entry = self._current_entry()
        if entry is None:
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle("Delete Entry")
        confirm.setIcon(QMessageBox.Question)
        confirm.setText(f'Delete "{entry.list_text}"?')
        confirm.setInformativeText(
            "The deletion will sync to your other devices and cannot be undone."
        )
        confirm.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        confirm.setDefaultButton(QMessageBox.Cancel)
        if confirm.exec() != QMessageBox.Yes:
            return

        self.storage.delete(entry.id)
        self._entries.pop(entry.id, None)
        self._current_id = None
        self._refresh_list()
        if self.list_widget.count():
            self.list_widget.setCurrentRow(0)
        else:
            self._clear_editor()
        self._set_status(f'Deleted "{entry.display_title}"')

    def random_entry(self) -> None:
        candidates = [
            e for e in self._visible_entries() if e.id != self._current_id
        ] or self._visible_entries()
        if not candidates:
            QMessageBox.information(
                self, "Random Entry", "There are no entries to choose from."
            )
            return
        entry = random.choice(candidates)
        if not self._confirm_discard():
            return
        self._refresh_list()
        self._load_entry(entry.id)
        self._select_item(entry.id)
        self._set_status(f"Random entry: {entry.list_text}")

    def _clear_editor(self) -> None:
        self._current_id = None
        self._loading = True
        self.title_edit.clear()
        self.editor.clear()
        self.date_edit.setDate(str_to_qdate(today_str()))
        self._loading = False
        self._baseline = None
        self._saved_title = ""
        self._saved_body = ""
        self._saved_date = today_str()
        self._dirty = False
        self.save_button.setVisible(False)
        self._update_footer()

    def _discard_if_blank(self) -> None:
        """Drop a never-saved empty entry so the list stays meaningful."""
        entry = self._current_entry()
        if entry is None or not entry.is_empty():
            return
        if self.storage.get(entry.id) is not None:
            return
        self._drop_unsaved_entry(entry.id)

    def _confirm_discard(self) -> bool:
        if self._current_entry() is None:
            return True
        if not self._dirty:
            self._discard_if_blank()
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Unsaved Changes")
        box.setIcon(QMessageBox.Warning)
        entry = self._current_entry()
        box.setText(f'"{entry.list_text}" has unsaved changes.')
        box.setStandardButtons(
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
        )
        box.setDefaultButton(QMessageBox.Save)
        choice = box.exec()
        if choice == QMessageBox.Save:
            if self.save_current():
                return True
            # An entry with no title and no text cannot be saved; dropping it
            # still resolves the prompt, so let the caller carry on.
            return self._current_entry() is None
        if choice == QMessageBox.Discard:
            self._revert_unsaved()
            return True
        return False

    def _revert_unsaved(self) -> None:
        """Throw away in-memory edits so the entry matches what is on disk.

        The edit handlers write each keystroke straight into the shared
        ``self._entries`` object, so without this an abandoned edit would still
        be there the next time the entry is opened.
        """
        entry_id = self._current_id
        if entry_id is None:
            return
        # Nothing was ever written to disk, so there is no earlier state to
        # return to: the entry only ever existed in this session.
        if self.storage.get(entry_id) is None:
            self._drop_unsaved_entry(entry_id)
            return
        baseline = self._baseline
        if baseline is not None:
            self._entries[entry_id] = baseline.clone()
        self._load_entry(entry_id)

    def _drop_unsaved_entry(self, entry_id: str) -> None:
        """Remove a session-only entry and move the selection somewhere valid."""
        self._entries.pop(entry_id, None)
        self._current_id = None
        self._baseline = None
        self._dirty = False
        self._saved_title = ""
        self._saved_body = ""
        self._refresh_list()
        if self.list_widget.count():
            self.list_widget.setCurrentRow(0)
        else:
            self._clear_editor()

    # ------------------------------------------------------------------ ui

    def _update_word_count(self) -> None:
        words = count_words(self.editor.toPlainText())
        self.word_count_label.setText(f"Words: {format_number(words)}")

    def _update_footer(self) -> None:
        self._update_word_count()
        has_entry = self._current_entry() is not None
        self.save_btn.setEnabled(has_entry)
        self.delete_btn.setEnabled(has_entry)
        self.title_edit.setEnabled(has_entry)
        self.editor.setEnabled(True)
        self.save_button.setVisible(self._dirty)

    def focus_editor(self) -> None:
        self.editor.setFocus()

    def _set_status(self, message: str) -> None:
        self.status_right.setText(message)

    # ------------------------------------------------------------- security

    def open_security_dialog(self) -> None:
        """Set, change or remove the encryption password."""
        info = self.storage.encryption
        box = QMessageBox(self)
        box.setWindowTitle("Encryption")
        box.setIcon(QMessageBox.Information)
        box.setText("Diary Encryption")
        box.setInformativeText(f"Status: {info.summary}")
        # Label -> handler. Keeping them in one dict means a button can never
        # read "Remove Password" while the dispatch below tests for
        # "Remove Password...", which silently did nothing when clicked.
        if info.enabled:
            choices = {
                "Change Password...": self._change_password,
                "Remove Password": self._remove_password,
            }
        else:
            choices = {"Set Password...": self._set_password}
        buttons = {}
        for label in choices:
            buttons[box.addButton(label, QMessageBox.ActionRole)] = label
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.setDefaultButton(list(buttons)[0])
        box.exec()
        handler = choices.get(buttons.get(box.clickedButton()))
        if handler is not None:
            handler()

    def _set_password(self) -> None:
        if not self._confirm_discard():
            return
        if self._dirty and not self.save_current():
            return
        _current, password = run_password_dialog(self, MODE_SET)
        if password is None:
            return
        try:
            self.storage.set_password(password)
        except PasswordTooShortError as exc:
            QMessageBox.warning(self, "Encryption", str(exc))
            return
        self._reload_after_encryption_change()
        self._set_status("Encryption enabled")
        self._show_encryption_info()

    def _change_password(self) -> None:
        old, new = run_password_dialog(self, MODE_CHANGE)
        if new is None or old is None:
            return
        try:
            self.storage.change_password(old, new)
        except WrongPasswordError:
            QMessageBox.warning(
                self, "Encryption", "The current password is incorrect."
            )
            return
        except PasswordTooShortError as exc:
            QMessageBox.warning(self, "Encryption", str(exc))
            return
        self._set_status("Password changed")

    def _remove_password(self) -> None:
        password, _new = run_password_dialog(self, MODE_REMOVE)
        if password is None:
            return
        try:
            self.storage.remove_password(password)
        except WrongPasswordError:
            QMessageBox.warning(self, "Encryption", "The password is incorrect.")
            return
        self._reload_after_encryption_change()
        self._set_status("Encryption removed, entries are plain text again")

    def _auto_lock_if_encrypted(self) -> None:
        if self._syncing or not self.storage.is_encrypted or self.storage.is_locked:
            return
        self._lock_now(prompt_unlock=False)

    def _lock_now(self, prompt_unlock: bool = True) -> None:
        if not self.storage.is_encrypted:
            return
        if self._dirty:
            self.save_current()
        self._idle_lock_timer.stop()
        self.storage.lock()
        self._entries.clear()
        self._clear_editor()
        self._refresh_list()
        if hasattr(self, "action_lock_now"):
            self.action_lock_now.setEnabled(False)
        gc.collect()
        self._set_status("Diary locked")
        if prompt_unlock and unlock_storage(self.storage, self):
            self._reload_after_encryption_change()
            self._reset_idle_timer()

    def _reload_after_encryption_change(self) -> None:
        self._entries = self.storage.load_summaries()
        self._refresh_list()
        if self._current_id in self._entries:
            self._load_entry(self._current_id)
            self._select_item(self._current_id)
        if hasattr(self, "action_lock_now"):
            self.action_lock_now.setEnabled(
                self.storage.is_encrypted and not self.storage.is_locked
            )
        self._warn_corrupt_entries()
        self._reset_idle_timer()

    def _show_encryption_info(self) -> None:
        QMessageBox.information(
            self,
            "Encryption",
            f"Status: {self.storage.encryption.summary}\n\n"
            "Titles and entry text are encrypted with a key derived from your "
            "password. The key is held in memory only, so MyDiary asks for the "
            "password each time it starts.",
        )

    # -------------------------------------------------------------- analysis

    def open_analysis(self) -> None:
        if self._dirty:
            self.save_current()
        if self._analysis is not None:
            self._analysis.raise_()
            self._analysis.activateWindow()
            self._analysis.refresh()
            return
        self._analysis = AnalysisWindow(self, lambda: list(self._entries.values()))
        self._analysis.setAttribute(Qt.WA_DeleteOnClose, True)
        self._analysis.destroyed.connect(self._on_analysis_closed)
        self._analysis.show()

    def _on_analysis_closed(self) -> None:
        self._analysis = None
        gc.collect()

    # ---------------------------------------------------------------- export

    def open_export_dialog(self) -> None:
        """Export the diary, resolving any unsaved edit explicitly first.

        Saving is offered rather than assumed: the export reads the entries as
        they are in memory, and a writer who meant to leave a sentence unsaved
        should not have it written to disk just because they wanted a PDF.
        """
        if self._dirty:
            entry = self._current_entry()
            box = QMessageBox(self)
            box.setWindowTitle("Unsaved Changes")
            box.setIcon(QMessageBox.Warning)
            box.setText(f'"{entry.list_text}" has unsaved changes.')
            box.setInformativeText(
                "Save it before exporting? The export uses the entries as "
                "they are now."
            )
            box.setStandardButtons(
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
            )
            box.setDefaultButton(QMessageBox.Save)
            choice = box.exec()
            if choice == QMessageBox.Cancel:
                return
            if choice == QMessageBox.Save:
                if not self.save_current() and self._dirty:
                    return
            elif choice == QMessageBox.Discard:
                self._revert_unsaved()

        visible_ids = {entry.id for entry in self._visible_entries()}
        dirty_snapshot = None
        current_entry = self._current_entry()
        if current_entry is not None and current_entry.body_loaded and self._dirty:
            dirty_snapshot = current_entry.clone()

        def _load_one(entry_id: str):
            if dirty_snapshot is not None and entry_id == dirty_snapshot.id:
                return dirty_snapshot
            return self.storage.load_entry(entry_id)

        dialog = ExportDialog(
            self,
            self._entries,
            visible_ids,
            encrypted=self.storage.is_encrypted,
            settings=self.settings,
            entry_loader=_load_one,
        )
        dialog.exec()
        if dialog.result is not None:
            self._set_status(
                f"Exported {format_number(dialog.result.entries)} entries to "
                f"{dialog.result.path}"
            )

    # -------------------------------------------------------------- settings

    def open_settings_dialog(self) -> None:
        """Edit appearance, auto-lock, Drive settings, Export, and text styles."""
        if run_settings_dialog(
            self,
            self.settings,
            on_drive_settings=self.open_sync_dialog,
            on_export=self.open_export_dialog,
        ):
            self.apply_text_styles()
            self._apply_auto_lock_setting()
            self.calendar.grid.update()

    def apply_text_styles(self) -> None:
        """Push the current styles onto the title field and the body editor.

        Called at startup and again after Settings is accepted. The fonts go
        through apply_role_fonts() so they follow the same rules as everything
        else, and the line height is re-applied per block because new text and
        cleared text both drop it.
        """
        apply_role_fonts(self)
        self._apply_body_line_height()
        self.editor.viewport().update()

    # ------------------------------------------------------------------ sync

    def open_sync_dialog(self) -> None:
        dialog = SyncDialog(self, self.storage)
        dialog.exec()
        self._set_status(dialog.status_message or self.status_right.text())

    def start_transfer(self, direction: str) -> None:
        """Run an upload or a download, whichever the user asked for.

        Neither direction is inferred, and neither is skipped because the other
        side looks newer. Downloading replaces the local database, so the user
        is asked to confirm it first.
        """
        if self._syncing:
            return
        if direction not in ("upload", "download"):
            return
        verb = "Upload" if direction == "upload" else "Download"
        if not self._confirm_discard():
            return
        if direction == "download" and not self._confirm_download():
            return
        if self._dirty and not self.save_current():
            return
        self._syncing = True
        self._set_transfer_enabled(False)
        self._set_status(f"{verb}ing to Google Drive...")

        self._sync_thread = SyncThread(
            self.storage, direction, self, auto_connect=True
        )
        self._sync_thread.progress.connect(self._set_status)
        self._sync_thread.finished_ok.connect(self._on_sync_done)
        self._sync_thread.failed.connect(self._on_sync_failed)
        self._sync_thread.finished.connect(self._on_sync_thread_done)
        self._sync_thread.start()

    def _confirm_download(self) -> bool:
        """Ask before the local diary is replaced by the cloud copy."""
        answer = QMessageBox.question(
            self,
            "Replace the database on this device?",
            "Download replaces the diary on this computer with the copy in "
            "Google Drive.\n\n"
            "The copy that is here now is not kept, so anything that is only "
            "here is lost.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return answer == QMessageBox.Yes

    def _set_transfer_enabled(self, enabled: bool) -> None:
        for widget in (
            self.action_upload,
            self.action_download,
            self.action_new,
            self.action_security,
            self.action_settings,
            self.save_btn,
            self.delete_btn,
            self.date_edit,
            self.title_edit,
            self.tree_widget,
            self.list_widget,
            self.calendar,
        ):
            widget.setEnabled(enabled)
        self.action_lock_now.setEnabled(
            enabled and self.storage.is_encrypted and not self.storage.is_locked
        )
        self.editor.setReadOnly(not enabled)

    def _on_sync_done(self, report) -> None:
        # The database file itself has been replaced by the cloud copy, so
        # everything held in the window is re-read rather than patched. That is
        # the whole point of the download: the entries it brought are on screen
        # straight away, with no restart.
        opened = self._open_downloaded_diary(report)
        current = self._current_id
        self._entries = self.storage.load_summaries()
        self._refresh_list()
        if current and current in self._entries:
            self._load_entry(current)
            self._select_item(current)
        elif current:
            self._clear_editor()
        self._warn_corrupt_entries()
        if not opened:
            self._set_status(
                f"{report.summary()} - the diary stays locked until its password "
                "is entered"
            )
            self.status_left.setText(f"Database: {self.storage.db_path}")
            QMessageBox.warning(
                self,
                "Diary Locked",
                "The downloaded diary is protected by a password that was not "
                "given, so there is nothing to show.\n\n"
                "Press Download again, or close and reopen MyDiary, and you "
                "will be asked for it.",
            )
            return
        self._set_status(report.summary())
        self.status_left.setText(f"Database: {self.storage.db_path}")
        details = report.details()
        if details:
            # Failures need saying out loud rather than left in the status bar.
            box = QMessageBox(self)
            box.setIcon(
                QMessageBox.Warning if report.errors else QMessageBox.Information
            )
            box.setWindowTitle("Sync Details")
            box.setText(report.summary())
            box.setInformativeText(details)
            box.exec()

    def _open_downloaded_diary(self, report) -> bool:
        """Ask for the password when a download left the diary locked.

        The password lives in the database, so the file that arrives carries its
        own. Downloading the same diary back keeps the key this session already
        unlocked and nothing is asked; a diary from another device with a
        different password has to be unlocked here, or the entries would come
        back unreadable and the window would look empty.
        """
        if not report.downloaded or not self.storage.is_locked:
            return True
        return unlock_storage(self.storage, self)

    def _on_sync_failed(self, message: str) -> None:
        self._set_status("Sync failed")
        QMessageBox.warning(self, "Sync Failed", message)

    def _on_sync_thread_done(self) -> None:
        self._syncing = False
        self._set_transfer_enabled(True)
        if self._sync_thread:
            self._sync_thread.deleteLater()
            self._sync_thread = None

    # ------------------------------------------------------------ life cycle

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._sync_thread and self._sync_thread.isRunning():
            if not self._sync_thread.wait(3000):
                QMessageBox.information(
                    self,
                    "Sync in Progress",
                    "Please wait for the Google Drive transfer to finish before closing.",
                )
                event.ignore()
                return
        if not self._confirm_discard():
            event.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter", self.splitter.saveState())
        self._save_sidebar_width()
        self.settings.setValue("current_entry", self._current_id or "")
        # Flush now: a crash or a hard kill right after closing would otherwise
        # lose the layout the user just arranged.
        self.settings.sync()
        event.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._update_footer)


def _button(text: str, slot, flat: bool = False):
    from PySide6.QtWidgets import QPushButton

    button = QPushButton(text)
    button.clicked.connect(slot)
    if flat:
        button.setProperty("flat", "true")
    return button


__all__ = ["MainWindow", "DiaryCalendarWidget", "VIEW_TREE", "VIEW_LIST", "THEME_LIGHT", "THEME_DARK", "DARK_STYLE_SHEET", "load_theme", "save_theme", "current_theme"]