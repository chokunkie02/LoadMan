"""ทอร์เรนต์ผ่าน libtorrent: ส่งข้อมูลกลับตามปกติระหว่างโหลด หยุดแชร์ทันทีเมื่อเสร็จ"""
import hashlib
import os
import urllib.parse

_session = None
_rate = 0


def session():
    global _session
    if _session is None:
        import libtorrent as lt
        _session = lt.session({
            "listen_interfaces": "0.0.0.0:6881,[::]:6881",
            "enable_dht": True, "enable_lsd": True, "enable_upnp": True, "enable_natpmp": True,
            "download_rate_limit": _rate, "upload_rate_limit": 0,
            "user_agent": "LoadMan/1.0",
        })
    return _session


def set_rate(rate):
    global _rate
    _rate = int(rate)
    if _session is not None:
        _session.apply_settings({"download_rate_limit": _rate})


def magnet_name(uri):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(uri).query)
    return (q.get("dn") or [""])[0]


def file_name(path):
    import libtorrent as lt
    ti = lt.torrent_info(path)
    return ti.name(), ti.total_size()


class TorrentJob:
    kind = "torrent"

    def __init__(self, source, folder, meta_dir, title=""):
        """source = magnet: หรือ path ของไฟล์ .torrent"""
        self.source, self.folder, self.meta_dir = source, folder, meta_dir
        self.title = title
        self.status = "queued"
        self.error = ""
        self.size = -1
        self._done = 0
        self._h = None
        self.peers = 0

    @property
    def path(self):
        return os.path.join(self.folder, self.title) if self.title else self.folder

    @property
    def done_bytes(self):
        return self._done

    def state(self):
        return {"source": self.source, "folder": self.folder, "title": self.title}

    def start(self):
        if self.status in ("downloading", "done"):
            return
        import libtorrent as lt
        try:
            os.makedirs(self.folder, exist_ok=True)
            if self.source.startswith("magnet:"):
                p = lt.parse_magnet_uri(self.source)
            else:
                p = lt.add_torrent_params()
                p.ti = lt.torrent_info(self.source)
            p.save_path = self.folder
            p.flags &= ~lt.torrent_flags.auto_managed
            p.flags &= ~lt.torrent_flags.paused
            self._h = session().add_torrent(p)
            self.status, self.error = "downloading", ""
        except Exception as e:  # noqa: BLE001
            self.status, self.error = "error", str(e)

    def _drop(self):
        if self._h is not None:
            try:
                session().remove_torrent(self._h)
            except Exception:  # noqa: BLE001
                pass
            self._h = None

    def pause(self):
        self._drop()
        if self.status == "downloading":
            self.status = "paused"

    def poll(self):
        """เรียกจากคิวทุกครึ่งวินาที"""
        if self._h is None or self.status != "downloading":
            return
        s = self._h.status()
        for a in session().pop_alerts():
            # tracker ใดตัวหนึ่งต่อไม่ได้ถือเป็นเรื่องปกติ นับเฉพาะปัญหาของตัวไฟล์
            if type(a).__name__ in ("torrent_error_alert", "file_error_alert"):
                self.error = a.message()
        if s.has_metadata:
            if not self.title:
                self.title = s.name
            self.size = s.total_wanted
            self._keep_meta()
        self._done = s.total_wanted_done
        self.peers = s.num_peers
        if s.has_metadata and s.total_wanted > 0 and s.total_wanted_done >= s.total_wanted:
            self._drop()                 # หยุดแชร์ทันทีเมื่อโหลดครบ
            self.status = "done"

    def _keep_meta(self):
        """เก็บ .torrent ไว้ ถ้าเริ่มจาก magnet ครั้งหน้าจะได้ไม่ต้องรอ metadata"""
        if not self.source.startswith("magnet:"):
            return
        import libtorrent as lt
        os.makedirs(self.meta_dir, exist_ok=True)
        dst = os.path.join(self.meta_dir,
                           hashlib.sha1(self.source.encode()).hexdigest()[:16] + ".torrent")
        ti = self._h.torrent_file()
        if ti is None:
            return
        with open(dst, "wb") as f:
            f.write(lt.bencode(lt.create_torrent(ti).generate()))
        self.source = dst
