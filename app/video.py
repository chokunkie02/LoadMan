"""วิดีโอ/เสียงผ่าน yt-dlp (เรียกเป็นโปรแกรมแยก)"""
import json
import os
import re
import shutil
import subprocess
import threading

from . import relay

NO_WINDOW = 0x08000000
# MP3: ใส่ปก (ตัดเป็นสี่เหลี่ยมจัตุรัสแบบปกเพลง) + ชื่อเพลง/ศิลปิน; MP4: ใส่ปก + ข้อมูลคลิป
SQUARE = ("ThumbnailsConvertor+ffmpeg_o:-c:v mjpeg -vf "
          "crop=\"'if(gt(ih,iw),iw,ih)':'if(gt(iw,ih),ih,iw)'\"")
TAGS = ["--embed-metadata", "--embed-thumbnail", "--convert-thumbnails", "jpg"]


def fmt_args(fmt, height=0):
    if fmt == "mp3":
        return ["-x", "--audio-format", "mp3", "--audio-quality", "0", *TAGS, "--ppa", SQUARE]
    # ความละเอียดมาก่อน แล้วค่อยเลือก H.264/AAC ถ้ามีที่ความละเอียดเดียวกัน (เปิดได้ทุกเครื่อง)
    res = f"res:{int(height)}" if height else "res"
    return ["-f", "bv*+ba/b", "-S", f"{res},vcodec:h264,acodec:aac",
            "--merge-output-format", "mp4", *TAGS]


def _fsize(f):
    return f.get("filesize") or f.get("filesize_approx") or 0


def qualities(data):
    """[(ข้อความ, fmt, height)] จากข้อมูลคลิป เรียงจากชัดสุด พร้อมขนาดโดยประมาณ"""
    fmts = data.get("formats") or []
    audio = [f for f in fmts if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    best_a = max(audio, key=lambda f: (f.get("ext") == "m4a", f.get("abr") or 0), default=None)
    a_size = _fsize(best_a) if best_a else 0
    heights = {}
    for f in fmts:
        h = f.get("height")
        if not h or f.get("vcodec") in (None, "none"):
            continue
        s = _fsize(f) + (a_size if f.get("acodec") in (None, "none") else 0)
        prefer = f.get("ext") == "mp4"
        old = heights.get(h)
        if old is None or (prefer, s) > old:
            heights[h] = (prefer, s)
    out = []
    for i, h in enumerate(sorted(heights, reverse=True)):
        size = heights[h][1]
        label = f"{h}p" + (" (ชัดสุด)" if i == 0 else "")
        if size:
            label += f"  ·  ~{size / 1048576:.0f} MB"
        out.append((label, "mp4", 0 if i == 0 else h))
    if not out:
        out.append(("วิดีโอ MP4 (ชัดสุด)", "mp4", 0))
    mp3 = "เสียง MP3 + ปกเพลง"
    if a_size:
        mp3 += f"  ·  ~{a_size / 1048576:.0f} MB"
    out.append((mp3, "mp3", 0))
    return out


GENERIC = [("ชัดสุด", "mp4", 0), ("1080p", "mp4", 1080), ("720p", "mp4", 720),
           ("480p", "mp4", 480), ("360p", "mp4", 360), ("เสียง MP3 + ปกเพลง", "mp3", 0)]
PROGRESS = re.compile(r"^LMP (\S+) (\S+) (\S+)")


def ytdlp_path():
    return shutil.which("yt-dlp") or "yt-dlp"


def _run(args, timeout=60):
    p = subprocess.run([ytdlp_path(), *args], capture_output=True, timeout=timeout,
                       creationflags=NO_WINDOW, env={**os.environ, "PYTHONUTF8": "1"})
    out = p.stdout.decode("utf-8", "replace")
    if p.returncode != 0 and not out.strip():
        err = p.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(err[-1] if err else "yt-dlp ทำงานไม่สำเร็จ")
    return out


DIRECT = re.compile(r"(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$", re.I)


def net_args(url):
    """เว็บที่ yt-dlp ต้องเลียนแบบเบราว์เซอร์ (Instagram, TikTok ฯลฯ) ให้วิ่งผ่านตัวส่งต่อในเครื่อง
    YouTube ต่อตรงได้อยู่แล้ว เลยไม่ต้อง"""
    host = re.sub(r"^[a-z]+://", "", url, flags=re.I).split("/", 1)[0].split(":", 1)[0]
    if DIRECT.search(host) or os.environ.get("LOADMAN_NO_RELAY"):
        return []
    return ["--proxy", relay.url()]


def looks_like_playlist(url):
    return "list=" in url or "/playlist" in url


def info(url, playlist=False):
    """คืน dict จาก yt-dlp -J; ถ้า playlist=True คืนรายการคลิป (แบบเร็ว ไม่ดึงรายละเอียดทีละคลิป)"""
    args = [*net_args(url), "-J", "--flat-playlist" if playlist else "--no-playlist", url]
    return json.loads(_run(args, timeout=120))


def update():
    """อัปเดต yt-dlp: ให้มันอัปเดตตัวเองก่อน (yt-dlp -U) ไม่ได้ค่อยใช้ winget
    (ถ้าเคย -U มาแล้ว winget จะไม่ยอมแทนไฟล์ เพราะมองว่าไฟล์ถูกแก้)"""
    path = ytdlp_path()
    p = subprocess.run([path, "-U"], capture_output=True, timeout=600, creationflags=NO_WINDOW)
    text = (p.stdout + p.stderr).decode("utf-8", "replace")
    if p.returncode != 0:
        p = subprocess.run(["winget", "upgrade", "--id", "yt-dlp.yt-dlp", "-e", "--silent", "--force",
                            "--accept-source-agreements", "--accept-package-agreements"],
                           capture_output=True, timeout=600, creationflags=NO_WINDOW)
        text += (p.stdout + p.stderr).decode("utf-8", "replace")
    ver = subprocess.run([path, "--version"], capture_output=True, creationflags=NO_WINDOW)
    return p.returncode, ver.stdout.decode().strip(), text


class VideoJob:
    """งานโหลดวิดีโอหนึ่งคลิป หยุด = ปิดโปรแกรม, โหลดต่อ = รันใหม่ (yt-dlp ต่อไฟล์ .part เอง)"""
    kind = "video"

    def __init__(self, url, folder, fmt="mp4", title="", path="", rate=0, height=0):
        self.url, self.folder, self.fmt = url, folder, fmt
        self.height = height
        self.title = title
        self.path = path
        self.rate = rate
        self.status = "queued"
        self.error = ""
        self.size = -1
        self._done_stages = 0
        self._cur = 0
        self._cur_total = 0
        self._proc = None
        self._thread = None
        self._stopped = False
        self.phase = ""          # "" / convert

    @property
    def done_bytes(self):
        return self._done_stages + self._cur

    def state(self):
        return {"url": self.url, "folder": self.folder, "fmt": self.fmt, "title": self.title,
                "height": self.height}

    def start(self):
        if self.status in ("downloading", "done"):
            return
        self.status, self.error, self._stopped = "downloading", "", False
        self._done_stages = self._cur = self._cur_total = 0
        self.phase = ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def pause(self):
        self._stopped = True
        p = self._proc
        if p and p.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                           capture_output=True, creationflags=NO_WINDOW)
        if self._thread:
            self._thread.join(10)
        if self.status == "downloading":
            self.status = "paused"

    def wait(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    def _run(self):
        os.makedirs(self.folder, exist_ok=True)
        args = [ytdlp_path(), "--no-playlist", "--newline", "--progress", "--no-mtime",
                "--encoding", "utf-8", "-N", "8", "-P", self.folder,
                "-o", "%(title).150B.%(ext)s",
                "--progress-template",
                "download:LMP %(progress.downloaded_bytes)s %(progress.total_bytes)s "
                "%(progress.total_bytes_estimate)s",
                "--print", "after_move:LMF %(filepath)s", *fmt_args(self.fmt, self.height)]
        if self.rate > 0:
            args += ["-r", str(int(self.rate))]
        args += net_args(self.url)
        args.append(self.url)
        last_err = ""
        try:
            self._proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                          creationflags=NO_WINDOW,
                                          env={**os.environ, "PYTHONUTF8": "1"})
            for raw in self._proc.stdout:
                line = raw.decode("utf-8", "replace").strip()
                m = PROGRESS.match(line)
                if m:
                    done = int(float(m.group(1))) if m.group(1) != "NA" else 0
                    total = m.group(2) if m.group(2) != "NA" else m.group(3)
                    total = int(float(total)) if total != "NA" else 0
                    if done < self._cur and self._cur_total:   # เริ่มไฟล์ใหม่ (เสียงต่อจากภาพ)
                        self._done_stages += self._cur_total
                    self._cur, self._cur_total = done, total
                    self.size = self._done_stages + total if total else -1
                elif line.startswith(("[ExtractAudio]", "[Merger]", "[VideoConvertor]",
                                      "[EmbedThumbnail]", "[Metadata]")):
                    self.phase = "convert"
                elif line.startswith("LMF "):
                    self.path = line[4:].strip()
                elif line.startswith("ERROR"):
                    last_err = line[6:].strip()
            code = self._proc.wait()
            self._proc.stdout.close()
            if self._stopped:
                self.status = "paused"
            elif code == 0 and self.path:
                try:
                    self.size = os.path.getsize(self.path)
                except OSError:
                    pass
                self._done_stages, self._cur = self.size, 0
                self.status = "done"
            else:
                err = last_err or f"yt-dlp จบด้วยรหัส {code}"
                if "403" in err or "Sign in to confirm" in err or "PO Token" in err:
                    err = "เว็บไม่ยอมให้โหลด: yt-dlp อาจเก่าเกินไป ลองกด อัปเดต yt-dlp ในเมนูข้างนาฬิกา"
                self.status, self.error = "error", err
        except Exception as e:  # noqa: BLE001
            self.status, self.error = "error", str(e)
