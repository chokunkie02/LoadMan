"""เทสต์วิดีโอกับ YouTube จริง (ต้องต่อเน็ต) คลิปสั้น 19 วินาที"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import video  # noqa: E402

CLIP = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
SEARCH_PLAYLISTS = "https://www.youtube.com/results?search_query=lofi&sp=EgIQAw%253D%253D"


class VideoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="lm-vid-")

    def run_job(self, fmt):
        job = video.VideoJob(CLIP, self.dir, fmt, "Me at the zoo")
        job.start()
        seen = 0
        while job.status == "downloading":
            time.sleep(0.3)
            seen = max(seen, job.done_bytes)
        self.assertEqual(job.status, "done", job.error)
        self.assertTrue(job.path.endswith("." + fmt), job.path)
        self.assertGreater(os.path.getsize(job.path), 50_000)
        print(f"\n  {fmt}: {os.path.basename(job.path)} {os.path.getsize(job.path) / 1e6:.2f} MB"
              f" (เห็นความคืบหน้า {seen} ไบต์)")
        return job

    def test_info(self):
        d = video.info(CLIP)
        self.assertEqual(d["id"], "jNQXAC9IVRw")
        self.assertTrue(d["title"])

    def test_mp4(self):
        self.run_job("mp4")

    def test_mp3(self):
        self.run_job("mp3")

    def test_playlist_listing(self):
        found = video.info(SEARCH_PLAYLISTS, playlist=True)
        lists = [e for e in found["entries"] if "list=" in (e.get("url") or "")]
        self.assertTrue(lists, "หา playlist ตัวอย่างไม่เจอ")
        url = lists[0]["url"]
        self.assertTrue(video.looks_like_playlist(url))
        pl = video.info(url, playlist=True)
        entries = [e for e in pl["entries"] if e]
        print(f"\n  playlist: {pl.get('title')} มี {len(entries)} คลิป")
        self.assertGreater(len(entries), 1)
        self.assertTrue(entries[0].get("title"))

    def test_pause_resume(self):
        job = video.VideoJob(CLIP, os.path.join(self.dir, "pr"), "mp4", "zoo", rate=150_000)
        job.start()
        time.sleep(4)
        job.pause()
        self.assertEqual(job.status, "paused")
        job.rate = 0
        job.start()
        job.wait(120)
        self.assertEqual(job.status, "done", job.error)
        self.assertTrue(os.path.exists(job.path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
