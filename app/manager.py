"""คิวงานโหลด: รวม http / วิดีโอ / ทอร์เรนต์ ไว้ที่เดียว และบันทึกลงประวัติ"""
import os
import shutil
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal

from . import torrent
from .engine import Download, RateLimiter
from .store import HOME, category_of
from .video import VideoJob

ACTIVE = ("downloading",)


class Item:
    def __init__(self, row, job=None):
        self.id = row["id"]
        self.kind = row["kind"]
        self.url = row["url"]
        self.name = row["name"]
        self.size = row.get("size") or -1
        self.done = row.get("done") or 0
        self.status = row["status"]
        self.category = row.get("category") or "Other"
        self.added = row.get("added") or time.time()
        self.finished = row.get("finished")
        self.error = row.get("error") or ""
        self._path = row.get("path") or ""
        self.job = job
        self.speed = 0.0
        self._last = (time.monotonic(), self.done)
        self._hist = deque(maxlen=40)

    @property
    def path(self):
        return self.job.path if self.job is not None and getattr(self.job, "path", "") else self._path

    @property
    def eta(self):
        if self.speed > 1 and self.size > 0:
            return max(0, (self.size - self.done) / self.speed)
        return -1


class Manager(QObject):
    added = Signal(int)
    changed = Signal(int)
    removed = Signal(int)
    finished = Signal(int)
    queue_empty = Signal()

    def __init__(self, settings, history):
        super().__init__()
        self.settings = settings
        self.history = history
        self.limiter = RateLimiter(settings["speed_limit"])
        torrent.set_rate(settings["speed_limit"])
        self.items = {}
        self._busy = False
        self._last_save = 0
        for row in history.all():
            self._restore(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)

    # ---------- สร้างงาน ----------
    def _restore(self, row):
        st = row["state"]
        if row["status"] in ("downloading", "queued"):
            row["status"] = "paused"          # แอปปิดกลางคัน: รอผู้ใช้กดเริ่ม
        job = None
        if row["status"] != "done":
            job = self._make_job(row["kind"], st)
            if job is not None:
                job.status = row["status"]
                job.size = row.get("size") or -1
        self.items[row["id"]] = Item(row, job)

    def _make_job(self, kind, st):
        if kind == "http" and st.get("url"):
            return Download(st["url"], st["path"], st.get("size", -1), st.get("resumable", False),
                            st.get("headers"), self.settings["connections"], self.limiter,
                            st.get("segs"), tmp=st.get("tmp"))
        if kind == "video" and st.get("url"):
            return VideoJob(st["url"], st["folder"], st.get("fmt", "mp4"), st.get("title", ""),
                            height=st.get("height", 0))
        if kind == "torrent" and st.get("source"):
            return torrent.TorrentJob(st["source"], st["folder"], os.path.join(HOME, "torrents"),
                                      st.get("title", ""))
        return None

    def _add(self, kind, url, name, job, start):
        cat = category_of(name) if kind != "video" else ("Music" if job.fmt == "mp3" else "Video")
        running = job.status in ("downloading", "done")     # เริ่มโหลดไว้แล้วตั้งแต่กล่องข้อมูลไฟล์
        if running and not start:
            job.pause()                                      # โหลดทีหลัง: เก็บส่วนที่ได้ไว้
            running = False
        row = {"kind": kind, "url": url, "name": name, "path": job.path, "size": job.size,
               "done": job.done_bytes, "status": job.status if running else "paused",
               "category": cat, "state": job.state()}
        row["id"] = self.history.add(**row)
        if not running:
            job.status = "paused"
        it = Item(row, job)
        self.items[row["id"]] = it
        self.added.emit(row["id"])
        if start and not running:
            self.start(row["id"])
        return row["id"]

    def add_http(self, url, path, size, resumable, headers=None, start=True, job=None):
        if job is None:
            job = Download(url, path, size, resumable, headers, self.settings["connections"],
                           self.limiter)
        else:
            job.set_path(path)
        return self._add("http", url, os.path.basename(path), job, start)

    def add_video(self, url, folder, fmt, title, start=True, height=0):
        job = VideoJob(url, folder, fmt, title, height=height)
        name = f"{title}.{fmt}" if title else url
        return self._add("video", url, name, job, start)

    def add_torrent(self, source, folder, title, start=True):
        job = torrent.TorrentJob(source, folder, os.path.join(HOME, "torrents"), title)
        return self._add("torrent", source if source.startswith("magnet:") else title,
                         title or "ทอร์เรนต์", job, start)

    # ---------- ควบคุม ----------
    def start(self, item_id):
        it = self.items.get(item_id)
        if not it or not it.job or it.status in ACTIVE + ("done", "queued"):
            return
        it.status = it.job.status = "queued"
        it.error = ""
        self._save(it)
        self._fill()

    def refresh_link(self, item_id, url, headers):
        """ลิงก์เดิมหมดอายุ: เปลี่ยนเป็นลิงก์ใหม่ แล้วโหลดต่อจากท่อนเดิม"""
        it = self.items.get(item_id)
        if not it or it.kind != "http" or not it.job:
            return False
        if it.status in ACTIVE + ("queued",):
            self.pause(item_id)
        it.job.url = url
        it.job.headers = dict(headers or {})
        it.url = url
        it.error = ""
        it.status = it.job.status = "paused"
        self.history.update(item_id, url=url)
        self._save(it)
        self.start(item_id)
        self.changed.emit(item_id)
        return True

    def pause(self, item_id):
        it = self.items.get(item_id)
        if not it or not it.job or it.status not in ACTIVE + ("queued",):
            return
        if it.status in ACTIVE:
            it.job.pause()
        it.status = it.job.status = "paused"
        it.speed = 0
        self._save(it)

    def start_all(self):
        for i in list(self.items):
            if self.items[i].status in ("paused", "error"):
                self.start(i)

    def pause_all(self):
        for i in list(self.items):
            self.pause(i)

    def remove(self, item_id, delete_file=False):
        it = self.items.pop(item_id, None)
        if not it:
            return
        if it.job and it.status in ACTIVE:
            it.job.pause()
        if it.job and it.kind == "http":
            it.job.remove_temp()
        if delete_file and it.path and os.path.exists(it.path):
            try:
                if os.path.isdir(it.path):
                    shutil.rmtree(it.path)
                else:
                    os.remove(it.path)
            except OSError:
                pass
        self.history.delete(item_id)
        self.removed.emit(item_id)

    def set_speed_limit(self, rate):
        self.settings["speed_limit"] = int(rate)
        self.limiter.set_rate(int(rate))
        torrent.set_rate(int(rate))

    def active_count(self):
        return sum(1 for it in self.items.values() if it.status in ACTIVE)

    def shutdown(self):
        for it in self.items.values():
            if it.job and it.status in ACTIVE:
                it.job.pause()
                it.status = "paused"
                self._save(it)

    # ---------- ภายใน ----------
    def _fill(self):
        free = self.settings["max_active"] - self.active_count()
        for it in sorted(self.items.values(), key=lambda x: x.id):
            if free <= 0:
                break
            if it.status == "queued":
                if it.kind == "video":
                    it.job.rate = self.settings["speed_limit"]
                it.job.start()
                it.status = it.job.status
                it.error = it.job.error
                it._hist.clear()
                self._save(it)
                self.changed.emit(it.id)
                free -= 1

    def _save(self, it, full=True):
        row = {"status": it.status, "done": it.done, "size": it.size, "name": it.name,
               "path": it.path, "error": it.error, "finished": it.finished}
        if full and it.job is not None:
            row["state"] = it.job.state()
        self.history.update(it.id, **row)

    def tick(self):
        now = time.monotonic()
        save_state = now - self._last_save > 3
        for it in list(self.items.values()):
            job = it.job
            if job is None or it.status not in ACTIVE:
                continue
            if it.kind == "torrent":
                job.poll()
                if job.title and it.name != job.title:
                    it.name = job.title
            it.done, it.size = job.done_bytes, job.size
            if it.kind == "video" and job.path:
                it.name = os.path.basename(job.path)
            it._hist.append((now, it.done))
            while len(it._hist) > 2 and now - it._hist[0][0] > 3:
                it._hist.popleft()
            t0, d0 = it._hist[0]
            if now - t0 >= 0.5:
                it.speed = max(0.0, (it.done - d0) / (now - t0))
            if job.status != it.status:
                it.status, it.error = job.status, job.error
                it.speed = 0
                if it.status == "done":
                    it.finished = time.time()
                    it.done = it.size = max(it.size, it.done)
                self._save(it)
                self.changed.emit(it.id)
                if it.status == "done":
                    self.finished.emit(it.id)
                continue
            if save_state:
                self._save(it, full=it.kind == "http")
            self.changed.emit(it.id)
        if save_state:
            self._last_save = now
        self._fill()
        busy = any(it.status in ACTIVE + ("queued",) for it in self.items.values())
        if self._busy and not busy:
            self.queue_empty.emit()
        self._busy = busy
