"""ตัวส่งต่อในเครื่องสำหรับ yt-dlp"""
import socket
import threading
import unittest
from unittest import mock

from app import relay

REAL = socket.create_connection


def _connect(req):
    host, port = relay.url().rsplit(":", 1)
    s = REAL(("127.0.0.1", int(port)), timeout=5)
    s.sendall(req)
    return s


class RelayTest(unittest.TestCase):
    def test_connect_passes_bytes_both_ways(self):
        echo = socket.socket()
        echo.bind(("127.0.0.1", 0))
        echo.listen(1)

        def serve():
            c, _ = echo.accept()
            c.sendall(c.recv(100).upper())
            c.close()
        threading.Thread(target=serve, daemon=True).start()
        port = echo.getsockname()[1]
        # ตัวส่งต่อยอมแค่ 443/80 → แอบชี้ 443 ไปที่ echo server ในเทสต์
        with mock.patch("app.relay.socket.create_connection",
                        lambda addr, timeout=None: REAL(("127.0.0.1", port), timeout=timeout)):
            s = _connect(b"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
            self.assertIn(b"200", s.recv(100))
            s.sendall(b"hello relay")
            self.assertEqual(s.recv(100), b"HELLO RELAY")
        s.close()

    def test_rejects_non_connect_and_other_ports(self):
        for req in (b"GET http://example.com/ HTTP/1.1\r\n\r\n",
                    b"CONNECT example.com:22 HTTP/1.1\r\n\r\n"):
            s = _connect(req)
            self.assertIn(b"403", s.recv(100))
            s.close()

    def test_same_relay_reused_and_youtube_direct(self):
        from app import video
        self.assertEqual(relay.url(), relay.url())
        self.assertEqual(video.net_args("https://www.youtube.com/watch?v=x"), [])
        self.assertEqual(video.net_args("https://www.tiktok.com/@a/video/1")[0], "--proxy")


if __name__ == "__main__":
    unittest.main()
