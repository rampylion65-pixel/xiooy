import io
import time
import unittest
import zipfile
import xml.etree.ElementTree as ET
from unittest.mock import patch
import app
import yt_dlp

URL = "https://www.youtube.com/watch?v=ABCDEFGHIJK"
PLAYLIST = "https://www.youtube.com/playlist?list=PL123456789abcdef"
class SiteTests(unittest.TestCase):
    def setUp(self):
        self.c = app.app.test_client()
        self.c.testing = True

    def test_pages_and_sitemap(self):
        self.assertEqual(len(app.ARTICLES), 24)
        paths = ["/", "/mp3", "/thumbnail", "/playlist", "/blog", "/founder", "/privacy", "/terms"] + ["/blog/" + a["slug"] for a in app.ARTICLES]
        for path in paths:
            r = self.c.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertIn(('href="'+app.SITE+path+'"').encode(), r.data)
        sitemap = ET.fromstring(self.c.get("/sitemap.xml").data)
        ns = {"s":"http://www.sitemaps.org/schemas/sitemap/0.9"}
        self.assertEqual({node.text for node in sitemap.findall("s:url/s:loc",ns)}, {app.SITE+p for p in paths})
        self.assertIn(b"Disallow: /api/", self.c.get("/robots.txt").data)
        self.assertIn(b"Trader Pasang", self.c.get("/founder").data)

    def test_urls(self):
        urls = [URL, "https://youtu.be/ABCDEFGHIJK?si=123", "https://youtube.com/shorts/ABCDEFGHIJK", "https://m.youtube.com/watch?v=ABCDEFGHIJK&list=PL123456789"]
        for u in urls:
            self.assertEqual(app.parse_url(u,"mp3"),(URL,"ABCDEFGHIJK"))
        for u in ["https://youtube.com.evil.com/watch?v=ABCDEFGHIJK","http://127.0.0.1/watch?v=ABCDEFGHIJK", "file:///etc/passwd","https://youtube.com:8080/watch?v=ABCDEFGHIJK","https://user@youtube.com/watch?v=ABCDEFGHIJK", "https://www.youtube.com/redirect?q=http://localhost"]:
            with self.assertRaises(ValueError):
                app.parse_url(u,"video")
        self.assertEqual(app.parse_url(PLAYLIST,"playlist")[0],PLAYLIST)

    def test_validation(self):
        defaults = dict(url=URL,mode="video",quality="720",authorized=True)
        for bad in [dict(authorized=False),dict(mode=[]),dict(quality="999"),dict(url="http://localhost"),dict(url=None)]:
            self.assertEqual(self.c.post("/api/start",json={**defaults,**bad}).status_code,400)
        self.assertEqual(self.c.get("/api/status/unknown").status_code,404)
        self.assertEqual(self.c.get("/api/file/unknown").status_code,404)

    def test_commands(self):
        for mode,quality in [("mp3","192"),("video","720"),("playlist","128")]:
            cmd = app.command_for(PLAYLIST if mode=="playlist" else URL,mode,quality,app.JOBS_DIR)
            parsed = yt_dlp.parse_options(cmd[3:])
            self.assertTrue(parsed.ydl_opts)
            self.assertIn("--ignore-config",cmd)
            self.assertIn("--no-cache-dir",cmd)

    def test_background_results(self):
        def fake(job_id,url,mode,quality,work):
            if mode == "video":
                (work/"sample.mp4").write_bytes(b"test mp4")
            else:
                (work/"001_sample.mp3").write_bytes(b"test mp3")
                if mode == "playlist":
                    (work/"002_sample.mp3").write_bytes(b"test mp3 two")
        with patch.object(app,"run_download",fake):
            for mode,quality in [("video","720"),("mp3","192"),("playlist","192"),("mp3","128"),("mp3","320")]:
                r = self.c.post("/api/start",json=dict(url=PLAYLIST if mode=="playlist" else URL,mode=mode,quality=quality,authorized=True))
                self.assertEqual(r.status_code,202)
                job = r.json["job"]
                for _ in range(100):
                    state = self.c.get("/api/status/"+job).json
                    if state["state"] in {"ready","error"}:
                        break
                    time.sleep(.01)
                self.assertEqual(state["state"],"ready",state)
                self.assertNotIn("path",state)
                self.assertEqual(state["progress"],100)
                with self.c.get("/api/file/"+job) as result:
                    self.assertEqual(result.status_code,200)
                    if mode=="playlist":
                        with zipfile.ZipFile(io.BytesIO(result.data)) as z:
                            self.assertEqual(z.namelist(),["001_sample.mp3","002_sample.mp3"])
                    else:
                        self.assertIn(b"test", result.data)

    def test_thumbnail(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,*args): return b"\xff\xd8fakejpg"
        class Opener:
            def open(self,req,timeout):
                assert req.full_url == "https://i.ytimg.com/vi/ABCDEFGHIJK/hqdefault.jpg"
                return FakeResponse()
        with patch.object(app,"build_opener",return_value=Opener()):
            for _ in range(17):
                r=self.c.post("/api/thumbnail",json=dict(url=URL,quality="hqdefault",authorized=True))
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.mimetype,"image/jpeg")
                self.assertEqual(r.data,b"\xff\xd8fakejpg")
                r.close()

    def test_diagnostics(self):
        self.assertIn("player response", app.classify_download_failure(["ERROR: Failed to extract any player response"]))
        self.assertIn("network", app.classify_download_failure(["WARNING: Read timed out", "ERROR: Failed to extract any player response"]))
        self.assertIn("refused", app.classify_download_failure(["ERROR: HTTP Error 403: Forbidden"]))
        self.assertIn("requires access", app.classify_download_failure(["ERROR: Sign in to confirm you're not a bot"]))
        self.assertNotIn("secret", app.safe_log_line("ERROR https://example.com/?token=secret"))

    def test_subprocess_diagnostics(self):
        import tempfile, sys
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            cmd = [sys.executable, "-c", "import sys; print('WARNING: Unable to download API page: Read timed out', flush=True); print('ERROR: Failed to extract any player response', flush=True); sys.exit(1)"]
            with patch.object(app, "command_for", return_value=cmd):
                with self.assertLogs(level="WARNING") as logs:
                    with self.assertRaisesRegex(RuntimeError, "network or timeout"):
                        app.run_download("test-job", URL, "mp3", "192", Path(tmp))
                self.assertTrue(any("Read timed out" in line for line in logs.output))

    def test_busy_capacity(self):
        import threading
        start=threading.Event()
        release=threading.Event()
        def hold(job_id,url,mode,quality,work):
            start.set()
            if not release.wait(3): raise RuntimeError("Test timed out")
            (work/"sample.mp3").write_bytes(b"test mp3")
        with patch.object(app,"run_download",hold):
            payload=dict(url=URL, mode="mp3", quality="192", authorized=True)
            first=self.c.post("/api/start",json=payload)
            self.assertEqual(first.status_code,202)
            self.assertTrue(start.wait(2))
            try:
                second=self.c.post("/api/start",json=payload)
                self.assertEqual(second.status_code,503)
                self.assertIn("processing",second.json["error"])
            finally:
                release.set()
            for _ in range(100):
                state=self.c.get("/api/status/"+first.json["job"]).json
                if state["state"] in {"ready","error"}: break
                time.sleep(.01)
            self.assertEqual(state["state"],"ready")

if __name__ == "__main__":
    unittest.main()
