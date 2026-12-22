"""ภาพกล่องวิดีโอ (ถามคลิปเดียว/ทั้ง playlist → รายการให้ติ๊ก) และกล่องทอร์เรนต์"""
import os
import sys
import tempfile

OUT = os.path.abspath(sys.argv[1])
os.environ["LOADMAN_HOME"] = tempfile.mkdtemp(prefix="lm-home-")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui import style  # noqa: E402

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setFont(style.app_font())
app.setStyleSheet(style.QSS)
style.apply_palette(app)
app.setWindowIcon(QIcon(style.asset("loadman.ico")))
from app.main import Controller  # noqa: E402
from app.ui.dialogs import TorrentDialog, VideoDialog  # noqa: E402

ctl = Controller(app, start_hidden=True)
URL = sys.argv[2]
v = VideoDialog(ctl, URL)
v.show()
t = TorrentDialog(ctl, "magnet:?xt=urn:btih:0&dn=debian-13.8.0-amd64-netinst.iso",
                  "debian-13.8.0-amd64-netinst.iso", -1)
t.show()


def a():
    v.grab().save(os.path.join(OUT, "9-video-ask.png"))
    t.grab().save(os.path.join(OUT, "11-torrent.png"))
    v._load(True)


def b():
    v.grab().save(os.path.join(OUT, "10-playlist.png"))
    ctl.quit()


QTimer.singleShot(800, a)
QTimer.singleShot(15000, b)
app.exec()
