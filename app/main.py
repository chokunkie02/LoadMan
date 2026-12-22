"""จุดเริ่มแอป: tray, หน้าต่างหลัก, เซิร์ฟเวอร์ให้ extension, ปุ่มลัด, ตั้งเวลา"""
import ctypes
import ctypes.wintypes
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QInputDialog, QMenu, QMessageBox, QSystemTrayIcon,
                               QWidget)

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "app"

from app import engine, server, torrent, video  # noqa: E402
from app.manager import Manager  # noqa: E402
from app.store import HOME, History, Settings  # noqa: E402
from app.ui import style  # noqa: E402
from app.ui.dialogs import (AddLinkDialog, Bg, CountdownDialog, FileInfoDialog,  # noqa: E402
                            ProgressWindow, ScheduleDialog, SettingsDialog, TorrentDialog,
                            VideoDialog, bring_front, open_path)
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.style import glyph  # noqa: E402

INSTANCE = "LoadMan-single-instance"
VIDEO_RE = re.compile(r"(youtube\.com/(watch|shorts/|playlist|live/)|youtu\.be/|youtube\.com/@"
                      r"|tiktok\.com/|facebook\.com/.+/videos|fb\.watch/|instagram\.com/(reel|p)/"
                      r"|twitter\.com/.+/status|x\.com/.+/status|vimeo\.com/\d|dailymotion\.com/video"
                      r"|twitch\.tv/|bilibili\.com/video)", re.I)
SPEEDS = [(0, "ไม่จำกัด"), (256 * 1024, "256 KB/s"), (512 * 1024, "512 KB/s"),
          (1 << 20, "1 MB/s"), (2 << 20, "2 MB/s"), (5 << 20, "5 MB/s"), (10 << 20, "10 MB/s")]
WM_HOTKEY = 0x0312


def log(msg):
    """บันทึกเหตุการณ์สั้นๆ ไว้ตรวจย้อนหลัง (%APPDATA%\\LoadMan\\loadman.log)"""
    try:
        with open(os.path.join(HOME, "loadman.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.time():.3f} {msg}\n")
    except OSError:
        pass


def speed_text(rate):
    for r, t in SPEEDS:
        if r == rate:
            return t
    return style.fmt_speed(rate)


class HotkeyWindow(QWidget):
    """หน้าต่างล่องหนไว้รับ Ctrl+Alt+D จาก Windows"""

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.ok = bool(ctypes.windll.user32.RegisterHotKey(
            int(self.winId()), 1, 0x0001 | 0x0002 | 0x4000, ord("D")))  # Alt|Ctrl|NoRepeat

    def nativeEvent(self, kind, message):
        msg = ctypes.wintypes.MSG.from_address(int(message))
        if msg.message == WM_HOTKEY:
            QTimer.singleShot(0, self.callback)
            return True, 0
        return False, 0


class Controller:
    def __init__(self, app, start_hidden):
        self.app = app
        self.settings = Settings()
        self.history = History()
        self.manager = Manager(self.settings, self.history)
        self.windows = []          # กันหน้าต่างโดนเก็บขยะ
        self.progress = {}
        self.sched_run = False
        self._sched_key = ""

        self.main = MainWindow(self)
        self.tray = QSystemTrayIcon(QGuiApplication.windowIcon())
        self.tray.setToolTip("LoadMan")
        self.tray.activated.connect(self._tray_click)
        self.tray.setContextMenu(self._tray_menu())
        self.tray.show()

        self.bridge = server.Bridge()
        self.bridge.download.connect(self.from_browser)
        self.bridge.video.connect(lambda d: self.open_video(d["url"]))
        self.srv = server.start(self.bridge, self.settings)
        if self.srv is None:
            self.tray.showMessage("LoadMan", f"พอร์ต {server.PORT} ถูกใช้อยู่ extension จะส่งลิงก์มาไม่ได้",
                                  QSystemTrayIcon.Warning)

        self.hotkey = HotkeyWindow(lambda: self.add_link(from_clipboard=True))
        self.manager.finished.connect(self._finished)
        self.manager.changed.connect(self._check_error)
        self._warned = set()
        self.refresh_target = None     # รายการที่รอลิงก์ใหม่จากเบราว์เซอร์
        self.manager.queue_empty.connect(self._queue_empty)
        self.sched = QTimer()
        self.sched.timeout.connect(self._schedule_tick)
        self.sched.start(15000)
        self._fix_autostart_path()
        if not start_hidden:
            self.show_main()

    # ---------- tray ----------
    def _tray_menu(self):
        m = QMenu()
        m.aboutToShow.connect(lambda: (style.round_corners(m), self._sync_menu()))
        bold = QFont(m.font())
        bold.setBold(True)
        a = m.addAction(glyph("add", style.ACCENT), "เพิ่มลิงก์ใหม่", lambda: self.add_link(True))
        a.setFont(bold)
        self.recent = m.addMenu(glyph("history"), "ไฟล์ล่าสุด")
        self.recent.aboutToShow.connect(lambda: style.round_corners(self.recent))
        m.addAction(glyph("window"), "เปิดหน้าต่างหลัก", self.show_main)
        m.addSeparator()
        m.addAction(glyph("play"), "เริ่มคิวทั้งหมด", self.manager.start_all)
        m.addAction(glyph("pause"), "หยุดทั้งหมด", self.manager.pause_all)
        m.addAction(glyph("clock"), "ตั้งเวลาโหลด", self.open_schedule)
        self.speed_menu = m.addMenu(glyph("speed"), "จำกัดความเร็ว")
        self.speed_menu.aboutToShow.connect(lambda: style.round_corners(self.speed_menu))
        for rate, text in SPEEDS:
            act = self.speed_menu.addAction(text, lambda r=rate: self.manager.set_speed_limit(r))
            act.setCheckable(True)
            act.setData(rate)
        self.speed_menu.addSeparator()
        self.speed_menu.addAction("กำหนดเอง…", self._custom_speed)
        m.addSeparator()
        m.addAction(glyph("folder"), "เปิดโฟลเดอร์ดาวน์โหลด",
                    lambda: open_path(self.settings["base_dir"]))
        m.addAction(glyph("sync"), "อัปเดต yt-dlp", self.update_ytdlp)
        m.addAction(glyph("settings"), "การตั้งค่า", self.open_settings)
        m.addSeparator()
        self.pause_catch = m.addAction(glyph("link"), "หยุดดักลิงก์ชั่วคราว", self._toggle_catch)
        self.pause_catch.setCheckable(True)
        m.addAction(glyph("power"), "ออก", self.quit)
        self._menu = m
        return m

    def _sync_menu(self):
        rate = self.settings["speed_limit"]
        self.speed_menu.setTitle(f"จำกัดความเร็ว: {speed_text(rate)}")
        for act in self.speed_menu.actions():
            if act.isCheckable():
                act.setChecked(act.data() == rate)
        self.pause_catch.setChecked(not self.settings["intercept"])
        self.recent.clear()
        done = sorted((it for it in self.manager.items.values() if it.status == "done"),
                      key=lambda x: x.finished or 0, reverse=True)[:8]
        for it in done:
            self.recent.addAction(glyph(style.CAT_GLYPH.get(it.category, "other"), style.MUTED),
                                  it.name, lambda p=it.path: open_path(p))
        if not done:
            self.recent.addAction("ยังไม่มีไฟล์").setEnabled(False)

    def _tray_click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_main()

    def _toggle_catch(self):
        self.settings["intercept"] = not self.settings["intercept"]

    def _custom_speed(self):
        kb, ok = QInputDialog.getInt(None, "จำกัดความเร็ว", "ความเร็วสูงสุด (KB/s)",
                                     max(1, self.settings["speed_limit"] // 1024) or 1024, 1, 10 ** 7)
        if ok:
            self.manager.set_speed_limit(kb * 1024)

    # ---------- หน้าต่าง ----------
    def show_main(self):
        bring_front(self.main)

    def _keep(self, w):
        self.windows.append(w)
        w.finished.connect(lambda *_: self.windows.remove(w) if w in self.windows else None)
        bring_front(w)
        log(f"window {type(w).__name__}")
        return w

    def show_progress(self, item_id):
        w = self.progress.get(item_id)
        if w is None:
            w = ProgressWindow(self, item_id)
            self.progress[item_id] = w
            w.destroyed.connect(lambda *_: self.progress.pop(item_id, None))
        bring_front(w)

    def open_settings(self):
        self._keep(SettingsDialog(self))

    def open_schedule(self):
        self._keep(ScheduleDialog(self))

    def open_extension_folder(self):
        base = getattr(sys, "_MEIPASS", None)
        path = os.path.join(os.path.dirname(sys.executable), "extension") if base else \
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extension")
        open_path(path)

    # ---------- รับลิงก์ ----------
    def add_link(self, from_clipboard=False):
        text = QGuiApplication.clipboard().text().strip() if from_clipboard else ""
        if not re.match(r"^(https?://|magnet:)\S+$", text):
            text = ""
        d = AddLinkDialog(text)
        bring_front(d)
        if d.exec() and d.url():
            self.open_url(d.url())

    def open_url(self, url, headers=None, name=""):
        """ส่งลิงก์ไปให้กล่องที่ถูกประเภท"""
        if url.startswith("magnet:"):
            return self._torrent_dialog(url, torrent.magnet_name(url), -1)
        path = urllib.parse.urlparse(url).path.lower()
        if path.endswith(".torrent") or name.lower().endswith(".torrent"):
            return self._fetch_torrent(url, headers)
        if VIDEO_RE.search(url):
            return self.open_video(url)
        if headers is None:          # เพิ่มเอง: ถ้าเป็นหน้าเว็บ ลองหาวิดีโอในหน้า
            bg = Bg()
            bg.ok.connect(lambda info: self.open_video(url) if info.content_type == "text/html"
                          else self._file_dialog(url, None, name))
            bg.fail.connect(lambda _m: self._file_dialog(url, None, name))
            self._bg = bg.run(engine.probe, url)
            return None
        return self._file_dialog(url, headers, name)

    def _file_dialog(self, url, headers, name):
        d = FileInfoDialog(self, url, headers, name)
        d.started.connect(self._after_add)
        return self._keep(d)

    def _after_add(self, item_id, go):
        """แบบ IDM: เริ่มโหลดแล้วเด้งหน้าต่างความคืบหน้า (หลายคลิปเปิดหน้าต่างหลักแทน)"""
        if not go:
            return
        if item_id >= 0:
            self.show_progress(item_id)
        else:
            self.show_main()

    def open_video(self, url):
        d = VideoDialog(self, url)
        d.started.connect(self._after_add)
        return self._keep(d)

    def _torrent_dialog(self, source, name, size):
        d = TorrentDialog(self, source, name, size)
        d.started.connect(self._after_add)
        return self._keep(d)

    def _fetch_torrent(self, url, headers):
        def grab():
            os.makedirs(os.path.join(HOME, "torrents"), exist_ok=True)
            dst = os.path.join(HOME, "torrents", f"{int(time.time() * 1000)}.torrent")
            req = urllib.request.Request(url, headers={"User-Agent": engine.UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=30) as r, open(dst, "wb") as f:
                f.write(r.read(20 << 20))
            name, size = torrent.file_name(dst)
            return dst, name, size
        bg = Bg()
        bg.ok.connect(lambda res: self._torrent_dialog(*res))
        bg.fail.connect(lambda m: QMessageBox.warning(None, "LoadMan", f"เปิดไฟล์ทอร์เรนต์ไม่ได้\n{m}"))
        self._bg_t = bg.run(grab)

    def from_browser(self, data):
        log(f"browser {data.get('url')}")
        headers = {}
        if data.get("cookies"):
            headers["Cookie"] = data["cookies"]
        if data.get("referrer"):
            headers["Referer"] = data["referrer"]
        if data.get("userAgent"):
            headers["User-Agent"] = data["userAgent"]
        if self.refresh_target is not None and not data["url"].startswith("magnet:"):
            return self.try_refresh(data["url"], headers)
        self.open_url(data["url"], headers, data.get("filename") or "")

    # ---------- ต่ออายุลิงก์ ----------
    def start_refresh(self, item_id):
        from app.ui.dialogs import RefreshDialog
        it = self.manager.items.get(item_id)
        if not it or it.kind != "http":
            return
        self.refresh_target = item_id
        self._refresh_dlg = self._keep(RefreshDialog(self, item_id))

    def try_refresh(self, url, headers, dlg=None):
        """เช็กว่าลิงก์ใหม่เป็นไฟล์เดียวกัน (ขนาดเท่ากัน) แล้วโหลดต่อ ไม่ตรงก็เปิดเป็นไฟล์ใหม่"""
        item_id = self.refresh_target
        it = self.manager.items.get(item_id)
        if it is None:
            self.refresh_target = None
            return self.open_url(url, headers)

        def checked(info):
            same = info.size > 0 and info.size == it.size and info.resumable
            if same and self.manager.refresh_link(item_id, url, headers):
                self.refresh_target = None
                log(f"refreshed {item_id}")
                d = dlg or getattr(self, "_refresh_dlg", None)
                if d is not None and d.isVisible():
                    d.accept()
                self.show_progress(item_id)
                self.tray.showMessage("ต่ออายุลิงก์แล้ว", f"{it.name} โหลดต่อจากที่ค้างไว้",
                                      QSystemTrayIcon.Information, 4000)
            elif dlg is not None:
                dlg.msg.setText("เซิร์ฟเวอร์นี้ไม่ให้โหลดต่อจากกลางไฟล์" if not info.resumable else
                                f"ไฟล์ไม่ตรงกัน (ใหม่ {style.fmt_size(info.size)} / "
                                f"เดิม {style.fmt_size(it.size)})")
            else:
                self.tray.showMessage("ลิงก์ใหม่ไม่ใช่ไฟล์เดิม",
                                      "ขนาดไฟล์ไม่ตรงกัน เปิดเป็นไฟล์ใหม่แทน", QSystemTrayIcon.Warning)
                self.open_url(url, headers)

        def failed(msg):
            if dlg is not None:
                dlg.msg.setText(f"เชื่อมต่อไม่ได้: {msg}")
        bg = Bg()
        bg.ok.connect(checked)
        bg.fail.connect(failed)
        self._bg_r = bg.run(engine.probe, url, headers)

    def open_file_arg(self, arg):
        if arg.lower().endswith(".torrent") and os.path.exists(arg):
            name, size = torrent.file_name(arg)
            self._torrent_dialog(arg, name, size)
        elif re.match(r"^(https?://|magnet:)", arg):
            self.open_url(arg)
        else:
            self.show_main()

    # ---------- อื่นๆ ----------
    def _finished(self, item_id):
        it = self.manager.items.get(item_id)
        if it and item_id not in self.progress:
            self.tray.showMessage("โหลดเสร็จแล้ว", it.name, QSystemTrayIcon.Information, 4000)

    def _check_error(self, item_id):
        it = self.manager.items.get(item_id)
        if not it or it.status != "error" or item_id in self._warned:
            return
        self._warned.add(item_id)
        if it.kind == "video" and "อัปเดต yt-dlp" in it.error:
            self.tray.showMessage("YouTube ไม่ยอมให้โหลด",
                                  "yt-dlp ในเครื่องเก่าเกินไป คลิกขวาไอคอน LoadMan แล้วกด \"อัปเดต yt-dlp\" "
                                  "จากนั้นกดเริ่มใหม่", QSystemTrayIcon.Warning, 8000)

    def update_ytdlp(self):
        self.tray.showMessage("LoadMan", "กำลังอัปเดต yt-dlp…", QSystemTrayIcon.Information, 3000)
        bg = Bg()
        bg.ok.connect(lambda r: self.tray.showMessage(
            "LoadMan", f"yt-dlp เวอร์ชัน {r[1]}" + ("" if r[0] == 0 else " (ไม่มีรุ่นใหม่กว่านี้)"),
            QSystemTrayIcon.Information, 5000))
        bg.fail.connect(lambda m: self.tray.showMessage("LoadMan", f"อัปเดตไม่สำเร็จ: {m}",
                                                        QSystemTrayIcon.Warning))
        self._bg_u = bg.run(video.update)

    def _fix_autostart_path(self):
        """ถ้าลง Startup ไว้แล้วแต่ย้ายที่ติดตั้ง ให้ชี้ไปที่ exe ตัวปัจจุบัน (ไม่เพิ่มเองถ้ายังไม่มี)"""
        import winreg
        if not getattr(sys, "frozen", False):
            return
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                cur = winreg.QueryValueEx(k, "LoadMan")[0]
        except OSError:
            return
        if sys.executable.lower() not in cur.lower():
            self.set_autostart(True, save=False)

    def set_autostart(self, on, save=True):
        import winreg
        if save:
            self.settings["autostart"] = on
        if not getattr(sys, "frozen", False):
            return                  # ตอนพัฒนาไม่แตะ registry; ตัวที่ติดตั้งแล้วเท่านั้นที่ลง Startup
        cmd = f'"{sys.executable}" --tray'
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_ALL_ACCESS)
        try:
            if on:
                winreg.SetValueEx(key, "LoadMan", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "LoadMan")
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)

    def _schedule_tick(self, now=None):
        sc = self.settings["schedule"]
        if not sc["enabled"]:
            return
        now = now or time.localtime()
        hm = time.strftime("%H:%M", now)
        key = time.strftime("%Y-%m-%d ", now) + hm
        if key == self._sched_key or now.tm_wday not in sc["days"]:
            return
        if hm == sc["start"]:
            self._sched_key = key
            self.sched_run = True
            self.manager.start_all()
        elif sc["stop"] and hm == sc["stop"]:
            self._sched_key = key
            self.sched_run = False
            self.manager.pause_all()

    def _queue_empty(self):
        after = self.settings["schedule"]["after"]
        if not self.sched_run or after == "none":
            return
        self.sched_run = False
        d = CountdownDialog(after)
        bring_front(d)
        if d.exec():
            self.power(after)

    def power(self, action):
        if os.environ.get("LOADMAN_DRYRUN"):
            with open(os.path.join(HOME, "power.log"), "a", encoding="utf-8") as f:
                f.write(f"{time.ctime()} {action}\n")
            return
        if action == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=0x08000000)
        elif action == "sleep":
            ctypes.windll.powrprof.SetSuspendState(0, 0, 0)

    def quit(self):
        self.manager.shutdown()
        if self.srv:
            self.srv.shutdown()
        ctypes.windll.user32.UnregisterHotKey(int(self.hotkey.winId()), 1)
        self.tray.hide()
        self.app.quit()


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LoadMan.Downloader")
    app = QApplication(sys.argv)
    app.setApplicationName("LoadMan")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(style.app_font())
    app.setStyleSheet(style.QSS)
    style.apply_palette(app)
    app.setWindowIcon(QIcon(style.asset("loadman.ico")))
    args = [a for a in sys.argv[1:] if a != "--tray"]

    sock = QLocalSocket()
    sock.connectToServer(INSTANCE)
    if sock.waitForConnected(300):              # มีตัวที่เปิดอยู่แล้ว ส่งงานไปให้แล้วออก
        sock.write(("\n".join(args) or "show").encode())
        sock.waitForBytesWritten(1000)
        return 0
    QLocalServer.removeServer(INSTANCE)
    single = QLocalServer()
    single.listen(INSTANCE)

    ctl = Controller(app, start_hidden="--tray" in sys.argv or bool(args))

    def incoming():
        c = single.nextPendingConnection()
        c.waitForReadyRead(1000)
        for line in bytes(c.readAll()).decode("utf-8", "replace").splitlines():
            if line == "show":
                ctl.show_main()
            elif line:
                ctl.open_file_arg(line)
    single.newConnection.connect(incoming)
    for a in args:
        QTimer.singleShot(300, lambda a=a: ctl.open_file_arg(a))
    app.ctl = ctl
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
