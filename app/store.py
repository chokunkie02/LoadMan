"""ค่าตั้ง (JSON) และประวัติ (SQLite) ใน %APPDATA%\\LoadMan"""
import json
import os
import sqlite3
import threading
import time

HOME = os.environ.get("LOADMAN_HOME") or os.path.join(os.environ.get("APPDATA", "."), "LoadMan")
os.makedirs(HOME, exist_ok=True)

CATEGORIES = [  # (โฟลเดอร์, ชื่อไทย, นามสกุล)
    ("Video", "วิดีโอ", "mp4 mkv avi mov wmv flv webm m4v 3gp ts mpg mpeg"),
    ("Music", "เพลง", "mp3 m4a aac wav flac ogg wma opus"),
    ("Compressed", "ไฟล์บีบอัด", "zip rar 7z tar gz bz2 xz iso"),
    ("Programs", "โปรแกรม", "exe msi msix appx apk bat"),
    ("Documents", "เอกสาร", "pdf doc docx xls xlsx ppt pptx txt epub csv"),
    ("Other", "อื่นๆ", ""),
]
CAT_TH = {c[0]: c[1] for c in CATEGORIES}

DEFAULTS = {
    "base_dir": os.path.join(os.path.expanduser("~"), "Downloads"),
    "connections": 8,
    "max_active": 3,
    "speed_limit": 0,          # ไบต์/วินาที 0 = ไม่จำกัด
    "intercept": True,
    "autostart": True,
    "extensions": ("zip rar 7z gz iso exe msi apk mp4 mkv avi mov webm mp3 m4a flac wav "
                   "pdf docx xlsx pptx torrent"),
    "schedule": {"enabled": False, "start": "02:00", "stop": "", "days": [0, 1, 2, 3, 4, 5, 6],
                 "after": "none"},
}


def category_of(name):
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    for folder, _, exts in CATEGORIES:
        if ext and ext in exts.split():
            return folder
    return "Other"


class Settings:
    def __init__(self, path=None):
        self.path = path or os.path.join(HOME, "settings.json")
        self.data = json.loads(json.dumps(DEFAULTS))
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            self.data.update({k: v for k, v in saved.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def ext_list(self):
        return [e.lower().lstrip(".") for e in self.data["extensions"].split() if e.strip()]

    def folder_for(self, name):
        return os.path.join(self.data["base_dir"], category_of(name))


class History:
    """ตาราง items: เก็บทุกงานจนกว่าผู้ใช้จะลบเอง"""

    COLS = ("id", "kind", "url", "name", "path", "size", "done", "status", "category",
            "added", "finished", "state", "error")

    def __init__(self, path=None):
        self.db = sqlite3.connect(path or os.path.join(HOME, "history.db"), check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute("""CREATE TABLE IF NOT EXISTS items(
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, url TEXT, name TEXT, path TEXT,
            size INTEGER, done INTEGER, status TEXT, category TEXT, added REAL, finished REAL,
            state TEXT, error TEXT)""")
        self.db.commit()

    def add(self, **row):
        row.setdefault("added", time.time())
        row["state"] = json.dumps(row.get("state") or {}, ensure_ascii=False)
        keys = [k for k in row if k in self.COLS]
        with self.lock:
            cur = self.db.execute(
                f"INSERT INTO items({','.join(keys)}) VALUES({','.join('?' * len(keys))})",
                [row[k] for k in keys])
            self.db.commit()
            return cur.lastrowid

    def update(self, item_id, **row):
        if "state" in row:
            row["state"] = json.dumps(row["state"], ensure_ascii=False)
        keys = [k for k in row if k in self.COLS and k != "id"]
        with self.lock:
            self.db.execute(f"UPDATE items SET {','.join(k + '=?' for k in keys)} WHERE id=?",
                            [row[k] for k in keys] + [item_id])
            self.db.commit()

    def delete(self, item_id):
        with self.lock:
            self.db.execute("DELETE FROM items WHERE id=?", (item_id,))
            self.db.commit()

    def all(self):
        with self.lock:
            rows = self.db.execute(f"SELECT {','.join(self.COLS)} FROM items ORDER BY id").fetchall()
        out = []
        for r in rows:
            d = dict(zip(self.COLS, r))
            d["state"] = json.loads(d["state"] or "{}")
            out.append(d)
        return out
