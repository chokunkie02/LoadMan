"""เทสต์ทอร์เรนต์กับ Debian netinst จริง: โหลดครบ, hash ตรงกับ SHA256SUMS ทางการ, หยุดแชร์เมื่อเสร็จ
ใช้: python tests/test_torrent.py <โฟลเดอร์ชั่วคราว>"""
import hashlib
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import torrent  # noqa: E402

BASE = "https://cdimage.debian.org/debian-cd/current/amd64/"
NAME = "debian-13.8.0-amd64-netinst.iso"


def main(work):
    os.makedirs(work, exist_ok=True)
    tfile = os.path.join(work, NAME + ".torrent")
    urllib.request.urlretrieve(BASE + "bt-cd/" + NAME + ".torrent", tfile)
    sums = urllib.request.urlopen(BASE + "iso-cd/SHA256SUMS", timeout=30).read().decode()
    want = next(ln.split()[0] for ln in sums.splitlines() if ln.endswith(NAME))
    name, size = torrent.file_name(tfile)
    print(f"{name} {size / 1e6:.0f} MB", flush=True)

    job = torrent.TorrentJob(tfile, os.path.join(work, "dl"), os.path.join(work, "meta"), name)
    job.start()
    t0, last = time.time(), 0
    while job.status == "downloading" and time.time() - t0 < 1800:
        job.poll()
        time.sleep(0.5)
        if time.time() - last > 15:
            last = time.time()
            print(f"  {job.done_bytes / 1e6:.0f}/{job.size / 1e6:.0f} MB peers={job.peers}", flush=True)
    took = time.time() - t0
    print(f"status={job.status} {took:.0f}s error={job.error!r}")
    left = len(torrent.session().get_torrents())
    print(f"ทอร์เรนต์ที่ยังแชร์อยู่ในเซสชัน: {left}")
    h = hashlib.sha256()
    with open(job.path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    ok = job.status == "done" and h.hexdigest() == want and left == 0
    print("hash ตรง" if h.hexdigest() == want else "hash ไม่ตรง")
    print("ผ่าน" if ok else "ไม่ผ่าน")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
