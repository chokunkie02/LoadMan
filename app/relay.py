"""ตัวส่งต่อ (CONNECT proxy) ในเครื่อง ให้ yt-dlp ใช้กับเว็บอย่าง Instagram / TikTok

ทำไมต้องมี: บางเครื่องมีไดรเวอร์กรองเน็ตที่ทิ้งการเชื่อมต่อ TLS แบบมี ECH
ซึ่ง yt-dlp ใช้ตอนเลียนแบบ Chrome รุ่นใหม่ — โดยไม่ทิ้งถ้าส่งต่อผ่านโปรแกรมนี้
รับเฉพาะจาก 127.0.0.1 และเฉพาะคำสั่ง CONNECT ไปพอร์ต 443/80
"""
import socket
import threading

_lock = threading.Lock()
_relay = None


def _pipe(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d:
                break
            b.sendall(d)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def _handle(c):
    r = None
    try:
        c.settimeout(20)
        req = b""
        while b"\r\n\r\n" not in req:
            d = c.recv(4096)
            if not d or len(req) > 16384:
                return c.close()
            req += d
        parts = req.split(b"\r\n", 1)[0].split()
        host, _, port = parts[1].decode().rpartition(":") if len(parts) == 3 else ("", "", "")
        if parts[0] != b"CONNECT" or port not in ("443", "80") or not host:
            c.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return c.close()
        r = socket.create_connection((host.strip("[]"), int(port)), timeout=20)
        r.settimeout(None)
        c.settimeout(None)
        c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
    except OSError:
        try:
            c.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
        except OSError:
            pass
        c.close()
        if r:
            r.close()
        return
    threading.Thread(target=_pipe, args=(c, r), daemon=True).start()
    _pipe(r, c)
    c.close()
    r.close()


def _serve(sock):
    while True:
        try:
            c, _ = sock.accept()
        except OSError:
            return
        threading.Thread(target=_handle, args=(c,), daemon=True).start()


def url():
    """เปิดตัวส่งต่อ (ครั้งเดียวต่อแอป) แล้วคืนที่อยู่ให้ใส่ --proxy"""
    global _relay
    with _lock:
        if _relay is None:
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            s.listen(64)
            threading.Thread(target=_serve, args=(s,), daemon=True).start()
            _relay = s
        return f"http://127.0.0.1:{_relay.getsockname()[1]}"
