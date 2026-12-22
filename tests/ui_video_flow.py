"""กดเริ่มโหลดวิดีโอจากกล่องวิดีโอ → หน้าต่างความคืบหน้าต้องเด้ง; ถ่ายภาพระหว่างโหลดและตอนจบ
ใช้: python tests/ui_video_flow.py <โฟลเดอร์ภาพ> <ลิงก์> <mp3|mp4> <ชื่อไฟล์ภาพ>"""
import os
import sys
import tempfile

OUT, URL, FMT, TAG = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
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

ctl = Controller(app, start_hidden=True)
ctl.settings.data["base_dir"] = tempfile.mkdtemp(prefix="lm-dl-")
d = ctl.open_video(URL)
shots = [0]


def try_start():
    if not d.go.isEnabled():
        return QTimer.singleShot(300, try_start)
    d.choose(FMT, int(os.environ.get("LM_HEIGHT", "0")))
    d._start()
    print("progress windows:", list(ctl.progress))
    QTimer.singleShot(1500, watch)


def watch():
    if not ctl.progress:
        print("ไม่มีหน้าต่างความคืบหน้า")
        return ctl.quit()
    w = next(iter(ctl.progress.values()))
    it = w._it()
    if shots[0] == 0:
        w.grab().save(os.path.join(OUT, f"{TAG}-during.png"))
        shots[0] = 1
    if it.status in ("done", "error"):
        w.grab().save(os.path.join(OUT, f"{TAG}-end.png"))
        print("status:", it.status, "|", it.error, "|", it.path)
        return ctl.quit()
    QTimer.singleShot(500, watch)


QTimer.singleShot(500, try_start)
QTimer.singleShot(180000, ctl.quit)
app.exec()
