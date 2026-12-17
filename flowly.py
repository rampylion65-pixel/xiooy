"""Flowly's documented Tools API; credentials stay server-side.
Only use a quota pool with the provider's authorization. Keep wallets unfunded
if free-only operation is required. HTTP 402 is the sole rotation signal.
"""
import json
import logging
import math
import os
import re
import subprocess
import threading
import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urljoin

import requests

ENDPOINT = "https://flowlycore.com/api/v1/tools/youtube/"
MEDIA_DOMAINS = ("googlevideo.com", "flowlycore.com")
API_RESPONSE_BYTES = 1024 * 1024
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,mp3,matroska,webm,ogg,aac"


class FlowlyError(RuntimeError):
    pass


def retry_seconds(headers, default, minimum=1):
    raw = headers.get("Retry-After", "")
    try:
        seconds = int(raw)
    except (ValueError, TypeError):
        try:
            seconds = math.ceil(parsedate_to_datetime(raw).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            return default
    return max(minimum, seconds)


class FlowlyPool:
    def __init__(self, keys, authorized=False, clock=time.monotonic, post=requests.post):
        self.keys = tuple(dict.fromkeys(k.strip() for k in keys if k and k.strip()))
        self.authorized = authorized
        self.clock = clock
        self.post = post
        self.quota_until = {}
        self.rate_until = 0
        self.lock = threading.Lock()

    @classmethod
    def from_environment(cls):
        keys = [os.getenv(f"FLOWLY_API_KEY_{n}", "") for n in range(1, 5)]
        return cls(keys, os.getenv("FLOWLY_POOL_AUTHORIZED") == "1")

    def lookup(self, url, deadline):
        if not self.keys:
            raise FlowlyError("The media provider is not configured. Please contact the site operator.")
        if len(self.keys) > 1 and not self.authorized:
            raise FlowlyError("The media provider pool has not been enabled by the site operator.")
        with self.lock:
            if self.clock() < self.rate_until:
                raise FlowlyError("The media provider is temporarily rate-limiting requests. Please try again later.")
            for index, key in enumerate(self.keys, 1):
                if self.clock() < self.quota_until.get(index, 0):
                    continue
                if time.monotonic() >= deadline:
                    raise FlowlyError("The media request timed out. Try again later.")
                try:
                    with self.post(ENDPOINT, headers={"Authorization": "Bearer " + key, "Accept": "application/json"},
                                   data={"url": url}, timeout=(8, 35), allow_redirects=False, stream=True) as res:
                        code = res.status_code
                        logging.info("Flowly provider slot %d: HTTP %d", index, code)
                        if code == 402:
                            # A 402 is the documented exhausted quota/insufficient balance response.
                            # If no reset hint is provided, check again after a 30-minute cooldown.
                            self.quota_until[index] = self.clock() + retry_seconds(res.headers, 1800, 60)
                            continue
                        if code == 429:
                            self.rate_until = self.clock() + retry_seconds(res.headers, 60)
                            raise FlowlyError("The media provider is temporarily rate-limiting requests. Please try again later.")
                        if code == 401:
                            raise FlowlyError("The media provider credentials need attention. Please contact the site operator.")
                        if code == 403:
                            raise FlowlyError("The media provider denied access to this request. Use a permitted download option.")
                        if code in (400, 404, 422):
                            raise FlowlyError("The media provider could not process this video. Check the link and permissions.")
                        if code != 200:
                            raise FlowlyError("The media provider is temporarily unavailable. Please try again later.")
                        body = bytearray()
                        for chunk in res.iter_content(65536):
                            if time.monotonic() >= deadline or len(body) + len(chunk) > API_RESPONSE_BYTES:
                                raise FlowlyError("The media provider returned an oversized or timed-out response.")
                            body.extend(chunk)
                        data = json.loads(body)
                except requests.RequestException:
                    # Never log exceptions containing signed URLs or secret request headers.
                    raise FlowlyError("The media provider connection failed. Please try again later.") from None
                except (ValueError, UnicodeError):
                    raise FlowlyError("The media provider returned an unreadable response.") from None
                if not isinstance(data, dict) or data.get("success") is not True or not isinstance(data.get("downloads"), list):
                    raise FlowlyError("The media provider did not offer downloadable formats for this video.")
                return data
            raise FlowlyError("The provider's available free quota is exhausted. Please try again after the quota resets.")


def checked_url(value):
    if not isinstance(value, str) or len(value) > 32768 or any(ord(c) < 33 for c in value):
        raise FlowlyError("The media provider did not supply a supported secure download link.")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or parsed.port not in (None, 443) or parsed.username or parsed.password or parsed.fragment
                or not any(host == domain or host.endswith("." + domain) for domain in MEDIA_DOMAINS)):
            raise ValueError()
    except ValueError:
        raise FlowlyError("The media provider did not supply a supported secure download link.") from None
    return value


def positive_int(value):
    try:
        value = int(value)
        return value if value > 0 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def rank_formats(downloads, mode, quality, max_bytes):
    choices = []
    for item in downloads:
        if not isinstance(item, dict):
            continue
        ext = str(item.get("ext", "")).lower()
        label = str(item.get("quality", ""))
        size = positive_int(item.get("filesize"))
        if size and size > max_bytes:
            continue
        try:
            checked_url(item.get("url"))
        except FlowlyError:
            continue
        if mode == "video":
            match = re.search(r"(?<!\d)(\d{3,4})\s*p\b", label, re.I)
            if ext != "mp4" or not match or int(match.group(1)) > int(quality):
                continue
            score = int(match.group(1))
        else:
            if ext not in {"mp3", "m4a", "aac", "opus", "ogg", "webm"} or (ext == "webm" and "audio" not in label.lower()):
                continue
            match = re.search(r"(\d{2,3})\s*k(?:bps|b/s)?\b", label, re.I)
            score = int(match.group(1)) if match else 0
        choices.append((score, item))
    return [item for _, item in sorted(choices, key=lambda pair: pair[0], reverse=True)]


def fetch_media(url, destination, max_bytes, deadline):
    # Never send the API bearer key to a media host, never follow unvalidated redirects.
    current = checked_url(url)
    try:
        for _ in range(4):
            if time.monotonic() >= deadline:
                raise FlowlyError("The media download timed out.")
            with requests.get(current, headers={"Accept-Encoding": "identity"}, stream=True,
                              timeout=(8, 20), allow_redirects=False) as res:
                if res.status_code in {301, 302, 303, 307, 308}:
                    location = res.headers.get("Location")
                    if not location:
                        break
                    current = checked_url(urljoin(current, location))
                    continue
                if res.status_code in (403, 429):
                    raise FlowlyError("The media host refused or throttled the download. Please try again later or use a permitted download option.")
                if res.status_code != 200:
                    raise FlowlyError("The media link is unavailable or has expired. Please try again later.")
                length = positive_int(res.headers.get("Content-Length"))
                if length > max_bytes:
                    raise FlowlyError("The media exceeds the free server file limit. Choose a shorter video or lower quality.")
                done = 0
                with destination.open("wb") as file:
                    for chunk in res.iter_content(256 * 1024):
                        if time.monotonic() >= deadline:
                            raise FlowlyError("The media download timed out.")
                        done += len(chunk)
                        if done > max_bytes:
                            raise FlowlyError("The media exceeds the free server file limit. Choose a shorter video or lower quality.")
                        file.write(chunk)
                if not done or (length and length != done):
                    raise FlowlyError("The media transfer was incomplete.")
                return
    except requests.RequestException:
        raise FlowlyError("The media transfer failed. Please try again later.") from None
    raise FlowlyError("The media provider returned an unsupported redirect.")


def run_local(args, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise FlowlyError("This job exceeded the processing time limit.")
    try:
        result = subprocess.run(args, capture_output=True, timeout=remaining, check=False)
    except (subprocess.TimeoutExpired, OSError):
        raise FlowlyError("The media could not be processed within the server limits.") from None
    if result.returncode:
        raise FlowlyError("The downloaded media format could not be processed.")
    return result.stdout


def probe(path, deadline, max_duration):
    info = run_local(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                      "-format_whitelist", FORMATS, "-show_entries", "stream=codec_type,codec_name,height:format=duration", "-of", "json", str(path)], deadline)
    try:
        info = json.loads(info)
        duration = float(info["format"]["duration"])
        if not math.isfinite(duration) or duration <= 0 or duration > max_duration + .5:
            raise FlowlyError("The media exceeds the supported duration limit or has no finite duration.")
        return info["streams"], duration
    except (KeyError, TypeError, ValueError):
        raise FlowlyError("The media was not a supported, finite audio or video file.") from None


def convert_media(pool, url, mode, quality, work, *, max_bytes, max_duration, deadline, notify, name=""):
    notify("Checking available formats", 5)
    data = pool.lookup(url, deadline)
    if positive_int(data.get("duration")) > max_duration:
        raise FlowlyError("The video exceeds the supported duration limit.")
    choices = rank_formats(data["downloads"], mode, quality, max_bytes)
    if not choices:
        raise FlowlyError("No compatible format is available within the free server limits. Try another quality or video.")
    title = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(data.get("video_title", "")))[:80].strip("._") or "xiooy_media"
    src = work / "flowly_input.bin"
    audio = work / "flowly_audio.bin"
    out = work / (name + title + (".mp4" if mode == "video" else ".mp3"))
    notify("Downloading media", 25)
    fetch_media(choices[0]["url"], src, max_bytes, deadline)
    streams, duration = probe(src, deadline, max_duration)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    has_video = any(s.get("codec_type") == "video" for s in streams)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS, "-threads", "1", "-i", str(src)]
    if mode == "video":
        if not has_video or not any(s.get("codec_type") == "video" and 0 < positive_int(s.get("height")) <= int(quality) for s in streams):
            raise FlowlyError("The provider did not return the selected video resolution.")
        if not has_audio:
            audio_choices = rank_formats(data["downloads"], "mp3", quality, max_bytes)
            if not audio_choices:
                raise FlowlyError("The video has no audio and the provider did not offer an audio stream.")
            remaining = max_bytes - src.stat().st_size
            if remaining <= 0:
                raise FlowlyError("The combined video and audio exceed the file limit.")
            fetch_media(audio_choices[0]["url"], audio, remaining, deadline)
            if not any(s.get("codec_type") == "audio" for s in probe(audio, deadline, max_duration)[0]):
                raise FlowlyError("The provider's audio stream could not be processed.")
            cmd += ["-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS, "-threads", "1", "-i", str(audio)]
        cmd += ["-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-shortest"]
    else:
        if not has_audio:
            raise FlowlyError("The provider did not return an audio stream.")
        cmd += ["-map", "0:a:0", "-vn", "-c:a", "libmp3lame", "-b:a", quality + "k"]
    notify("Converting media", 75)
    # The output is independently checked below; a truncated result is not accepted.
    cmd += ["-threads", "1", "-fs", str(max_bytes + 1), str(out)]
    run_local(cmd, deadline)
    if not out.is_file() or not 0 < out.stat().st_size < max_bytes:
        raise FlowlyError("The converted file exceeds the size limit or could not be saved.")
    result, out_duration = probe(out, deadline, max_duration)
    if out_duration + max(1.0, duration * .02) < duration:
        raise FlowlyError("The converted media was incomplete. Try another format or video.")
    if not any(s.get("codec_type") == "audio" for s in result):
        raise FlowlyError("The converted file does not contain audio.")
    src.unlink(missing_ok=True)
    audio.unlink(missing_ok=True)
    return out
