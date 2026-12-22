"""HTTP บน 127.0.0.1 ให้ extension ส่งลิงก์มา

กันเว็บอื่นแอบสั่ง: ต้องมี header X-LoadMan และถ้ามี Origin ต้องเป็นของ extension เราเท่านั้น
(id ตายตัวเพราะใส่ key ไว้ใน manifest) และ Host ต้องเป็น 127.0.0.1 กัน DNS rebinding
"""
import http.server
import json
import os
import threading

from PySide6.QtCore import QObject, Signal

PORT = int(os.environ.get("LOADMAN_PORT") or 47821)   # extension ใช้ 47821; เปลี่ยนได้เฉพาะตอนเทสต์
EXT_ID = "ckehkjamcgpgplidlflampmapcaghcio"
ORIGIN = f"chrome-extension://{EXT_ID}"
VERSION = "1.0"


class Bridge(QObject):
    """ส่งคำขอจาก thread ของเซิร์ฟเวอร์เข้าไปที่ UI"""
    download = Signal(dict)
    video = Signal(dict)


def make_handler(bridge, settings):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _allowed(self):
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin")
            return (host in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
                    and self.headers.get("X-LoadMan") == "1"
                    and (origin is None or origin == ORIGIN))

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if self.headers.get("Origin") == ORIGIN:
                self.send_header("Access-Control-Allow-Origin", ORIGIN)
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self._send(403, {"ok": False})

        def do_GET(self):
            if not self._allowed():
                return self._send(403, {"ok": False})
            if self.path == "/ping":
                return self._send(200, {"ok": True, "app": "LoadMan", "version": VERSION,
                                        "intercept": settings["intercept"],
                                        "exts": settings.ext_list()})
            self._send(404, {"ok": False})

        def do_POST(self):
            if not self._allowed():
                return self._send(403, {"ok": False})
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 1 << 20)
                data = json.loads(self.rfile.read(n) or b"{}")
                url = str(data.get("url", ""))
                if not url.startswith(("http://", "https://", "magnet:")):
                    raise ValueError("bad url")
            except (ValueError, TypeError):
                return self._send(400, {"ok": False})
            if self.path == "/download":
                bridge.download.emit(data)
            elif self.path == "/video":
                bridge.video.emit(data)
            else:
                return self._send(404, {"ok": False})
            self._send(200, {"ok": True})

    return H


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def start(bridge, settings):
    """คืน server หรือ None ถ้าพอร์ตถูกใช้อยู่"""
    try:
        srv = Server(("127.0.0.1", PORT), make_handler(bridge, settings))
    except OSError:
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
