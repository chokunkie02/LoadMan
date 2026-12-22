"""ตัวโหลด HTTP หลายท่อน โหลดต่อได้ จำกัดความเร็วได้ ไม่พึ่ง Qt"""
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

CHUNK = 64 * 1024
MIN_SPLIT = 1024 * 1024          # ท่อนที่เหลือน้อยกว่านี้ไม่แบ่งต่อ
TIMEOUT = 20
MAX_TRIES = 6
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
PARTS = os.path.join(os.environ.get("LOADMAN_HOME") or os.path.join(os.environ.get("APPDATA", "."), "LoadMan"), "parts")
BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class RateLimiter:
    """ถังโทเคนกลาง ใช้ร่วมทุกไฟล์ rate = ไบต์ต่อวินาที (0 = ไม่จำกัด)"""

    def __init__(self, rate=0):
        self.rate = rate
        self._lock = threading.Lock()
        self._tokens = 0.0
        self._last = time.monotonic()

    def set_rate(self, rate):
        with self._lock:
            self.rate = rate
            self._tokens = 0.0
            self._last = time.monotonic()

    def consume(self, n):
        if self.rate <= 0:
            return
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self._tokens + (now - self._last) * self.rate, self.rate * 0.25)
            self._last = now
            self._tokens -= n
            wait = -self._tokens / self.rate if self._tokens < 0 else 0
        if wait > 0:
            time.sleep(wait)


@dataclass
class Info:
    url: str
    filename: str
    size: int            # -1 = ไม่รู้ขนาด
    resumable: bool
    content_type: str = ""


def safe_name(name):
    name = BAD_CHARS.sub("_", name).strip(" .")
    return name[:180] or "download"


def _filename(resp, url):
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*\s*=\s*([^']*)'[^']*'([^;]+)", cd, re.I)
    if m:
        return safe_name(urllib.parse.unquote(m.group(2).strip().strip('"'), m.group(1) or "utf-8"))
    m = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;]+)', cd, re.I)
    if m:
        raw = (m.group(1) or m.group(2)).strip()
        try:
            raw = raw.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        return safe_name(raw)
    path = urllib.parse.urlparse(resp.geturl() or url).path
    return safe_name(urllib.parse.unquote(os.path.basename(path)))


def _request(url, headers, start=None, end=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity"}
    h.update(headers or {})
    if start is not None:
        h["Range"] = f"bytes={start}-" + ("" if end is None else str(end))
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=TIMEOUT)


def probe(url, headers=None):
    """ถามเซิร์ฟเวอร์ว่าไฟล์ชื่ออะไร ใหญ่เท่าไร แบ่งท่อนได้ไหม"""
    with _request(url, headers, 0, 0) as r:
        ctype = r.headers.get("Content-Type", "").split(";")[0].strip()
        name = _filename(r, url)
        if r.status == 206:
            m = re.search(r"/(\d+)", r.headers.get("Content-Range", ""))
            size = int(m.group(1)) if m else -1
            return Info(url, name, size, size > 0, ctype)
        size = int(r.headers.get("Content-Length") or -1)
        return Info(url, name, size, False, ctype)


def unique_path(path):
    if not os.path.exists(path) and not os.path.exists(path + ".lmpart"):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base} ({i}){ext}") or os.path.exists(f"{base} ({i}){ext}.lmpart"):
        i += 1
    return f"{base} ({i}){ext}"


class Segment:
    __slots__ = ("start", "end", "pos")

    def __init__(self, start, end, pos=None):
        self.start, self.end = start, end
        self.pos = start if pos is None else pos

    @property
    def left(self):
        return self.end - self.pos + 1


class Download:
    """งานโหลดหนึ่งไฟล์ status: queued / downloading / paused / done / error

    แบบ IDM: ถ้ายังไม่รู้ขนาด (size=-1, ยังไม่ probe) สายแรกจะขอไฟล์ตั้งแต่ไบต์ 0 แล้วใช้คำตอบนั้น
    ทั้งเป็นข้อมูลไฟล์ (self.info) และเป็นท่อนแรกเลย จากนั้นค่อยแบ่งท่อนที่เหลือให้สายอื่นมาช่วย
    path ใส่ทีหลังได้ (ตอนผู้ใช้กดเริ่มโหลด) ระหว่างนั้นเขียนลง tmp
    """

    def __init__(self, url, path=None, size=-1, resumable=False, headers=None,
                 connections=8, limiter=None, segs=None, tmp=None, probed=None):
        self.url = url
        self.path = path
        self.size = size
        self.resumable = resumable
        self.headers = dict(headers or {})
        self.connections = connections
        self.limiter = limiter or RateLimiter()
        self.segs = [Segment(*s) for s in segs] if segs else []
        self.tmp = tmp or (path + ".lmpart" if path else None)
        self.probed = probed if probed is not None else (size > 0 or bool(segs) or resumable)
        self.info = None
        self.status = "queued"
        self.error = ""
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._worker_err = None
        self._first = None          # คำตอบของสายแรก ใช้ต่อเป็นท่อนแรก

    # ---------- ข้อมูลให้ UI ----------
    @property
    def done_bytes(self):
        with self._lock:
            return sum(s.pos - s.start for s in self.segs)

    def seg_view(self):
        """[(start, end, pos)] ไว้วาดแถบท่อน"""
        with self._lock:
            return [(s.start, s.end, s.pos) for s in self.segs]

    def active_count(self):
        with self._lock:
            return sum(1 for s in self.segs if s.left > 0) if self.status == "downloading" else 0

    def state(self):
        with self._lock:
            return {"url": self.url, "path": self.path, "size": self.size,
                    "resumable": self.resumable, "headers": self.headers, "tmp": self.tmp,
                    "segs": [[s.start, s.end, s.pos] for s in self.segs]}

    # ---------- ควบคุม ----------
    def start(self):
        if self.status in ("downloading", "done"):
            return
        self._stop.clear()
        self.status, self.error = "downloading", ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def pause(self):
        self._stop.set()
        if self._thread:
            self._thread.join()
        if self.status == "downloading":
            self.status = "paused"

    def wait(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    def remove_temp(self):
        try:
            if self.tmp:
                os.remove(self.tmp)
        except OSError:
            pass

    def set_path(self, path):
        """ผู้ใช้เลือกชื่อ/ที่เก็บแล้ว ถ้าโหลดเสร็จไปก่อนแล้วก็ย้ายไฟล์ให้เลย"""
        with self._lock:
            self.path = path
            finished = self.status == "done" and self.tmp and os.path.exists(self.tmp)
        if finished:
            self._finalize()

    # ---------- ภายใน ----------
    def _plan(self):
        if self.size <= 0 or not self.resumable:
            self.segs = [Segment(0, self.size - 1 if self.size > 0 else 2 ** 62)]
            return
        n = max(1, min(self.connections, self.size // MIN_SPLIT or 1))
        step = self.size // n
        self.segs = [Segment(i * step, (i + 1) * step - 1 if i < n - 1 else self.size - 1)
                     for i in range(n)]

    def _open_first(self):
        """สายแรก: ขอทั้งไฟล์ตั้งแต่ไบต์ 0 อ่านข้อมูลไฟล์จาก header แล้วเก็บคำตอบไว้โหลดต่อ"""
        r = _request(self.url, self.headers, 0)
        ctype = r.headers.get("Content-Type", "").split(";")[0].strip()
        name = _filename(r, self.url)
        if r.status == 206:
            m = re.search(r"/(\d+)", r.headers.get("Content-Range", ""))
            size = int(m.group(1)) if m else -1
            resumable = size > 0
        else:
            size = int(r.headers.get("Content-Length") or -1)
            resumable = False
        with self._lock:
            self.size, self.resumable, self.probed = size, resumable, True
            self.segs = [Segment(0, size - 1 if size > 0 else 2 ** 62)]
        self.info = Info(self.url, name, size, resumable, ctype)
        self._first = r

    def _split(self):
        """แบ่งท่อนที่เหลือเยอะที่สุดครึ่งหนึ่ง ให้ท่อนที่ว่างแล้วไปช่วย"""
        with self._lock:
            busy = [s for s in self.segs if s.left > 0]
            if not busy:
                return None
            big = max(busy, key=lambda s: s.left)
            if big.left < 2 * MIN_SPLIT:
                return None
            mid = big.pos + big.left // 2
            new = Segment(mid, big.end)
            big.end = mid - 1
            self.segs.append(new)
            self.segs.sort(key=lambda s: s.start)
            return new

    def _worker(self, seg, resp=None):
        tries = 0
        while not self._stop.is_set() and seg.left > 0:
            try:
                if resp is not None:
                    pass                                   # ใช้สายแรกที่เปิดค้างไว้
                elif self.resumable:
                    resp = _request(self.url, self.headers, seg.pos, seg.end)
                    if resp.status != 206:
                        resp.close()
                        raise IOError("เซิร์ฟเวอร์ไม่ยอมโหลดต่อจากกลางไฟล์")
                else:
                    resp = _request(self.url, self.headers)
                    seg.pos = seg.start = 0
                with resp, open(self.tmp, "r+b") as f:
                    f.seek(seg.pos)
                    while not self._stop.is_set():
                        with self._lock:
                            want = seg.left
                        if want <= 0:
                            break
                        chunk = resp.read(min(CHUNK, want))
                        if not chunk:
                            if self.size <= 0:          # ไม่รู้ขนาด: จบไฟล์แล้ว
                                with self._lock:
                                    seg.end = seg.pos - 1
                                    self.size = seg.pos
                                break
                            raise IOError("การเชื่อมต่อขาดก่อนครบท่อน")
                        self.limiter.consume(len(chunk))
                        f.write(chunk)
                        tries = 0
                        with self._lock:
                            seg.pos += len(chunk)
            except (OSError, urllib.error.URLError) as e:
                tries += 1
                fatal = (isinstance(e, urllib.error.HTTPError) and 400 <= e.code < 500
                         and e.code not in (408, 429))    # ลิงก์ผิด/หมดอายุ ลองซ้ำก็ไม่หาย
                if fatal or tries >= MAX_TRIES or not self.resumable:
                    self._worker_err = str(e)
                    self._stop.set()
                    return
                self._stop.wait(min(2 ** tries, 15))
            finally:
                resp = None

    def _spawn(self, workers, seg, resp=None):
        t = threading.Thread(target=self._worker, args=(seg, resp), daemon=True)
        workers[id(seg)] = t
        t.start()

    def _run(self):
        try:
            self._worker_err = None
            if not self.probed:
                self._open_first()
            elif not self.segs:
                self._plan()
            if not self.tmp:
                os.makedirs(PARTS, exist_ok=True)
                self.tmp = os.path.join(PARTS, f"{time.time_ns()}.lmpart")
            if not os.path.exists(self.tmp):
                os.makedirs(os.path.dirname(self.tmp) or ".", exist_ok=True)
                with open(self.tmp, "wb") as f:
                    if self.size > 0:
                        f.truncate(self.size)
                with self._lock:
                    for s in self.segs:      # ไฟล์ชั่วคราวหาย ต้องเริ่มใหม่
                        s.pos = s.start
            workers = {}
            first, self._first = self._first, None
            if first is not None:
                self._spawn(workers, self.segs[0], first)
            else:
                for s in [s for s in self.segs if s.left > 0][:self.connections]:
                    self._spawn(workers, s)
            while workers and not self._stop.is_set():
                # ท่อนที่ยังไม่มีคนทำ (เช่นตอนโหลดต่อมีท่อนมากกว่าจำนวนสาย) แล้วค่อยแบ่งท่อนใหม่
                with self._lock:
                    idle = [s for s in self.segs if s.left > 0 and id(s) not in workers]
                while len(workers) < self.connections and (idle or self.resumable):
                    s = idle.pop(0) if idle else self._split()
                    if s is None:
                        break
                    self._spawn(workers, s)
                time.sleep(0.05)
                for k, t in list(workers.items()):
                    if not t.is_alive():
                        del workers[k]
            for t in workers.values():
                t.join()
            if self._worker_err:
                self.status, self.error = "error", self._worker_err
                return
            if self._stop.is_set():
                self.status = "paused"
                return
            with self._lock:
                has_path = bool(self.path)
            if has_path:
                self._finalize()             # ย้ายไฟล์ก่อน ค่อยบอกว่าเสร็จ (คิวจะได้เห็น path จริง)
            self.status = "done"
        except Exception as e:  # noqa: BLE001 — งานโหลดต้องไม่ทำแอปล่ม
            if self._first is not None:
                self._first.close()
                self._first = None
            self.status, self.error = "error", str(e)

    def _finalize(self):
        final = self.path
        if os.path.exists(final):
            final = unique_path(final)
        os.makedirs(os.path.dirname(final) or ".", exist_ok=True)
        shutil.move(self.tmp, final)          # ข้ามไดรฟ์ได้
        self.path = final
