"""จำลองเว็บฝากไฟล์ที่ตอบช้า (0.8 วิต่อสาย, 3 MB/s ต่อสาย):
- เปิดกล่องข้อมูลไฟล์ รอ 2 วิเหมือนคนอ่าน → ต้องโหลดล่วงหน้าไปแล้ว
- กดเริ่มโหลด → หน้าต่างความคืบหน้าต้องมีข้อมูลทันที (ไม่ค้างที่ "กำลังเชื่อมต่อ")
- เก็บค่าที่หน้าต่างแสดงทุก 100 ms ดูว่าขยับต่อเนื่อง
ใช้: python tests/ui_smooth.py <โฟลเดอร์ภาพ>"""
import os
import sys
import tempfile
import threading
import time

OUT = os.path.abspath(sys.argv[1])
os.environ["LOADMAN_HOME"] = tempfile.mkdtemp(prefix="lm-home-")
os.environ["LOADMAN_PORT"] = "47823"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import tests.test_engine as te  # noqa: E402
from app.ui import style  # noqa: E402

te.DATA["/host.rar"] = os.urandom(150 * 1024 * 1024)
te.THROTTLE["/host.rar"] = 3 * 1024 * 1024
orig_get = te.Handler.do_GET


def slow_get(self):
    time.sleep(0.8)                      # เว็บฝากไฟล์ตอบสายใหม่ช้า
    orig_get(self)


te.Handler.do_GET = slow_get
srv = te.Srv(("127.0.0.1", 0), te.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/host.rar"

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setFont(style.app_font())
app.setStyleSheet(style.QSS)
style.apply_palette(app)
app.setWindowIcon(QIcon(style.asset("loadman.ico")))
from app.main import Controller  # noqa: E402

ctl = Controller(app, start_hidden=True)
ctl.settings.data["base_dir"] = tempfile.mkdtemp(prefix="lm-dl-")
t0 = time.monotonic()
d = ctl._file_dialog(URL, {}, "")
samples = []


def click():
    d.grab().save(os.path.join(OUT, "s1-dialog-prestart.png"))
    print(f"ก่อนกดเริ่ม (เปิดกล่องมา {time.monotonic() - t0:.1f}s): {d.size.text()}")
    d._add(True)
    QTimer.singleShot(100, sample)


def sample():
    w = next(iter(ctl.progress.values()))
    samples.append((w.vals["status"].text(), w.vals["done"].text(), w.bar.value(),
                    w.vals["speed"].text()))
    if len(samples) == 1:
        print("หน้าต่างความคืบหน้าทันทีหลังกด:", samples[0])
    if len(samples) < 40:
        return QTimer.singleShot(100, sample)
    w.grab().save(os.path.join(OUT, "s2-progress.png"))
    bars = [s[2] for s in samples]
    steps = sum(1 for a, b in zip(bars, bars[1:]) if b > a)
    stuck = sum(1 for s in samples if s[0] == "กำลังเชื่อมต่อ…")
    speeds = sorted({s[3] for s in samples})
    print(f"4 วิหลังกด: แถบขยับ {steps}/39 ครั้ง, ค้าง 'กำลังเชื่อมต่อ' {stuck} ครั้ง, "
          f"ความเร็วที่เห็น {speeds[:3]}…{speeds[-2:]}")
    print("ท่อนตอนนี้:", len(w._it().job.seg_view()))
    ctl.manager.pause_all()
    ctl.quit()


QTimer.singleShot(2000, click)
QTimer.singleShot(60000, ctl.quit)
app.exec()
