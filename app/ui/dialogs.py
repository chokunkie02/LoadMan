"""หน้าต่างย่อยทั้งหมด"""
import os
import subprocess
import threading
import urllib.parse

from PySide6.QtCore import QObject, QRectF, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar,
                               QPushButton, QRadioButton, QSpinBox, QTimeEdit, QVBoxLayout,
                               QWidget)

from .. import engine, video
from ..store import CATEGORIES, category_of
from . import style
from .style import ACCENT, fmt_eta, fmt_size, fmt_speed, glyph


def fmt_dur(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class Bg(QObject):
    """รันงานช้าใน thread แล้วส่งผลกลับมาที่ UI"""
    ok = Signal(object)
    fail = Signal(str)

    def run(self, fn, *args):
        def work():
            try:
                self.ok.emit(fn(*args))
            except Exception as e:  # noqa: BLE001
                self.fail.emit(str(e))
        threading.Thread(target=work, daemon=True).start()
        return self


def bring_front(w):
    """ดึงหน้าต่างขึ้นหน้าสุด แม้ผู้ใช้กำลังอยู่ในเบราว์เซอร์"""
    w.show()
    w.setWindowState((w.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
    w.raise_()
    w.activateWindow()
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = int(w.winId())
        u.keybd_event(0x12, 0, 0, 0)          # กด Alt สั้นๆ ให้ Windows ยอมสลับหน้าต่าง
        u.keybd_event(0x12, 0, 2, 0)
        u.SetForegroundWindow(hwnd)
    except Exception:  # noqa: BLE001
        pass


def open_path(path):
    if path and os.path.exists(path):
        os.startfile(path)


def show_in_folder(path):
    if path and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif path:
        open_path(os.path.dirname(path))


def buttons(*btns):
    row = QHBoxLayout()
    row.addStretch(1)
    for b in btns:
        row.addWidget(b)
    return row


def primary(text):
    b = QPushButton(text)
    b.setObjectName("primary")
    b.setDefault(True)
    return b


def muted(text=""):
    lb = QLabel(text)
    lb.setObjectName("muted")
    return lb


def folder_row(line):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(line, 1)
    b = QPushButton("เลือก…")
    b.clicked.connect(lambda: line.setText(
        QFileDialog.getExistingDirectory(w, "เลือกโฟลเดอร์", line.text()) or line.text()))
    h.addWidget(b)
    return w


class Base(QDialog):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowIcon(QGuiApplication.windowIcon())
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(20, 18, 20, 16)
        self.lay.setSpacing(12)


# ---------------------------------------------------------------- เพิ่มลิงก์
class AddLinkDialog(Base):
    def __init__(self, text="", parent=None):
        super().__init__("เพิ่มลิงก์ใหม่ — LoadMan", parent)
        self.setMinimumWidth(520)
        t = QLabel("วางลิงก์ไฟล์ วิดีโอ หรือ magnet")
        t.setObjectName("title")
        self.lay.addWidget(t)
        self.edit = QLineEdit(text)
        self.edit.setPlaceholderText("https://…")
        self.edit.selectAll()
        self.lay.addWidget(self.edit)
        ok, cancel = primary("ตกลง"), QPushButton("ยกเลิก")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        self.lay.addLayout(buttons(ok, cancel))

    def url(self):
        return self.edit.text().strip()


# ---------------------------------------------------------------- กล่องข้อมูลไฟล์
class FileInfoDialog(Base):
    """แบบ IDM: เห็นชื่อ ขนาด ที่เก็บ แล้วกดเริ่มโหลด"""
    started = Signal(int, bool)        # item_id, เปิดหน้าต่างความคืบหน้าไหม

    def __init__(self, ctl, url, headers=None, name_hint=""):
        super().__init__("ข้อมูลไฟล์ — LoadMan")
        self.ctl, self.url, self.headers = ctl, url, headers or {}
        self.info = None
        self.setMinimumWidth(560)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        top = QHBoxLayout()
        self.icon = QLabel()
        self.icon.setFixedSize(40, 40)
        top.addWidget(self.icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        self.name = QLineEdit(name_hint or engine.safe_name(
            urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(url).path))))
        self.name.setStyleSheet("font-size: 11pt; font-weight: 600;")
        col.addWidget(self.name)
        self.link = muted(self._short(url))
        self.link.setToolTip(url)
        col.addWidget(self.link)
        top.addLayout(col, 1)
        self.lay.addLayout(top)

        form = QFormLayout()
        form.setHorizontalSpacing(14)
        self.size = QLabel("กำลังตรวจขนาด…")
        self.cat = QComboBox()
        for folder, th, _ in CATEGORIES:
            self.cat.addItem(glyph(style.CAT_GLYPH[folder]), th, folder)
        self.folder = QLineEdit()
        form.addRow("ขนาด", self.size)
        form.addRow("หมวด", self.cat)
        form.addRow("บันทึกที่", folder_row(self.folder))
        self.lay.addLayout(form)

        self.go, self.later, cancel = primary("เริ่มโหลด"), QPushButton("โหลดทีหลัง"), QPushButton("ยกเลิก")
        self.go.clicked.connect(lambda: self._add(True))
        self.later.clicked.connect(lambda: self._add(False))
        cancel.clicked.connect(self.reject)
        self.lay.addLayout(buttons(self.go, self.later, cancel))
        self.cat.currentIndexChanged.connect(self._cat_changed)
        self.name.textChanged.connect(self._name_changed)
        self._name_changed()
        self._taken = False
        # แบบ IDM: เริ่มโหลดทันทีระหว่างที่กล่องนี้เปิดอยู่ สายแรกบอกชื่อ/ขนาดไฟล์ด้วย
        self.size.setText("กำลังเชื่อมต่อ…")
        self.job = engine.Download(url, headers=self.headers,
                                   connections=ctl.settings["connections"],
                                   limiter=ctl.manager.limiter)
        self.job.start()
        self.poll = QTimer(self)
        self.poll.timeout.connect(self._poll)
        self.poll.start(150)

    @staticmethod
    def _short(url, n=80):
        return url if len(url) <= n else url[:n - 1] + "…"

    def _name_changed(self):
        cat = category_of(self.name.text())
        i = self.cat.findData(cat)
        if i >= 0 and i != self.cat.currentIndex():
            self.cat.setCurrentIndex(i)
        else:
            self._cat_changed()

    def _cat_changed(self):
        folder = self.cat.currentData()
        self.folder.setText(os.path.join(self.ctl.settings["base_dir"], folder))
        self.icon.setPixmap(glyph(style.CAT_GLYPH[folder], ACCENT, 32).pixmap(32, 32))

    def _poll(self):
        job = self.job
        if self.info is None and job.info is not None:
            self.info = job.info
            if self.info.filename and self.info.filename != "download":
                self.name.setText(self.info.filename)
        if self.info is None:
            if job.status == "error":
                self.poll.stop()
                self._failed(job.error)
            return
        info = self.info
        if info.content_type == "text/html" and not getattr(self, "_html", False):
            self._html = True                # ลิงก์นี้เป็นหน้าเว็บ ไม่ใช่ไฟล์
            self.poll.stop()
            threading.Thread(target=lambda: (job.pause(), job.remove_temp()), daemon=True).start()
            self.size.setText("ลิงก์นี้เป็นหน้าเว็บ ไม่ใช่ไฟล์ — ลองเปิดหน้าแล้วกดปุ่มดาวน์โหลดในหน้านั้น "
                              "หรือให้ LoadMan หาวิดีโอในหน้า")
            self.size.setWordWrap(True)
            self.later.setEnabled(False)
            self.go.setText("หาวิดีโอในหน้านี้")
            self.go.clicked.disconnect()
            self.go.clicked.connect(lambda: (self.ctl.open_video(self.url), self.reject()))
            return
        txt = fmt_size(info.size) if info.size > 0 else "ไม่ทราบขนาด"
        txt += "   ·   " + ("โหลดต่อได้" if info.resumable else "โหลดต่อไม่ได้ (โหลดได้ทีละสาย)")
        got = job.done_bytes
        if job.status == "done":
            txt += "   ·   โหลดเสร็จแล้ว"
        elif got:
            txt += f"   ·   โหลดไว้แล้ว {fmt_size(got)}"
        self.size.setText(txt)

    def _failed(self, msg):
        self.size.setText(f"เชื่อมต่อไม่ได้: {msg}")
        self.size.setStyleSheet("color: #C0392B;")
        self.go.setEnabled(False)
        self.later.setEnabled(False)

    def _add(self, start):
        if self.info is None:
            self.size.setText("กำลังเชื่อมต่อ… รอสักครู่")
            return
        self.poll.stop()
        self._taken = True
        path = engine.unique_path(os.path.join(self.folder.text(), engine.safe_name(self.name.text())))
        item_id = self.ctl.manager.add_http(self.info.url, path, self.info.size, self.info.resumable,
                                            self.headers, start, job=self.job)
        self.started.emit(item_id, start)
        self.accept()

    def done(self, r):
        """ปิดกล่องโดยไม่เอาไฟล์ (ยกเลิก/กากบาท/Esc) → หยุดที่โหลดล่วงหน้าไว้และลบทิ้ง"""
        if not self._taken:
            self.poll.stop()
            job = self.job
            threading.Thread(target=lambda: (job.pause(), job.remove_temp()), daemon=True).start()
        super().done(r)


# ---------------------------------------------------------------- แถบท่อน
class SegmentBar(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(16)
        self.segs, self.size, self.frac = [], 0, 0.0

    def set(self, segs, size, frac):
        self.segs, self.size, self.frac = segs, size, frac
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ECEFF1"))
        p.drawRoundedRect(r, 3, 3)
        w = r.width()
        p.setBrush(QColor(ACCENT))
        if self.segs and self.size > 0:
            for s, e, pos in self.segs:
                x0 = r.x() + w * s / self.size
                x1 = r.x() + w * min(pos, e + 1) / self.size
                if pos > s:
                    x1 = max(x1, x0 + 2)        # ท่อนที่เริ่มแล้วต้องเห็น แม้ไฟล์ใหญ่มาก
                    p.drawRect(QRectF(x0, r.y(), x1 - x0, r.height()))
            p.setPen(QColor("#FFFFFF"))
            for s, _e, _p in self.segs[1:]:
                x = r.x() + w * s / self.size
                p.drawLine(int(x), int(r.y()), int(x), int(r.bottom()))
        elif self.frac > 0:
            p.drawRoundedRect(QRectF(r.x(), r.y(), w * min(1, self.frac), r.height()), 3, 3)
        p.end()


# ---------------------------------------------------------------- ความคืบหน้า
class ProgressWindow(Base):
    def __init__(self, ctl, item_id):
        super().__init__("LoadMan")
        self.ctl, self.id = ctl, item_id
        self.setMinimumWidth(540)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        self.lay.addWidget(self.title)
        self.link = muted()
        self.lay.addWidget(self.link)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        self.vals = {}
        for i, (k, th) in enumerate([("status", "สถานะ"), ("size", "ขนาดไฟล์"), ("done", "โหลดแล้ว"),
                                     ("speed", "ความเร็ว"), ("eta", "เหลือเวลา"), ("resume", "โหลดต่อได้")]):
            grid.addWidget(muted(th), i // 2, (i % 2) * 2)
            self.vals[k] = QLabel("—")
            grid.addWidget(self.vals[k], i // 2, (i % 2) * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.lay.addLayout(grid)
        self.err = QLabel()
        self.err.setWordWrap(True)
        self.err.setStyleSheet("color: #C0392B;")
        self.err.hide()
        self.lay.addWidget(self.err)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setRange(0, 10000)
        self.lay.addWidget(self.bar)
        self.seg_label = muted("ท่อนที่กำลังโหลด")
        self.lay.addWidget(self.seg_label)
        self.segbar = SegmentBar()
        self.lay.addWidget(self.segbar)

        self.toggle = primary("หยุดชั่วคราว")
        self.cancel = QPushButton("ยกเลิก")
        self.open_btn = primary("เปิดไฟล์")
        self.folder_btn = QPushButton("เปิดโฟลเดอร์")
        self.close_btn = QPushButton("ปิด")
        self.renew = QPushButton("ต่ออายุลิงก์…")
        self.renew.clicked.connect(lambda: ctl.start_refresh(self.id))
        self.toggle.clicked.connect(self._toggle)
        self.cancel.clicked.connect(self._cancel)
        self.open_btn.clicked.connect(lambda: (open_path(self._it().path), self.close()))
        self.folder_btn.clicked.connect(lambda: (show_in_folder(self._it().path), self.close()))
        self.close_btn.clicked.connect(self.close)
        row = buttons(self.toggle, self.cancel, self.open_btn, self.folder_btn, self.close_btn)
        row.insertWidget(0, self.renew)
        self.lay.addLayout(row)
        ctl.manager.changed.connect(self._changed)
        ctl.manager.removed.connect(lambda i: i == self.id and self.close())
        self.live = QTimer(self)
        self.live.timeout.connect(self.refresh)
        self.live.start(100)
        self.refresh()

    def _it(self):
        return self.ctl.manager.items.get(self.id)

    def _changed(self, item_id):
        if item_id == self.id:
            self.refresh()

    def _toggle(self):
        it = self._it()
        if it.status in ("downloading", "queued"):
            self.ctl.manager.pause(self.id)
        else:
            self.ctl.manager.start(self.id)
        self.refresh()

    def _cancel(self):
        self.ctl.manager.pause(self.id)
        self.close()

    def refresh(self):
        it = self._it()
        if it is None:
            return
        done_b = it.done
        if it.status == "downloading" and it.job is not None:
            done_b = it.job.done_bytes                 # สดกว่าค่าในคิว
            if it.job.size > 0:
                it.size = it.job.size
        frac = min(1.0, done_b / it.size) if it.size > 0 else 0
        pct = f"{frac * 100:.0f}% " if it.size > 0 else ""
        self.setWindowTitle(f"{pct}{it.name} — LoadMan")
        self.title.setText(it.name)
        self.link.setText(FileInfoDialog._short(it.url or "", 90))
        done = it.status == "done"
        st = style.STATUS_TH.get(it.status, it.status)
        self.err.setText(it.error)
        self.err.setVisible(it.status == "error" and bool(it.error))
        if it.status == "downloading":
            if getattr(it.job, "phase", "") == "convert":
                st = "กำลังแปลงเป็น MP3…" if getattr(it.job, "fmt", "") == "mp3" else "กำลังรวมภาพกับเสียง…"
            elif done_b == 0:
                st = "กำลังเชื่อมต่อ…"
        if it.kind == "torrent" and it.job and it.status == "downloading":
            st += f" · {it.job.peers} peers"
        self.vals["status"].setText("โหลดเสร็จแล้ว" if done else st)
        self.vals["size"].setText(fmt_size(it.size))
        self.vals["done"].setText(f"{fmt_size(done_b)}" + (f"  ({frac * 100:.1f}%)" if it.size > 0 else ""))
        self.vals["speed"].setText(fmt_speed(it.speed) or "—")
        self.vals["eta"].setText(fmt_eta(it.eta) or "—")
        job = it.job
        resumable = job.resumable if it.kind == "http" and job else it.kind != "http"
        self.vals["resume"].setText("ได้" if resumable or done else "ไม่ได้")
        self.bar.setValue(int(10000 * (1 if done else frac)))
        is_http = it.kind == "http" and job is not None
        self.seg_label.setVisible(is_http and not done)
        self.segbar.setVisible(is_http and not done)
        if is_http:
            self.segbar.set(job.seg_view(), job.size, frac)
        running = it.status in ("downloading", "queued")
        self.toggle.setText("หยุดชั่วคราว" if running else
                            "ลองใหม่" if it.status == "error" else "โหลดต่อ")
        for w in (self.toggle, self.cancel):
            w.setVisible(not done)
        self.renew.setVisible(it.kind == "http" and it.status == "error")
        for w in (self.open_btn, self.folder_btn, self.close_btn):
            w.setVisible(done)
        if done:
            self.open_btn.setDefault(True)


# ---------------------------------------------------------------- ต่ออายุลิงก์
class RefreshDialog(Base):
    """แบบ IDM: เปิดหน้าเว็บเดิมแล้วกดโหลดใหม่ หรือวางลิงก์ใหม่เอง แล้วโหลดต่อจากที่ค้างไว้"""

    def __init__(self, ctl, item_id):
        super().__init__("ต่ออายุลิงก์ — LoadMan")
        self.ctl, self.id = ctl, item_id
        it = ctl.manager.items[item_id]
        self.setMinimumWidth(540)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        t = QLabel(it.name)
        t.setObjectName("title")
        t.setWordWrap(True)
        self.lay.addWidget(t)
        got = f"{fmt_size(it.done)} จาก {fmt_size(it.size)}" if it.size > 0 else fmt_size(it.done)
        self.lay.addWidget(muted(f"โหลดไว้แล้ว {got} ส่วนนี้จะไม่หาย"))
        page = (it.job.headers.get("Referer") if it.job else "") or ""
        steps = QLabel("1. กด \"เปิดหน้าเว็บเดิม\" (หรือเปิดเองในเบราว์เซอร์)\n"
                       "2. กดปุ่มดาวน์โหลดไฟล์เดิมอีกครั้ง\n"
                       "3. LoadMan จะเช็กว่าขนาดไฟล์ตรงกัน แล้วโหลดต่อให้เอง")
        self.lay.addWidget(steps)
        self.link = QLineEdit()
        self.link.setPlaceholderText("หรือวางลิงก์ใหม่ตรงนี้")
        self.lay.addWidget(self.link)
        self.msg = muted("")
        self.lay.addWidget(self.msg)
        open_btn = primary("เปิดหน้าเว็บเดิม")
        open_btn.setEnabled(bool(page or it.url))
        open_btn.clicked.connect(lambda: __import__("webbrowser").open(page or it.url))
        use, cancel = QPushButton("ใช้ลิงก์ที่วาง"), QPushButton("ปิด")
        use.clicked.connect(self._use_pasted)
        cancel.clicked.connect(self.reject)
        self.lay.addLayout(buttons(open_btn, use, cancel))

    def _use_pasted(self):
        url = self.link.text().strip()
        if not url.startswith(("http://", "https://")):
            self.msg.setText("ลิงก์ต้องขึ้นต้นด้วย http:// หรือ https://")
            return
        self.msg.setText("กำลังเช็กขนาดไฟล์…")
        self.ctl.try_refresh(url, {}, self)

    def done(self, r):
        if self.ctl.refresh_target == self.id:
            self.ctl.refresh_target = None
        super().done(r)


# ---------------------------------------------------------------- วิดีโอ
class VideoDialog(Base):
    started = Signal(int, bool)        # item_id (-1 = หลายคลิป), เริ่มเลยไหม

    def __init__(self, ctl, url):
        super().__init__("โหลดวิดีโอ — LoadMan")
        self.ctl, self.url = ctl, url
        self.setMinimumWidth(560)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.data = None
        self.mode = "single"
        self.head = QLabel("กำลังอ่านข้อมูลวิดีโอ…")
        self.head.setObjectName("title")
        self.head.setWordWrap(True)
        self.lay.addWidget(self.head)
        self.sub = muted(FileInfoDialog._short(url))
        self.lay.addWidget(self.sub)

        # เลือกคลิปเดียว / ทั้ง playlist
        self.ask = QWidget()
        ah = QHBoxLayout(self.ask)
        ah.setContentsMargins(0, 0, 0, 0)
        self.one_btn, self.all_btn = QPushButton("คลิปนี้คลิปเดียว"), primary("ทั้ง playlist")
        self.one_btn.clicked.connect(lambda: self._load(False))
        self.all_btn.clicked.connect(lambda: self._load(True))
        ah.addWidget(muted("ลิงก์นี้อยู่ใน playlist"))
        ah.addStretch(1)
        ah.addWidget(self.one_btn)
        ah.addWidget(self.all_btn)
        self.lay.addWidget(self.ask)

        self.list = QListWidget()
        self.list.setMinimumHeight(260)
        self.lay.addWidget(self.list)
        self.pick = QHBoxLayout()
        a, n = QPushButton("เลือกทั้งหมด"), QPushButton("ไม่เลือกเลย")
        a.clicked.connect(lambda: self._check_all(True))
        n.clicked.connect(lambda: self._check_all(False))
        self.pick_w = QWidget()
        ph = QHBoxLayout(self.pick_w)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.addWidget(a)
        ph.addWidget(n)
        ph.addStretch(1)
        self.lay.addWidget(self.pick_w)

        fmt_row = QHBoxLayout()
        self.quality = QComboBox()
        self.quality.setMinimumWidth(260)
        self._fill_quality(video.GENERIC)
        fmt_row.addWidget(muted("คุณภาพ"))
        fmt_row.addSpacing(8)
        fmt_row.addWidget(self.quality)
        fmt_row.addStretch(1)
        self.lay.addLayout(fmt_row)
        self.sub_dir = QCheckBox("เก็บในโฟลเดอร์ย่อยชื่อ playlist")
        self.sub_dir.setChecked(True)
        self.lay.addWidget(self.sub_dir)

        self.go, cancel = primary("เริ่มโหลด"), QPushButton("ยกเลิก")
        self.go.setEnabled(False)
        self.go.clicked.connect(self._start)
        cancel.clicked.connect(self.reject)
        self.lay.addLayout(buttons(self.go, cancel))
        self.bg = Bg()
        self.bg.ok.connect(self._got)
        self.bg.fail.connect(self._failed)

        for w in (self.list, self.pick_w, self.sub_dir):
            w.hide()
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "list" in q and ("v" in q or "/watch" in url):
            self.head.setText("โหลดคลิปนี้ หรือทั้ง playlist?")
        elif video.looks_like_playlist(url):
            self.ask.hide()
            self._load(True)
        else:
            self.ask.hide()
            self._load(False)

    def _fill_quality(self, items):
        self.quality.clear()
        for label, fmt, h in items:
            self.quality.addItem(glyph("music" if fmt == "mp3" else "video"), label, (fmt, h))

    def choose(self, fmt, height=0):
        """เลือกคุณภาพจากโค้ด (ใช้ในเทสต์)"""
        for i in range(self.quality.count()):
            f, h = self.quality.itemData(i)
            if f == fmt and (fmt == "mp3" or h == height):
                self.quality.setCurrentIndex(i)
                return

    def _load(self, playlist):
        self.ask.hide()
        self.mode = "list" if playlist else "single"
        self.head.setText("กำลังอ่านรายการใน playlist…" if playlist else "กำลังอ่านข้อมูลวิดีโอ…")
        self.bg.run(video.info, self.url, playlist)

    def _got(self, data):
        self.data = data
        if self.mode == "list" and data.get("entries") is not None:
            entries = [e for e in data["entries"] if e]
            self.head.setText(f"{data.get('title') or 'Playlist'}  ·  {len(entries)} คลิป")
            for e in entries:
                dur = e.get("duration")
                txt = e.get("title") or e.get("id")
                if dur:
                    txt += f"   ({fmt_dur(dur)})"
                li = QListWidgetItem(txt)
                li.setFlags(li.flags() | Qt.ItemIsUserCheckable)
                li.setCheckState(Qt.Checked)
                li.setData(Qt.UserRole, e.get("url") or e.get("webpage_url") or e.get("id"))
                li.setData(Qt.UserRole + 1, e.get("title") or "")
                self.list.addItem(li)
            for w in (self.list, self.pick_w, self.sub_dir):
                w.show()
        else:
            self.mode = "single"
            self.head.setText(data.get("title") or self.url)
            dur = data.get("duration")
            bits = [data.get("uploader") or data.get("extractor_key") or ""]
            if dur:
                bits.append(fmt_dur(dur))
            self.sub.setText("  ·  ".join(b for b in bits if b))
            self._fill_quality(video.qualities(data))
        self.go.setEnabled(True)
        self.adjustSize()

    def _failed(self, msg):
        self.head.setText("อ่านวิดีโอจากลิงก์นี้ไม่ได้")
        self.sub.setText(msg)

    def _check_all(self, on):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _start(self):
        fmt, height = self.quality.currentData()
        folder = os.path.join(self.ctl.settings["base_dir"], "Music" if fmt == "mp3" else "Video")
        if self.mode == "single":
            item_id = self.ctl.manager.add_video(self.data.get("webpage_url") or self.url, folder,
                                                 fmt, self.data.get("title") or "", height=height)
            self.started.emit(item_id, True)
        else:
            if self.sub_dir.isChecked():
                folder = os.path.join(folder, engine.safe_name(self.data.get("title") or "Playlist"))
            for i in range(self.list.count()):
                li = self.list.item(i)
                if li.checkState() == Qt.Checked:
                    u = li.data(Qt.UserRole)
                    if u and not u.startswith("http"):
                        u = f"https://www.youtube.com/watch?v={u}"
                    self.ctl.manager.add_video(u, folder, fmt, li.data(Qt.UserRole + 1),
                                               height=height)
            self.started.emit(-1, True)
        self.accept()


# ---------------------------------------------------------------- ทอร์เรนต์
class TorrentDialog(Base):
    started = Signal(int, bool)

    def __init__(self, ctl, source, name, size):
        super().__init__("ทอร์เรนต์ — LoadMan")
        self.ctl, self.source, self.tname = ctl, source, name
        self.setMinimumWidth(540)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        t = QLabel(name or "ทอร์เรนต์จาก magnet")
        t.setObjectName("title")
        t.setWordWrap(True)
        self.lay.addWidget(t)
        self.lay.addWidget(muted(fmt_size(size) if size > 0 else "ขนาดจะรู้เมื่อเชื่อมต่อ peer ได้"))
        form = QFormLayout()
        self.folder = QLineEdit(ctl.settings.folder_for(name or ""))
        form.addRow("บันทึกที่", folder_row(self.folder))
        self.lay.addLayout(form)
        self.lay.addWidget(muted("ระหว่างโหลดจะส่งข้อมูลให้คนอื่นตามปกติ และหยุดแชร์ทันทีเมื่อโหลดเสร็จ"))
        go, later, cancel = primary("เริ่มโหลด"), QPushButton("โหลดทีหลัง"), QPushButton("ยกเลิก")
        go.clicked.connect(lambda: self._add(True))
        later.clicked.connect(lambda: self._add(False))
        cancel.clicked.connect(self.reject)
        self.lay.addLayout(buttons(go, later, cancel))

    def _add(self, start):
        item_id = self.ctl.manager.add_torrent(self.source, self.folder.text(), self.tname, start)
        self.started.emit(item_id, start)
        self.accept()


# ---------------------------------------------------------------- ตั้งค่า
class SettingsDialog(Base):
    def __init__(self, ctl):
        super().__init__("การตั้งค่า — LoadMan")
        self.ctl = ctl
        s = ctl.settings
        self.setMinimumWidth(560)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.base = QLineEdit(s["base_dir"])
        form.addRow("โฟลเดอร์หลัก", folder_row(self.base))
        form.addRow("", muted("ไฟล์จะแยกลงโฟลเดอร์ย่อย Video, Music, Compressed, Programs, Documents, Other"))
        self.conns = QSpinBox()
        self.conns.setRange(1, 32)
        self.conns.setValue(s["connections"])
        form.addRow("จำนวนท่อนต่อไฟล์", self.conns)
        self.active = QSpinBox()
        self.active.setRange(1, 10)
        self.active.setValue(s["max_active"])
        form.addRow("โหลดพร้อมกัน (ไฟล์)", self.active)
        self.exts = QPlainTextEdit(s["extensions"])
        self.exts.setFixedHeight(70)
        form.addRow("นามสกุลที่ดักจากเบราว์เซอร์", self.exts)
        self.auto = QCheckBox("เปิด LoadMan พร้อม Windows")
        self.auto.setChecked(s["autostart"])
        form.addRow("", self.auto)
        self.intercept = QCheckBox("ดักการดาวน์โหลดจากเบราว์เซอร์")
        self.intercept.setChecked(s["intercept"])
        form.addRow("", self.intercept)
        self.lay.addLayout(form)
        self.lay.addWidget(muted("ปุ่มลัด: Ctrl+Alt+D เพิ่มลิงก์จากคลิปบอร์ด (ใช้ได้ทุกที่)  ·  "
                                 "ในแอป: Ctrl+V เพิ่ม, Delete ลบ, Space หยุด/ต่อ\n"
                                 "กด Alt ค้างตอนคลิกลิงก์ในเบราว์เซอร์ = ให้เบราว์เซอร์โหลดเอง"))
        ext_btn = QPushButton("เปิดโฟลเดอร์ extension")
        ext_btn.clicked.connect(ctl.open_extension_folder)
        ok, cancel = primary("บันทึก"), QPushButton("ยกเลิก")
        ok.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        row = buttons(ok, cancel)
        row.insertWidget(0, ext_btn)
        self.lay.addLayout(row)

    def _save(self):
        s = self.ctl.settings
        s.data.update(base_dir=self.base.text().strip() or s["base_dir"],
                      connections=self.conns.value(), max_active=self.active.value(),
                      extensions=" ".join(self.exts.toPlainText().replace(",", " ").split()),
                      intercept=self.intercept.isChecked())
        s.save()
        self.ctl.set_autostart(self.auto.isChecked())
        self.accept()


# ---------------------------------------------------------------- ตั้งเวลา
DAYS = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."]
AFTER = [("none", "ไม่ต้องทำอะไร"), ("sleep", "สลีปเครื่อง"), ("shutdown", "ปิดเครื่อง")]


class ScheduleDialog(Base):
    def __init__(self, ctl):
        super().__init__("ตั้งเวลาโหลด — LoadMan")
        self.ctl = ctl
        sc = dict(ctl.settings["schedule"])
        self.setMinimumWidth(460)
        self.on = QCheckBox("เปิดใช้การตั้งเวลา")
        self.on.setChecked(sc["enabled"])
        self.lay.addWidget(self.on)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        self.start = QTimeEdit(QTime.fromString(sc["start"] or "02:00", "HH:mm"))
        self.start.setDisplayFormat("HH:mm")
        form.addRow("เริ่มคิวเวลา", self.start)
        stop_w = QWidget()
        sh = QHBoxLayout(stop_w)
        sh.setContentsMargins(0, 0, 0, 0)
        self.use_stop = QCheckBox()
        self.use_stop.setChecked(bool(sc["stop"]))
        self.stop = QTimeEdit(QTime.fromString(sc["stop"] or "07:00", "HH:mm"))
        self.stop.setDisplayFormat("HH:mm")
        sh.addWidget(self.use_stop)
        sh.addWidget(self.stop)
        sh.addStretch(1)
        form.addRow("หยุดเวลา", stop_w)
        days_w = QWidget()
        dh = QHBoxLayout(days_w)
        dh.setContentsMargins(0, 0, 0, 0)
        self.days = []
        for i, d in enumerate(DAYS):
            c = QCheckBox(d)
            c.setChecked(i in sc["days"])
            self.days.append(c)
            dh.addWidget(c)
        form.addRow("วัน", days_w)
        self.after = QComboBox()
        for k, th in AFTER:
            self.after.addItem(th, k)
        self.after.setCurrentIndex(max(0, self.after.findData(sc["after"])))
        form.addRow("เมื่อโหลดคิวหมด", self.after)
        self.lay.addLayout(form)
        self.lay.addWidget(muted("ก่อนสลีปหรือปิดเครื่องจะนับถอยหลัง 60 วินาที กดยกเลิกได้"))
        ok, cancel = primary("บันทึก"), QPushButton("ยกเลิก")
        ok.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        self.lay.addLayout(buttons(ok, cancel))

    def _save(self):
        self.ctl.settings["schedule"] = {
            "enabled": self.on.isChecked(), "start": self.start.time().toString("HH:mm"),
            "stop": self.stop.time().toString("HH:mm") if self.use_stop.isChecked() else "",
            "days": [i for i, c in enumerate(self.days) if c.isChecked()],
            "after": self.after.currentData()}
        self.accept()


class CountdownDialog(Base):
    """นับถอยหลังก่อนสลีป/ปิดเครื่อง"""

    def __init__(self, action, seconds=60):
        super().__init__("LoadMan")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.action, self.left, self.total = action, seconds, seconds
        self.word = "ปิดเครื่อง" if action == "shutdown" else "สลีปเครื่อง"
        t = QLabel(f"โหลดคิวหมดแล้ว จะ{self.word}")
        t.setObjectName("title")
        self.lay.addWidget(t)
        self.msg = QLabel()
        self.lay.addWidget(self.msg)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setRange(0, seconds)
        self.lay.addWidget(self.bar)
        cancel, now = primary("ยกเลิก"), QPushButton(f"{self.word}เลย")
        cancel.clicked.connect(self.reject)
        now.clicked.connect(self.accept)
        self.lay.addLayout(buttons(cancel, now))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self._show()

    def _show(self):
        self.msg.setText(f"อีก {self.left} วินาที")
        self.bar.setValue(self.total - self.left)

    def _tick(self):
        self.left -= 1
        self._show()
        if self.left <= 0:
            self.timer.stop()
            self.accept()
