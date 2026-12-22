"""เทสต์ตัวโหลดกับเซิร์ฟเวอร์จำลองในเครื่อง (ไม่ออกเน็ต)"""
import hashlib
import http.server
import os
import re
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.engine import Download, RateLimiter, probe  # noqa: E402

DATA = {}            # path -> bytes
THROTTLE = {}        # path -> bytes/s ต่อสาย


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        body = DATA.get(path)
        if body is None:
            self.send_error(404)
            return
        rng = self.headers.get("Range")
        start, end = 0, len(body) - 1
        if rng and not path.startswith("/norange"):
            m = re.match(r"bytes=(\d+)-(\d*)", rng)
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else len(body) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(end - start + 1))
        if path.endswith(".html"):
            self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Disposition", "attachment; filename=\"test.bin\"; "
                         "filename*=UTF-8''%E0%B9%84%E0%B8%9F%E0%B8%A5%E0%B9%8C%E0%B8%97%E0%B8%94"
                         "%E0%B8%AA%E0%B8%AD%E0%B8%9A.bin")
        self.end_headers()
        rate = THROTTLE.get(path, 0)
        pos, step = start, 32 * 1024
        t0 = time.monotonic()
        try:
            while pos <= end:
                n = min(step, end - pos + 1)
                self.wfile.write(body[pos:pos + n])
                pos += n
                if rate:
                    ahead = (pos - start) / rate - (time.monotonic() - t0)
                    if ahead > 0:
                        time.sleep(ahead)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            pass


class Srv(http.server.ThreadingHTTPServer):
    daemon_threads = True


def sha(b):
    return hashlib.sha256(b).hexdigest()


def file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        DATA["/big.bin"] = os.urandom(100 * 1024 * 1024)
        DATA["/slow.bin"] = os.urandom(16 * 1024 * 1024)
        DATA["/norange.bin"] = os.urandom(3 * 1024 * 1024)
        DATA["/limit.bin"] = os.urandom(10 * 1024 * 1024)
        THROTTLE["/slow.bin"] = 1024 * 1024
        cls.srv = Srv(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.dir = tempfile.mkdtemp(prefix="lm-test-")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def get(self, name, conns=8, limiter=None):
        info = probe(self.base + name)
        d = Download(info.url, os.path.join(self.dir, name.strip("/")), info.size,
                     info.resumable, connections=conns, limiter=limiter)
        return info, d

    def test_probe_thai_name(self):
        info = probe(self.base + "/big.bin")
        self.assertEqual(info.filename, "ไฟล์ทดสอบ.bin")
        self.assertEqual(info.size, len(DATA["/big.bin"]))
        self.assertTrue(info.resumable)

    def test_100mb_hash(self):
        _, d = self.get("/big.bin")
        d.start(); d.wait()
        self.assertEqual(d.status, "done", d.error)
        self.assertEqual(file_sha(d.path), sha(DATA["/big.bin"]))
        os.remove(d.path)

    def test_speed_8_vs_1(self):
        _, d1 = self.get("/slow.bin", conns=1)
        t = time.monotonic(); d1.start(); d1.wait(); one = time.monotonic() - t
        os.remove(d1.path)
        _, d8 = self.get("/slow.bin", conns=8)
        t = time.monotonic(); d8.start(); d8.wait(); eight = time.monotonic() - t
        self.assertEqual(file_sha(d8.path), sha(DATA["/slow.bin"]))
        os.remove(d8.path)
        print(f"\n  1 สาย {one:.1f}s  8 สาย {eight:.1f}s  เร็วขึ้น {one / eight:.1f} เท่า")
        self.assertGreaterEqual(one / eight, 4)

    def test_resume_after_restart(self):
        lim = RateLimiter(8 * 1024 * 1024)
        _, d = self.get("/big.bin", limiter=lim)
        d.start()
        while d.done_bytes < 30 * 1024 * 1024:
            time.sleep(0.05)
        d.pause()
        self.assertEqual(d.status, "paused")
        st = d.state()
        got = d.done_bytes
        # จำลองปิดแอปแล้วเปิดใหม่: สร้างงานใหม่จาก state ที่บันทึกไว้
        d2 = Download(st["url"], st["path"], st["size"], st["resumable"], segs=st["segs"])
        self.assertEqual(d2.done_bytes, got)
        d2.start(); d2.wait()
        self.assertEqual(d2.status, "done", d2.error)
        self.assertEqual(file_sha(d2.path), sha(DATA["/big.bin"]))
        os.remove(d2.path)

    def test_instant_start_like_idm(self):
        """ไม่ probe ก่อน: สายแรกได้ข้อมูลไฟล์และเริ่มโหลดทันที แล้วค่อยแบ่งท่อนเพิ่ม ใส่ path ทีหลัง"""
        lim = RateLimiter(20 * 1024 * 1024)
        d = Download(self.base + "/big.bin", limiter=lim)
        t0 = time.monotonic()
        d.start()
        while d.info is None and d.status == "downloading":
            time.sleep(0.01)
        first_info = time.monotonic() - t0
        while d.done_bytes == 0:
            time.sleep(0.01)
        first_byte = time.monotonic() - t0
        self.assertEqual(d.info.filename, "ไฟล์ทดสอบ.bin")
        self.assertEqual(d.info.size, len(DATA["/big.bin"]))
        time.sleep(0.5)
        self.assertGreater(len(d.seg_view()), 1, "ต้องแบ่งท่อนเพิ่มระหว่างโหลด")
        path = os.path.join(self.dir, "instant", "ไฟล์ทดสอบ.bin")
        d.set_path(path)                 # ผู้ใช้กดเริ่มโหลดทีหลัง
        d.wait()
        self.assertEqual(d.status, "done", d.error)
        self.assertEqual(d.path, path)
        self.assertEqual(file_sha(path), sha(DATA["/big.bin"]))
        print(f"\n  รู้ข้อมูลไฟล์ {first_info * 1000:.0f} ms, ได้ไบต์แรก {first_byte * 1000:.0f} ms,"
              f" สูงสุด {max(len(d.seg_view()), 1)} ท่อน")
        os.remove(path)

    def test_finish_before_user_clicks(self):
        """ไฟล์เล็กโหลดเสร็จก่อนผู้ใช้กด → พอใส่ path ไฟล์ต้องย้ายไปที่นั้น"""
        d = Download(self.base + "/norange.bin")
        d.start(); d.wait()
        self.assertEqual(d.status, "done", d.error)
        path = os.path.join(self.dir, "late.bin")
        d.set_path(path)
        self.assertEqual(file_sha(path), sha(DATA["/norange.bin"]))
        os.remove(path)

    def test_no_range_server(self):
        info, d = self.get("/norange.bin")
        self.assertFalse(info.resumable)
        d.start(); d.wait()
        self.assertEqual(d.status, "done", d.error)
        self.assertEqual(file_sha(d.path), sha(DATA["/norange.bin"]))
        os.remove(d.path)

    def test_speed_limit(self):
        rate = 2 * 1024 * 1024
        _, d = self.get("/limit.bin", limiter=RateLimiter(rate))
        t = time.monotonic(); d.start(); d.wait(); took = time.monotonic() - t
        self.assertEqual(d.status, "done", d.error)
        real = len(DATA["/limit.bin"]) / took
        print(f"\n  ตั้ง 2.00 MB/s ได้จริง {real / 1048576:.2f} MB/s")
        self.assertLess(abs(real - rate) / rate, 0.10)
        os.remove(d.path)

    def test_existing_name_gets_number(self):
        p = os.path.join(self.dir, "norange.bin")
        open(p, "wb").close()
        _, d = self.get("/norange.bin")
        d.start(); d.wait()
        self.assertTrue(d.path.endswith("norange (1).bin"), d.path)
        os.remove(d.path); os.remove(p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
