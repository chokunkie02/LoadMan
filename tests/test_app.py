"""เทสต์ส่วนแอป: เซิร์ฟเวอร์ extension, ตั้งเวลา, หลังคิวหมด, ปุ่มลัดทั้งเครื่อง, ประวัติ, จำกัดความเร็ว"""
import ctypes
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

os.environ["LOADMAN_HOME"] = tempfile.mkdtemp(prefix="lm-home-")
os.environ["LOADMAN_DRYRUN"] = "1"
os.environ["LOADMAN_PORT"] = "47822"   # ไม่ชนกับ LoadMan ตัวจริงที่อาจเปิดอยู่
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import tests.test_engine as te  # noqa: E402
from app import main as appmain  # noqa: E402
from app import server  # noqa: E402
from app.manager import Manager  # noqa: E402
from app.store import HOME, History, Settings  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)


def pump(sec):
    loop = QEventLoop()
    QTimer.singleShot(int(sec * 1000), loop.quit)
    loop.exec()


def call(path, headers, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{server.PORT}{path}", headers=headers,
                                 data=json.dumps(body).encode() if body else None)
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        te.DATA["/f.bin"] = os.urandom(4 * 1024 * 1024)
        te.THROTTLE["/f.bin"] = 512 * 1024
        cls.srv = te.Srv(("127.0.0.1", 0), te.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.ctl = appmain.Controller(app, start_hidden=True)
        cls.ctl.settings.data["base_dir"] = tempfile.mkdtemp(prefix="lm-dl-")
        cls.got = []
        cls.ctl.bridge.download.disconnect()
        cls.ctl.bridge.download.connect(cls.got.append)

    @classmethod
    def tearDownClass(cls):
        cls.ctl.quit()
        cls.srv.shutdown()

    # ----- เซิร์ฟเวอร์ -----
    def test_server_rules(self):
        ok = {"X-LoadMan": "1"}
        self.assertEqual(call("/ping", {})[0], 403)                                   # ไม่มี header
        self.assertEqual(call("/ping", {**ok, "Origin": "https://evil.com"})[0], 403)  # เว็บอื่น
        self.assertEqual(call("/ping", {**ok, "Host": "evil.com:47821"})[0], 403)      # DNS rebinding
        code, data = call("/ping", {**ok, "Origin": server.ORIGIN})
        self.assertEqual(code, 200)
        self.assertIn("zip", data["exts"])
        self.assertEqual(call("/download", ok, {"url": "file:///c:/x"})[0], 400)       # ลิงก์แปลก
        code, _ = call("/download", {**ok, "Origin": server.ORIGIN},
                       {"url": "https://example.com/a.zip", "cookies": "s=1"})
        self.assertEqual(code, 200)
        pump(0.3)
        self.assertEqual(self.got[-1]["cookies"], "s=1")

    def test_pause_intercept(self):
        self.ctl._toggle_catch()
        self.assertFalse(call("/ping", {"X-LoadMan": "1"})[1]["intercept"])
        self.ctl._toggle_catch()
        self.assertTrue(call("/ping", {"X-LoadMan": "1"})[1]["intercept"])

    # ----- ตั้งเวลา -----
    def test_schedule_start_stop_and_after(self):
        m = self.ctl.manager
        i = m.add_http(self.base + "/f.bin", os.path.join(self.ctl.settings["base_dir"], "f.bin"),
                       len(te.DATA["/f.bin"]), True, start=False)
        self.assertEqual(m.items[i].status, "paused")
        self.ctl.settings["schedule"] = {"enabled": True, "start": "10:00", "stop": "10:05",
                                         "days": [0, 1, 2, 3, 4, 5, 6], "after": "shutdown"}
        self.ctl._schedule_tick(time.strptime("2026-12-22 09:59", "%Y-%m-%d %H:%M"))
        self.assertEqual(m.items[i].status, "paused")
        self.ctl._schedule_tick(time.strptime("2026-12-22 10:00", "%Y-%m-%d %H:%M"))
        pump(0.6)
        self.assertEqual(m.items[i].status, "downloading")
        self.ctl._schedule_tick(time.strptime("2026-12-22 10:05", "%Y-%m-%d %H:%M"))
        self.assertEqual(m.items[i].status, "paused")
        # เริ่มอีกรอบแล้วรอจนคิวหมด → นับถอยหลัง → สั่งปิดเครื่อง (โหมดทดสอบแค่เขียน log)
        log = os.path.join(HOME, "power.log")
        if os.path.exists(log):
            os.remove(log)
        orig = appmain.CountdownDialog
        appmain.CountdownDialog = lambda action: orig(action, seconds=2)
        try:
            self.ctl._schedule_tick(time.strptime("2026-12-23 10:00", "%Y-%m-%d %H:%M"))
            for _ in range(60):
                pump(0.5)
                if os.path.exists(log):
                    break
        finally:
            appmain.CountdownDialog = orig
        self.assertEqual(m.items[i].status, "done")
        with open(log, encoding="utf-8") as f:
            self.assertIn("shutdown", f.read())

    def test_countdown_cancel(self):
        d = appmain.CountdownDialog("sleep", seconds=60)
        QTimer.singleShot(300, d.reject)
        self.assertEqual(d.exec(), 0)

    # ----- ปุ่มลัด -----
    def test_global_hotkey(self):
        if not self.ctl.hotkey.ok:
            self.skipTest("Ctrl+Alt+D ถูกจองอยู่ (LoadMan ตัวจริงเปิดอยู่)")
        hits = []
        self.ctl.hotkey.callback = lambda: hits.append(1)
        u = ctypes.windll.user32
        for vk, up in [(0x11, 0), (0x12, 0), (0x44, 0), (0x44, 2), (0x12, 2), (0x11, 2)]:
            u.keybd_event(vk, 0, up, 0)
        pump(0.5)
        self.assertEqual(hits, [1])

    # ----- ต่ออายุลิงก์ -----
    def test_rightclick_page_link(self):
        """คลิกขวาที่ลิงก์ที่เป็นหน้าเว็บ → กล่องบอกว่าไม่ใช่ไฟล์ และเสนอหาวิดีโอในหน้า"""
        te.DATA["/watch/page.html"] = b"<html>" + b"x" * 5000 + b"</html>"
        self.ctl.from_browser({"url": self.base + "/watch/page.html", "referrer": self.base})
        dlg = None
        for _ in range(40):
            pump(0.1)
            dlg = next((w for w in self.ctl.windows if type(w).__name__ == "FileInfoDialog"), None)
            if dlg and getattr(dlg, "_html", False):
                break
        self.assertTrue(dlg and dlg._html)
        self.assertEqual(dlg.go.text(), "หาวิดีโอในหน้านี้")
        self.assertIn("หน้าเว็บ", dlg.size.text())
        dlg.reject()
        pump(0.5)

    def test_refresh_expired_link(self):
        te.DATA["/exp-new/big.bin"] = te.DATA["/exp-old/big.bin"] = data = os.urandom(8 << 20)
        te.DATA["/other.bin"] = os.urandom(5 << 20)
        te.THROTTLE["/exp-old/big.bin"] = te.THROTTLE["/exp-new/big.bin"] = 1 << 20
        m = self.ctl.manager
        path = os.path.join(self.ctl.settings["base_dir"], "exp.bin")
        i = m.add_http(self.base + "/exp-old/big.bin", path, len(data), True,
                       {"Referer": self.base + "/page"})
        while m.items[i].job.done_bytes < (2 << 20):
            pump(0.1)
        m.pause(i)
        got = m.items[i].job.done_bytes
        del te.DATA["/exp-old/big.bin"]                 # ลิงก์เดิมหมดอายุ
        m.start(i)
        for _ in range(40):
            pump(0.25)
            if m.items[i].status == "error":
                break
        self.assertEqual(m.items[i].status, "error")
        self.ctl.start_refresh(i)
        self.assertEqual(self.ctl.refresh_target, i)
        self.ctl.from_browser({"url": self.base + "/other.bin"})   # ไฟล์อื่น ขนาดไม่ตรง → ไม่ต่อ
        pump(1)
        self.assertEqual(m.items[i].url, self.base + "/exp-old/big.bin")
        for w in list(self.ctl.windows):
            if type(w).__name__ == "FileInfoDialog":
                w.reject()
        self.ctl.refresh_target = i
        self.ctl.from_browser({"url": self.base + "/exp-new/big.bin", "cookies": "s=2"})
        for _ in range(80):
            pump(0.25)
            if m.items[i].status == "done":
                break
        it = m.items[i]
        self.assertEqual(it.status, "done", it.error)
        self.assertEqual(it.url, self.base + "/exp-new/big.bin")
        self.assertIsNone(self.ctl.refresh_target)
        self.assertGreaterEqual(got, 2 << 20)
        with open(it.path, "rb") as f:
            self.assertEqual(f.read(), data)
        m.remove(i, True)

    # ----- วิดีโอผ่านคิว (ต่อเน็ต) -----
    def test_video_through_queue(self):
        m = self.ctl.manager
        folder = os.path.join(self.ctl.settings["base_dir"], "Music")
        i = m.add_video("https://www.youtube.com/watch?v=jNQXAC9IVRw", folder, "mp3", "Me at the zoo")
        for _ in range(240):
            pump(0.5)
            if m.items[i].status in ("done", "error"):
                break
        it = m.items[i]
        self.assertEqual(it.status, "done", it.error)
        self.assertEqual(it.category, "Music")
        self.assertTrue(it.name.endswith(".mp3") and os.path.exists(it.path), it.path)
        m.remove(i)

    # ----- ประวัติ + จำกัดความเร็ว -----
    def test_history_persists(self):
        m = self.ctl.manager
        i = m.add_http("https://example.com/doc.pdf", os.path.join(HOME, "doc.pdf"), 100, True,
                       start=False)
        again = Manager(Settings(), History())
        self.assertIn(i, again.items)
        self.assertEqual(again.items[i].category, "Documents")
        again.timer.stop()
        m.remove(i)

    def test_speed_limit_setting(self):
        self.ctl.manager.set_speed_limit(1 << 20)
        self.assertEqual(self.ctl.manager.limiter.rate, 1 << 20)
        self.assertEqual(Settings()["speed_limit"], 1 << 20)
        self.ctl._sync_menu()
        self.assertIn("1 MB/s", self.ctl.speed_menu.title())
        self.ctl.manager.set_speed_limit(0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
