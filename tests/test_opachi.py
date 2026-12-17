import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import opachi

VID = "ABCDEFGHIJK"
URL = "https://www.youtube.com/watch?v=" + VID
LINK = "https://dl.ytdwn.site/m/api/v2/request/download?uid=test-uid"
NOOP = lambda *args: None

class Response:
    def __init__(self, code=200, data=None, headers=None, chunks=None):
        self.status_code = code
        self.data = data
        self.headers = headers or {}
        self.chunks = chunks
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def iter_content(self, n):
        yield from self.chunks if self.chunks is not None else [json.dumps(self.data).encode()]

class ClientTests(unittest.TestCase):
    def client(self, responses, key="fake-test-key"):
        self.t = 1.0
        self.request = Mock(side_effect=responses)
        def sleep(n): self.t += n
        return opachi.OpachiClient(key, request=self.request, clock=lambda:self.t, sleep=sleep)

    def test_audio_request_poll_finish(self):
        c = self.client([Response(202,{"uid":"test-uid"}), Response(data={"state":"PROCESSING"}), Response(data={"state":"FINISH","downloadUrl":LINK,"title":"Sample"})])
        self.assertEqual(c.prepare(VID,"mp3","320",60,NOOP),(LINK,"Sample"))
        self.assertEqual(self.request.call_count,3)
        create = self.request.call_args_list[0]
        self.assertEqual(create.args, ("POST",opachi.BASE_URL+"/request"))
        self.assertEqual(create.kwargs["json"], {"id":VID,"type":"audio","container":"m4a"})
        self.assertEqual(create.kwargs["headers"]["X-RapidAPI-Key"],"fake-test-key")
        self.assertEqual(create.kwargs["headers"]["X-RapidAPI-Host"],opachi.API_HOST)
        self.assertFalse(create.kwargs["allow_redirects"])
        for req in self.request.call_args_list[1:]:
            self.assertEqual(req.args,("GET",opachi.BASE_URL+"/request/status"))
            self.assertEqual(req.kwargs["params"],{"uid":"test-uid"})
        self.assertGreaterEqual(self.t,4.0)

    def test_video_request(self):
        c=self.client([Response(data={"uid":"test-uid"}),Response(data={"state":"FINISH","downloadUrl":LINK})])
        self.assertEqual(c.prepare(VID,"video","720",60,NOOP),(LINK,VID))
        self.assertEqual(self.request.call_args_list[0].kwargs["json"],{"id":VID,"type":"merged","quality":"720","container":"mp4"})

    def test_terminal_errors_no_retries(self):
        for state in ("ERROR","EXPIRED"):
            c=self.client([Response(data={"uid":"test-uid"}),Response(data={"state":state})])
            with self.assertRaises(opachi.OpachiError):
                c.prepare(VID,"mp3","192",60,NOOP)
            self.assertEqual(self.request.call_count,2)
        for code in (400,401,402,403,404,422,500,302):
            c=self.client([Response(code,{"message":"fake-test-key"}),Response(data={})])
            with self.assertRaises(opachi.OpachiError) as error:
                c.prepare(VID,"mp3","192",60,NOOP)
            self.assertEqual(self.request.call_count,1)
            self.assertNotIn("fake-test-key",str(error.exception))

    def test_429_cooldown(self):
        c=self.client([Response(429,headers={"Retry-After":"120"}),Response(data={})])
        for _ in range(2):
            with self.assertRaisesRegex(opachi.OpachiError,"quota or request limit"):
                c.prepare(VID,"mp3","128",60,NOOP)
        self.assertEqual(self.request.call_count,1)

    def test_missing_secret_invalid_id_and_uid(self):
        c=self.client([],key="")
        with self.assertRaisesRegex(opachi.OpachiError,"not configured"):
            c.prepare(VID,"mp3","128",60,NOOP)
        self.assertEqual(self.request.call_count,0)
        c=self.client([])
        with self.assertRaises(opachi.OpachiError):
            c.prepare("bad","video","360",60,NOOP)
        self.assertEqual(self.request.call_count,0)
        c=self.client([Response(data={"uid":""})])
        with self.assertRaisesRegex(opachi.OpachiError,"valid preparation job"):
            c.prepare(VID,"mp3","192",60,NOOP)

    def test_timeout_and_unsafe_url(self):
        c=self.client([Response(data={"uid":"test-uid"}),Response(data={"state":"PROCESSING"})])
        with self.assertRaisesRegex(opachi.OpachiError,"timed out"):
            c.prepare(VID,"mp3","192",4,NOOP)
        c=self.client([Response(data={"uid":"test-uid"}),Response(data={"state":"FINISH","downloadUrl":"https://evil.example/file"})])
        with self.assertRaises(opachi.OpachiError):
            c.prepare(VID,"mp3","192",60,NOOP)

class MediaTests(unittest.TestCase):
    def test_url_validation(self):
        self.assertEqual(opachi.checked_url(LINK),LINK)
        for link in ("https://ytdwn.site.evil.com/a","https://127.0.0.1/a","https://ytdwn.site@localhost/a","http://ytdwn.site/a","https://ytdwn.site:81/a"):
            with self.assertRaises(opachi.OpachiError):
                opachi.checked_url(link)

    def test_media_request_does_not_forward_secret(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(opachi.requests,"get",return_value=Response(chunks=[b"sample"],headers={"Content-Length":"6"})) as get:
            out=Path(tmp)/"out"
            opachi.fetch_media(LINK,out,1000,time.monotonic()+20)
            self.assertEqual(out.read_bytes(),b"sample")
            self.assertNotIn("X-RapidAPI-Key",get.call_args.kwargs["headers"])
            self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_unsafe_redirect_or_denial_or_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            for res in (Response(302,headers={"Location":"http://127.0.0.1/secret"}),Response(403),Response(200,headers={"Content-Length":"1001"})):
                with patch.object(opachi.requests,"get",return_value=res) as get:
                    with self.assertRaises(opachi.OpachiError):
                        opachi.fetch_media(LINK,out,1000,time.monotonic()+20)
                    self.assertEqual(get.call_count,1)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_real_conversion_with_local_gateway_fixtures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            m4a=root/"fixture.m4a"
            mp4=root/"fixture.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:duration=2","-c:a","aac",str(m4a)],check=True)
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=blue:s=320x180:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest",str(mp4)],check=True)
            for mode,quality in [("mp3","192"),("video","720")]:
                src=m4a if mode=="mp3" else mp4
                def fake_download(url,dest,max_bytes,deadline): shutil.copyfile(src,dest)
                client=Mock()
                client.prepare.return_value=(LINK,"Sample")
                with patch.object(opachi,"fetch_media",fake_download):
                    result=opachi.convert_media(client,URL,mode,quality,root,max_bytes=1024*1024,max_duration=10,deadline=time.monotonic()+30,notify=NOOP)
                self.assertTrue(result.is_file())
                streams,duration=opachi.probe(result,time.monotonic()+10,10)
                self.assertTrue(any(s["codec_type"]=="audio" and (mode=="video" or s["codec_name"]=="mp3") for s in streams))
                if mode=="video":
                    self.assertTrue(any(s["codec_type"]=="video" for s in streams))
                self.assertGreater(duration,1.8)
                self.assertEqual(client.prepare.call_count,1)
                self.assertEqual(client.prepare.call_args.args[0],VID)

if __name__ == "__main__":
    unittest.main()
