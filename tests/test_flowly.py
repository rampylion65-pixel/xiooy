import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import flowly

VIDEO = "https://www.youtube.com/watch?v=ABCDEFGHIJK"
LINK = "https://rr1.example.googlevideo.com/videoplayback?sig=temporary"
DATA = {"success": True, "video_title": "Sample", "duration": 2, "downloads": [
    {"quality": "1080p", "ext": "mp4", "url": LINK, "filesize": 100},
    {"quality": "720p", "ext": "mp4", "url": LINK, "filesize": 100},
    {"quality": "360p", "ext": "mp4", "url": LINK, "filesize": 100},
    {"quality": "Audio 128kbps", "ext": "m4a", "url": LINK, "filesize": 50},
]}

class Response:
    def __init__(self, code, data=DATA, headers=None):
        self.status_code = code
        self.headers = headers or {}
        self.data = data
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def iter_content(self, n):
        yield json.dumps(self.data).encode()

class PoolTests(unittest.TestCase):
    def pool(self, codes, keys=("test-key-1","test-key-2","test-key-3","test-key-4"), authorized=True):
        self.post = Mock(side_effect=[Response(c) for c in codes])
        self.t = 1.0
        return flowly.FlowlyPool(keys, authorized, lambda: self.t, self.post)
    def lookup(self, pool): return pool.lookup(VIDEO, time.monotonic()+60)
    def sent_keys(self): return [call.kwargs["headers"]["Authorization"] for call in self.post.call_args_list]
    def test_rotation_and_cooldown(self):
        p = self.pool([402,402,402,200,200,200])
        self.assertEqual(self.lookup(p), DATA)
        self.assertEqual(self.lookup(p), DATA)
        self.assertEqual(self.sent_keys(), ["Bearer test-key-"+str(i) for i in (1,2,3,4,4)])
        self.t += 1801
        self.lookup(p)
        self.assertEqual(self.sent_keys()[-1], "Bearer test-key-1")
        for call in self.post.call_args_list:
            self.assertEqual(call.args[0], flowly.ENDPOINT)
            self.assertEqual(call.kwargs["data"], {"url": VIDEO})
            self.assertFalse(call.kwargs["allow_redirects"])
    def test_exhaustion(self):
        p = self.pool([402]*4+[200])
        with self.assertRaisesRegex(flowly.FlowlyError,"quota"):
            self.lookup(p)
        with self.assertRaisesRegex(flowly.FlowlyError,"quota"):
            self.lookup(p)
        self.assertEqual(self.post.call_count,4)
        self.t += 1801
        self.assertEqual(self.lookup(p),DATA)
    def test_no_rotation_for_access_denial_or_invalid_or_server_error(self):
        for code in (400,401,403,404,429,500,302):
            p = self.pool([code,200])
            with self.assertRaises(flowly.FlowlyError) as result:
                self.lookup(p)
            self.assertEqual(self.post.call_count,1)
            self.assertNotIn("test-key",str(result.exception))
            if code == 429:
                with self.assertRaisesRegex(flowly.FlowlyError,"rate-limiting"):
                    self.lookup(p)
                self.assertEqual(self.post.call_count,1)
    def test_retry_after_and_unique_keys(self):
        self.post = Mock(side_effect=[Response(402,headers={"Retry-After":"3600"}),Response(200),Response(200),Response(200)])
        self.t=1.0
        p=flowly.FlowlyPool(("a","a","b"),True,lambda:self.t,self.post)
        self.lookup(p)
        self.t += 1801
        self.lookup(p)
        self.t += 1800
        self.lookup(p)
        self.assertEqual(self.sent_keys(),["Bearer a","Bearer b","Bearer b","Bearer a"])
    def test_no_keys_or_authorization(self):
        for keys,auth in [((),True),(("a","b"),False)]:
            p=self.pool([],keys,auth)
            with self.assertRaises(flowly.FlowlyError):
                self.lookup(p)
            self.assertEqual(self.post.call_count,0)

class MediaTests(unittest.TestCase):
    def test_url_validation(self):
        self.assertEqual(flowly.checked_url(LINK),LINK)
        for link in ("https://googlevideo.com.evil.com/a","https://127.0.0.1/a","https://googlevideo.com@localhost/a","http://googlevideo.com/a","https://googlevideo.com:81/a"):
            with self.assertRaises(flowly.FlowlyError):
                flowly.checked_url(link)
    def test_rank(self):
        self.assertEqual(flowly.rank_formats(DATA["downloads"],"video","720",1000)[0]["quality"],"720p")
        self.assertEqual(flowly.rank_formats(DATA["downloads"],"video","480",1000)[0]["quality"],"360p")
        self.assertEqual(flowly.rank_formats(DATA["downloads"],"mp3","320",1000)[0]["ext"],"m4a")
        self.assertEqual(flowly.rank_formats(DATA["downloads"],"video","720",20),[])
    def test_media_host_denial(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(flowly.requests,"get",return_value=Response(403)) as get:
            with self.assertRaisesRegex(flowly.FlowlyError,"refused"):
                flowly.fetch_media(LINK,Path(tmp)/"out",1000,time.monotonic()+20)
            self.assertEqual(get.call_count,1)
            self.assertNotIn("Authorization",get.call_args.kwargs["headers"])
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_real_conversion_with_local_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            m4a=root/"fixture.m4a"
            mp4=root/"fixture.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:duration=2","-c:a","aac",str(m4a)],check=True)
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=blue:s=320x180:d=2","-c:v","libx264","-pix_fmt","yuv420p",str(mp4)],check=True)
            for mode,quality in [("mp3","192"),("video","720")]:
                def fake_download(url,dest,max_bytes,deadline):
                    src=m4a if mode=="mp3" or dest.name=="flowly_audio.bin" else mp4
                    shutil.copyfile(src,dest)
                pool=Mock()
                pool.lookup.return_value=DATA
                with patch.object(flowly,"fetch_media",fake_download):
                    output=flowly.convert_media(pool,VIDEO,mode,quality,root,max_bytes=1024*1024,max_duration=10,deadline=time.monotonic()+30,notify=lambda *args:None)
                self.assertTrue(output.is_file())
                streams,duration=flowly.probe(output,time.monotonic()+10,10)
                self.assertTrue(any(s["codec_type"]=="audio" for s in streams))
                if mode=="video":
                    self.assertTrue(any(s["codec_type"]=="video" for s in streams))
                self.assertGreater(duration,1.8)
                self.assertEqual(pool.lookup.call_count,1)

if __name__ == "__main__":
    unittest.main()
