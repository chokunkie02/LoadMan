"""เทสต์ extension กับเบราว์เซอร์จริง (โปรไฟล์ชั่วคราว ไม่แตะโปรไฟล์ของผู้ใช้)

3 กรณีต่อเบราว์เซอร์:
  auto  แอปเปิดอยู่ → แอปต้องได้ลิงก์และเปิดกล่องข้อมูลไฟล์ภายใน 2 วินาที, เบราว์เซอร์ไม่ได้โหลดเอง
  alt   กด Alt ตอนคลิก → แอปต้องไม่ได้ลิงก์, เบราว์เซอร์โหลดเอง
  off   ปิดแอป → เบราว์เซอร์โหลดเอง
ใช้: python tests/ext_test.py chrome|edge|brave [กรณี...]
"""
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
EXT = os.path.join(ROOT, "extension")
BROWSERS = {
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "brave": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
}
PORT = 8765
FILE = os.urandom(3 * 1024 * 1024)
HITS = []

PAGES = {
    "/auto.html": "<a id=a href='/files/test.zip'>file</a><script>"
                  "setTimeout(()=>document.getElementById('a').click(),1500)</script>",
    "/alt.html": "<a id=a href='/files/test.zip'>file</a><script>setTimeout(()=>{const a="
                 "document.getElementById('a');a.dispatchEvent(new MouseEvent('mousedown',"
                 "{bubbles:true,altKey:true}));a.click();},1500)</script>",
}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in PAGES:
            body = PAGES[self.path].encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
        elif self.path.startswith("/files/test.zip"):
            HITS.append((time.time(), self.headers.get("User-Agent", "")[:40]))
            body = FILE
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="test.zip"')
        else:
            self.send_error(404)
            return
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass


def start_app(home):
    env = {**os.environ, "LOADMAN_HOME": home}
    p = subprocess.Popen([PY, os.path.join(ROOT, "app", "main.py"), "--tray"], env=env)
    for _ in range(50):
        try:
            import urllib.request
            req = urllib.request.Request("http://127.0.0.1:47821/ping", headers={"X-LoadMan": "1"})
            urllib.request.urlopen(req, timeout=1)
            return p
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("แอปไม่ขึ้น")


def run_browser(name, page, dl_dir, wait=9):
    prof = tempfile.mkdtemp(prefix=f"lm-{name}-")
    os.makedirs(os.path.join(prof, "Default"))
    with open(os.path.join(prof, "Default", "Preferences"), "w") as f:
        json.dump({"download": {"default_directory": dl_dir, "prompt_for_download": False,
                                "directory_upgrade": True}}, f)
    args = [BROWSERS[name], f"--user-data-dir={prof}", f"--load-extension={EXT}",
            f"--disable-extensions-except={EXT}",
            "--disable-features=DisableLoadExtensionCommandLineSwitch",
            "--no-first-run", "--no-default-browser-check", "--disable-sync",
            f"http://127.0.0.1:{PORT}{page}"]
    b = subprocess.Popen(args)
    time.sleep(wait)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(b.pid)], capture_output=True)
    time.sleep(1)
    shutil.rmtree(prof, ignore_errors=True)


def app_events(home):
    try:
        with open(os.path.join(home, "loadman.log"), encoding="utf-8") as f:
            return [ln.split(" ", 2) for ln in f.read().splitlines()]
    except OSError:
        return []


def case(name, kind):
    home = tempfile.mkdtemp(prefix="lm-home-")
    dl = tempfile.mkdtemp(prefix="lm-bdl-")
    HITS.clear()
    app = start_app(home) if kind != "off" else None
    try:
        run_browser(name, "/alt.html" if kind == "alt" else "/auto.html", dl)
    finally:
        if app:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], capture_output=True)
    ev = app_events(home)
    got = [e for e in ev if e[1] == "browser"]
    win = [e for e in ev if e[1] == "window" and e[2] == "FileInfoDialog"]
    files = [f for f in os.listdir(dl) if f.endswith(".zip")]
    if kind == "auto":
        ok = bool(got and win and HITS) and not files
        delay = float(win[0][0]) - HITS[0][0] if win and HITS else -1
        detail = f"แอปได้ลิงก์={bool(got)} เปิดกล่องหลังเบราว์เซอร์ขอไฟล์ {delay:.2f}s เบราว์เซอร์โหลดเอง={bool(files)}"
        ok = ok and 0 <= delay <= 2
    else:
        ok = not got and bool(files)
        detail = f"แอปได้ลิงก์={bool(got)} เบราว์เซอร์โหลดเอง={files}"
    print(f"{name:7} {kind:5} {'ผ่าน' if ok else 'ไม่ผ่าน'}  {detail}", flush=True)
    return ok


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    name = sys.argv[1]
    kinds = sys.argv[2:] or ["auto", "alt", "off"]
    results = [case(name, k) for k in kinds]
    srv.shutdown()
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
