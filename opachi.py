"""Opachi's documented v2 RapidAPI media adapter. No credential leaves the API host."""
import json
import logging
import math
import os
import re
import subprocess
import threading
import time
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlsplit, urljoin

import requests

API_HOST = "youtube-mp4-mp3-downloader.p.rapidapi.com"
BASE_URL = "https://" + API_HOST + "/api/v2"
MEDIA_DOMAINS = ("ytdwn.site", "googlevideo.com")
API_RESPONSE_BYTES = 1024 * 1024
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,mp3,matroska,webm,ogg,aac"

class OpachiError(RuntimeError):
    pass

def retry_seconds(headers, default=60):
    raw = headers.get("Retry-After", "")
    try:
        seconds = int(raw)
    except (ValueError, TypeError):
        try:
            seconds = math.ceil(parsedate_to_datetime(raw).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            return default
    return max(1, seconds)

class OpachiClient:
    def __init__(self, key, *, request=requests.request, clock=time.monotonic, sleep=time.sleep):
        self.key = (key or "").strip()
        self.request = request
        self.clock = clock
        self.sleep = sleep
        self.cooldown_until = 0
        self.lock = threading.Lock()

    @classmethod
    def from_environment(cls):
        return cls(os.getenv("RAPIDAPI_KEY", ""))

    def call(self, method, path, deadline, **params):
        if not self.key:
            raise OpachiError("The media provider is not configured. Please contact the site operator.")
        with self.lock:
            if self.clock() < self.cooldown_until:
                raise OpachiError("The media provider quota or request limit has been reached. Please try again later.")
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise OpachiError("The media preparation timed out. Try a shorter video.")
            headers = {"X-RapidAPI-Key": self.key, "X-RapidAPI-Host": API_HOST, "Accept": "application/json"}
            try:
                with self.request(method, BASE_URL + path, headers=headers, timeout=(min(8,remaining),min(30,remaining)),
                                  stream=True, allow_redirects=False, **params) as response:
                    code = response.status_code
                    logging.info("Opachi %s: HTTP %d", "create" if method == "POST" else "status", code)
                    if code == 429:
                        self.cooldown_until = self.clock() + retry_seconds(response.headers)
                        raise OpachiError("The media provider quota or request limit has been reached. Please try again later.")
                    if code == 401:
                        raise OpachiError("The media provider credentials need attention. Please contact the site operator.")
                    if code == 403:
                        raise OpachiError("The media provider denied this request. Check the API subscription or try again later.")
                    if code in (402, 404, 400, 422):
                        if code == 402:
                            raise OpachiError("The media provider requires additional quota or billing. Please contact the site operator.")
                        raise OpachiError("The media provider could not process this video or format. Check the link and permissions.")
                    if code not in (200, 201, 202):
                        raise OpachiError("The media provider is temporarily unavailable. Please try again later.")
                    body = bytearray()
                    for chunk in response.iter_content(65536):
                        if self.clock() >= deadline or len(body) + len(chunk) > API_RESPONSE_BYTES:
                            raise OpachiError("The media provider response was too large or timed out.")
                        body.extend(chunk)
                    result = json.loads(body)
            except requests.RequestException:
                raise OpachiError("The media provider connection failed. Please try again later.") from None
            except (ValueError, UnicodeError):
                raise OpachiError("The media provider returned an unreadable response.") from None
            if not isinstance(result, dict):
                raise OpachiError("The media provider returned an invalid response.")
            return result

    def prepare(self, video_id, mode, quality, deadline, notify):
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise OpachiError("Enter a valid YouTube video link.")
        # Basic allows M4A, not native MP3; request M4A then convert locally.
        if mode == "video":
            payload = {"id": video_id, "type": "merged", "quality": quality, "container": "mp4"}
        elif mode == "mp3":
            payload = {"id": video_id, "type": "audio", "container": "m4a"}
        else:
            raise OpachiError("Unsupported output type.")
        notify("Preparing media with the provider", 5)
        created = self.call("POST", "/request", deadline, json=payload)
        uid = created.get("uid")
        if not isinstance(uid, str) or not uid or len(uid) > 200 or any(ord(x) < 33 for x in uid):
            raise OpachiError("The media provider did not return a valid preparation job.")
        poll = 0
        while self.clock() < deadline:
            state = self.call("GET", "/request/status", deadline, params={"uid": uid})
            status = state.get("state")
            if status == "FINISH":
                media = checked_url(state.get("downloadUrl"))
                title = state.get("title") or created.get("title") or video_id
                notify("Media prepared, downloading file", 30)
                return media, title
            if status in ("ERROR", "EXPIRED"):
                logging.warning("Opachi preparation failed: %s", status)
                raise OpachiError("The provider could not prepare this video or its link has expired. Try a shorter authorized public video.")
            if not isinstance(status, str) or not status:
                raise OpachiError("The media provider returned an invalid job status.")
            poll += 1
            notify("Waiting for the provider to prepare the file", min(25, 8+poll))
            remaining = deadline - self.clock()
            if remaining > 0:
                self.sleep(min(3, remaining))
        raise OpachiError("The media preparation timed out. Try a shorter video.")

def checked_url(value):
    if not isinstance(value, str) or len(value) > 32768 or any(ord(c) < 33 for c in value):
        raise OpachiError("The media provider did not supply a supported secure download link.")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or parsed.port not in (None, 443) or parsed.username or parsed.password or parsed.fragment
                or not any(host == domain or host.endswith("." + domain) for domain in MEDIA_DOMAINS)):
            raise ValueError()
    except ValueError:
        raise OpachiError("The media provider did not supply a supported secure download link.") from None
    return value


def positive_int(value):
    try:
        value = int(value)
        return value if value > 0 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def fetch_media(url, destination, max_bytes, deadline):
    # Never send the RapidAPI key to a media host, never follow unvalidated redirects.
    current = checked_url(url)
    try:
        for _ in range(4):
            if time.monotonic() >= deadline:
                raise OpachiError("The media download timed out.")
            with requests.get(current, headers={"Accept-Encoding": "identity"}, stream=True,
                              timeout=(8, 20), allow_redirects=False) as res:
                if res.status_code in {301, 302, 303, 307, 308}:
                    location = res.headers.get("Location")
                    if not location:
                        break
                    current = checked_url(urljoin(current, location))
                    continue
                if res.status_code in (403, 429):
                    raise OpachiError("The media host refused or throttled the download. Please try again later or use a permitted download option.")
                if res.status_code != 200:
                    raise OpachiError("The media link is unavailable or has expired. Please try again later.")
                length = positive_int(res.headers.get("Content-Length"))
                if length > max_bytes:
                    raise OpachiError("The media exceeds the free server file limit. Choose a shorter video or lower quality.")
                done = 0
                with destination.open("wb") as file:
                    for chunk in res.iter_content(256 * 1024):
                        if time.monotonic() >= deadline:
                            raise OpachiError("The media download timed out.")
                        done += len(chunk)
                        if done > max_bytes:
                            raise OpachiError("The media exceeds the free server file limit. Choose a shorter video or lower quality.")
                        file.write(chunk)
                if not done or (length and length != done):
                    raise OpachiError("The media transfer was incomplete.")
                return
    except requests.RequestException:
        raise OpachiError("The media transfer failed. Please try again later.") from None
    raise OpachiError("The media provider returned an unsupported redirect.")


def run_local(args, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise OpachiError("This job exceeded the processing time limit.")
    try:
        result = subprocess.run(args, capture_output=True, timeout=remaining, check=False)
    except (subprocess.TimeoutExpired, OSError):
        raise OpachiError("The media could not be processed within the server limits.") from None
    if result.returncode:
        raise OpachiError("The downloaded media format could not be processed.")
    return result.stdout


def probe(path, deadline, max_duration):
    info = run_local(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                      "-format_whitelist", FORMATS, "-show_entries", "stream=codec_type,codec_name,height:format=duration", "-of", "json", str(path)], deadline)
    try:
        info = json.loads(info)
        duration = float(info["format"]["duration"])
        if not math.isfinite(duration) or duration <= 0 or duration > max_duration + .5:
            raise OpachiError("The media exceeds the supported duration limit or has no finite duration.")
        return info["streams"], duration
    except (KeyError, TypeError, ValueError):
        raise OpachiError("The media was not a supported, finite audio or video file.") from None



def convert_media(client, url, mode, quality, work, *, max_bytes, max_duration, deadline, notify, name=""):
    video_id = parse_qs(urlsplit(url).query).get("v", [""])[0]
    media, title = client.prepare(video_id, mode, quality, deadline, notify)
    title = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(title))[:80].strip("._") or video_id
    src = work / "opachi_input.bin"
    out = work / (name + "xiooy_" + title + (".mp4" if mode == "video" else ".mp3"))
    notify("Downloading media", 35)
    fetch_media(media, src, max_bytes, deadline)
    streams, duration = probe(src, deadline, max_duration)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    if not has_audio:
        raise OpachiError("The prepared file does not contain audio.")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file,pipe",
           "-format_whitelist", FORMATS, "-threads", "1", "-i", str(src)]
    if mode == "video":
        if not any(s.get("codec_type") == "video" and 0 < positive_int(s.get("height")) <= int(quality) for s in streams):
            raise OpachiError("The provider did not deliver a video within the selected resolution.")
        # Provider's merged output has audio. Keep its video codec (AV1/VP9 may
        # be used by Basic), and standardize the audio to AAC for MP4.
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    else:
        cmd += ["-map", "0:a:0", "-vn", "-c:a", "libmp3lame", "-b:a", quality + "k"]
    notify("Finalizing your file", 75)
    cmd += ["-threads", "1", "-fs", str(max_bytes + 1), str(out)]
    run_local(cmd, deadline)
    if not out.is_file() or not 0 < out.stat().st_size <= max_bytes:
        raise OpachiError("The converted file exceeds the size limit or could not be saved.")
    result, out_duration = probe(out, deadline, max_duration)
    if out_duration + max(1.0, duration * .02) < duration:
        raise OpachiError("The converted file is incomplete. Try a shorter video.")
    if not any(s.get("codec_type") == "audio" and (mode == "video" or s.get("codec_name") == "mp3") for s in result):
        raise OpachiError("The converted audio could not be verified.")
    if mode == "video" and not any(s.get("codec_type") == "video" for s in result):
        raise OpachiError("The converted video could not be verified.")
    src.unlink(missing_ok=True)
    return out
