"""เปิดแอปจริงใน LOADMAN_HOME ชั่วคราว แล้วถ่ายภาพทุกหน้าต่างเก็บเป็น PNG ไว้ตรวจหน้าตา
ใช้: python tests/ui_shots.py <โฟลเดอร์ผลลัพธ์>"""
import os
import sys
import tempfile
import threading
import time

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "shots")
os.makedirs(OUT, exist_ok=True)
os.environ["LOADMAN_HOME"] = tempfile.mkdtemp(prefix="lm-home-")
DL = tempfile.mkdtemp(prefix="lm-dl-")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import tests.test_engine as te  # noqa: E402
from app.engine import RateLimiter  # noqa: E402
from app.ui import style  # noqa: E402

te.DATA["/movie.mp4"] = os.urandom(40 * 1024 * 1024)
te.THROTTLE["/movie.mp4"] = 600 * 1024
te.DATA["/setup.exe"] = os.urandom(2 * 1024 * 1024)
srv = te.Srv(("127.0.0.1", 0), te.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setFont(style.app_font())
app.setStyleSheet(style.QSS)
style.apply_palette(app)
app.setWindowIcon(QIcon(style.asset("loadman.ico")))

from app.main import Controller  # noqa: E402
from app.ui.dialogs import (CountdownDialog, FileInfoDialog, ScheduleDialog,  # noqa: E402
                            SettingsDialog)

ctl = Controller(app, start_hidden=True)
ctl.settings.data["base_dir"] = DL
m = ctl.manager
m.limiter = RateLimiter(0)


def shot(w, name):
    w.grab().save(os.path.join(OUT, name + ".png"))
    print("saved", name)


steps = []


def step(delay):
    def deco(fn):
        steps.append((delay, fn))
        return fn
    return deco


@step(200)
def s1():
    ctl.show_main()
    ctl._fi = FileInfoDialog(ctl, BASE + "/movie.mp4")
    ctl._fi.show()


@step(1500)
def s2():
    shot(ctl._fi, "1-file-info")
    ctl._fi._add(True)
    done_id = m.add_http(BASE + "/setup.exe", os.path.join(DL, "Programs", "setup.exe"),
                         2 * 1024 * 1024, True)
    ctl._ids = sorted(m.items)
    ctl._done_id = done_id


@step(3000)
def s3():
    ctl.show_progress(ctl._ids[0])


@step(2500)
def s4():
    shot(ctl.progress[ctl._ids[0]], "2-progress")
    shot(ctl.main, "3-main")
    s = SettingsDialog(ctl)
    s.show()
    shot(s, "4-settings")
    s.close()
    sc = ScheduleDialog(ctl)
    sc.show()
    shot(sc, "5-schedule")
    sc.close()
    cd = CountdownDialog("shutdown")
    cd.show()
    shot(cd, "6-countdown")
    cd.reject()
    menu = ctl.tray.contextMenu()
    ctl._sync_menu()
    menu.popup(ctl.main.geometry().center())


@step(600)
def s5():
    shot(ctl.tray.contextMenu(), "7-tray-menu")
    ctl.tray.contextMenu().hide()
    m.pause(ctl._ids[0])
    w = ctl.progress.get(ctl._done_id)
    ctl.show_progress(ctl._done_id)


@step(800)
def s6():
    shot(ctl.progress[ctl._done_id], "8-done")
    ctl.quit()


t = 0
for d, fn in steps:
    t += d
    QTimer.singleShot(t, fn)
QTimer.singleShot(t + 5000, app.quit)
app.exec()
