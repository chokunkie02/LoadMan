"""สี ฟอนต์ ไอคอน Segoe Fluent และ stylesheet ของทั้งแอป"""
import ctypes
import os
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

ACCENT = "#1F8A65"      # เขียวมินต์เข้ม (จากโลโก้)
ACCENT_SOFT = "#E3F4EC"
NAVY = "#1F3B57"
TEXT = "#1B1B1B"
MUTED = "#6B7280"
LINE = "#E6E8EB"

G = {  # glyph ของ Segoe Fluent Icons
    "add": "\uE710", "history": "\uE81C", "window": "\uE8A7", "play": "\uE768",
    "pause": "\uE769", "clock": "\uE823", "speed": "\uEC4A", "folder": "\uE8B7",
    "sync": "\uE895", "settings": "\uE713", "link": "\uE71B", "power": "\uE7E8",
    "delete": "\uE74D", "download": "\uE896", "check": "\uE73E", "video": "\uE714",
    "music": "\uE8D6", "zip": "\uF012", "app": "\uE7AC", "doc": "\uE8A5", "other": "\uE7C3",
    "all": "\uE8FD", "done": "\uE930", "openfile": "\uE8E5", "copy": "\uE8C8",
    "magnet": "\uE7C1", "stop": "\uE71A",
}
CAT_GLYPH = {"Video": "video", "Music": "music", "Compressed": "zip", "Programs": "app",
             "Documents": "doc", "Other": "other"}


def asset(name):
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(__file__), "..", ".."))
    return os.path.join(base, "assets", name)


def glyph(name, color=TEXT, size=16):
    """วาด glyph เป็น QIcon หลายขนาด ให้คมทุกสเกลจอ"""
    icon = QIcon()
    for scale in (1, 1.25, 1.5, 2):
        px = round(size * scale)
        pm = QPixmap(px, px)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.TextAntialiasing)
        f = QFont("Segoe Fluent Icons")
        f.setPixelSize(round(px * 0.85))
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(QRectF(0, 0, px, px), Qt.AlignCenter, G.get(name, name))
        p.end()
        icon.addPixmap(pm)
    return icon


def app_font():
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Leelawadee UI"])
    f.setPointSizeF(9.5)
    return f


def apply_palette(app):
    """ให้ checkbox, radio, การเลือก ใช้สีเขียวของแอปแทนสีระบบ"""
    from PySide6.QtGui import QPalette
    pal = app.palette()
    for role in (QPalette.Highlight, QPalette.Accent):
        pal.setColor(role, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(pal)


def round_corners(widget):
    """ให้ Windows 11 วาดมุมมนและเงาให้หน้าต่าง/เมนู"""
    try:
        pref = ctypes.c_int(3)  # DWMWCP_ROUNDSMALL
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(widget.winId()), 33, ctypes.byref(pref), 4)
    except Exception:  # noqa: BLE001
        pass


def fmt_size(n):
    if n is None or n < 0:
        return "—"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def fmt_speed(n):
    return f"{fmt_size(n)}/s" if n and n > 0 else ""


def fmt_eta(sec):
    if sec is None or sec < 0:
        return ""
    sec = int(sec)
    if sec >= 3600:
        return f"{sec // 3600} ชม. {sec % 3600 // 60} นาที"
    if sec >= 60:
        return f"{sec // 60} นาที {sec % 60} วิ"
    return f"{sec} วิ"


STATUS_TH = {"queued": "รอคิว", "downloading": "กำลังโหลด", "paused": "หยุดอยู่",
             "done": "เสร็จแล้ว", "error": "ผิดพลาด"}

QSS = f"""
* {{ color: {TEXT}; }}
QMainWindow, QDialog {{ background: #FFFFFF; }}
QMenu {{ background: #FFFFFF; border: 1px solid #E3E3E3; padding: 4px; }}
QMenu::item {{ padding: 6px 28px 6px 10px; border-radius: 4px; margin: 1px 0; }}
QMenu::item:selected {{ background: #F0F2F4; }}
QMenu::item:disabled {{ color: #A0A0A0; }}
QMenu::separator {{ height: 1px; background: #ECECEC; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::right-arrow {{ width: 10px; height: 10px; right: 10px; }}
QToolBar {{ background: #FAFBFC; border: none; border-bottom: 1px solid {LINE}; padding: 6px 8px; spacing: 4px; }}
QToolButton {{ padding: 5px 9px; border-radius: 6px; }}
QToolButton:hover {{ background: #EEF1F4; }}
QToolButton:pressed {{ background: #E3E7EB; }}
QListWidget#side {{ background: #FAFBFC; border: none; border-right: 1px solid {LINE}; padding: 6px; outline: 0; }}
QListWidget#side::item {{ padding: 4px 8px; border-radius: 6px; margin: 1px 0; }}
QListWidget#side::item:selected {{ background: {ACCENT_SOFT}; color: {ACCENT}; }}
QListWidget#side::item:hover:!selected {{ background: #F0F2F4; }}
QTreeWidget {{ border: none; outline: 0; }}
QTreeWidget::item {{ padding: 5px 2px; }}
QTreeWidget::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
QHeaderView::section {{ background: #FFFFFF; border: none; border-bottom: 1px solid {LINE};
    padding: 6px 6px; color: {MUTED}; }}
QPushButton {{ padding: 6px 16px; border: 1px solid #D6D9DD; border-radius: 6px; background: #FFFFFF; }}
QPushButton:hover {{ background: #F5F6F7; }}
QPushButton:disabled {{ color: #A0A0A0; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: #FFFFFF; font-weight: 600; }}
QPushButton#primary:hover {{ background: #197556; }}
QLineEdit, QPlainTextEdit {{ padding: 5px 7px; border: 1px solid #D6D9DD;
    border-radius: 6px; background: #FFFFFF; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QProgressBar {{ border: none; background: #ECEFF1; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#title {{ font-size: 12pt; font-weight: 600; }}
QStatusBar {{ background: #FAFBFC; border-top: 1px solid {LINE}; color: {MUTED}; }}
"""
