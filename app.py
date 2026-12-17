"""XIOOY: bounded, asynchronous downloads of authorized YouTube content."""
import io
import json
import logging
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from collections import deque
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError

from flask import Flask, abort, jsonify, render_template, request, send_file, Response
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent
SITE = os.getenv("SITE_URL", "https://xiooy.com").rstrip("/")
APP_NAME = "XIOOY"
JOBS_DIR = Path(tempfile.mkdtemp(prefix="xiooy-"))
MAX_BYTES = 80 * 1024**2
MAX_WORK_BYTES = 240 * 1024**2
MAX_DURATION = 20 * 60
PLAYLIST_LIMIT = 5
PLAYLIST_DURATION = 10 * 60
JOB_TIMEOUT = 420
TTL = 20 * 60
MAX_RESULTS = 4
JOBS = {}
LOCK = threading.RLock()
THUMB_SLOTS = threading.BoundedSemaphore(3)
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
LIST_RE = re.compile(r"^[A-Za-z0-9_-]{10,100}$")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
VIDEO_QUALITIES = {"360", "480", "720"}
AUDIO_QUALITIES = {"128", "192", "320"}
THUMBS = {"maxresdefault": "Max resolution", "sddefault": "Standard definition", "hqdefault": "High quality", "mqdefault": "Medium quality"}
ARTICLES = json.loads((ROOT / "articles.json").read_text(encoding="utf-8"))
ARTICLES_BY_SLUG = {a["slug"]: a for a in ARTICLES}
app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=4096)
if os.getenv("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

def parse_url(raw, mode):
    if not isinstance(raw, str) or len(raw) > 1000:
        raise ValueError("Enter a valid YouTube link.")
    try:
        parsed = urlsplit(raw.strip())
        if parsed.scheme not in {"https", "http"} or parsed.hostname not in HOSTS or parsed.username or parsed.password or parsed.port:
            raise ValueError()
        query = parse_qs(parsed.query)
        if mode == "playlist":
            playlist = query.get("list", [""])[0]
            if parsed.hostname == "youtu.be" or parsed.path not in {"/playlist", "/watch"} or not LIST_RE.fullmatch(playlist):
                raise ValueError()
            return "https://www.youtube.com/playlist?list=" + playlist, playlist
        if parsed.hostname == "youtu.be":
            match = re.fullmatch(r"/([A-Za-z0-9_-]{11})/?", parsed.path)
            vid = match.group(1) if match else ""
        elif parsed.path == "/watch":
            vid = query.get("v", [""])[0]
        else:
            match = re.fullmatch(r"/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})/?", parsed.path)
            vid = match.group(1) if match else ""
        if not ID_RE.fullmatch(vid):
            raise ValueError()
        return "https://www.youtube.com/watch?v=" + vid, vid
    except (ValueError, TypeError):
        raise ValueError("Use a valid YouTube " + ("playlist" if mode == "playlist" else "video") + " link.")

def update(job_id, **values):
    with LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(values)

def cleanup():
    now = time.monotonic()
    with LOCK:
        completed = sorted(((k, j) for k, j in JOBS.items() if j["state"] in {"ready", "error"}), key=lambda item:item[1]["finished"], reverse=True)
        for i, (key, job) in enumerate(completed):
            if i >= MAX_RESULTS or now - job["finished"] > TTL:
                JOBS.pop(key, None)
                shutil.rmtree(JOBS_DIR / key, ignore_errors=True)

def janitor():
    while True:
        time.sleep(30)
        cleanup()
threading.Thread(target=janitor, daemon=True).start()

def command_for(url, mode, quality, work):
    playlist = mode == "playlist"
    command = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-cache-dir",
      "--js-runtimes", "node", "--no-colors", "--no-simulate",
      "--socket-timeout", "25", "--retries", "2", "--fragment-retries", "2",
      "--extractor-retries", "2", "--retry-sleep", "extractor:linear=1::1",
      "--concurrent-fragments", "1", "--max-filesize", "80M", "--restrict-filenames",
      "--no-overwrites", "--no-write-thumbnail", "--no-write-info-json",
      "--no-write-subs", "--no-write-auto-subs", "--newline", "--progress",
      "--progress-template", "download:XIOOY_PROGRESS:%(progress._percent_str)s",
      "--print", "after_move:XIOOY_DONE:%(filepath)s",
      "--paths", str(work), "--output", ("%(playlist_index)03d_" if playlist else "") + "%(title).80B_%(id)s.%(ext)s",
      "--match-filter", f"!is_live & duration <= {PLAYLIST_DURATION if playlist else MAX_DURATION}"]
    if playlist:
        command += ["--yes-playlist", "--playlist-end", str(PLAYLIST_LIMIT), "--ignore-errors"]
    else:
        command += ["--no-playlist", "--abort-on-error"]
    if mode == "video":
        command += ["--format", f"bv[ext=mp4][vcodec^=avc1][height<={quality}]+ba[ext=m4a]/b[ext=mp4][height<={quality}]", "--merge-output-format", "mp4", "--remux-video", "mp4"]
    else:
        command += ["--format", "bestaudio/best", "--extract-audio", "--audio-format", "mp3", "--audio-quality", quality]
    # Optional verbose diagnostics for the site operator, not exposed to visitors.
    if os.getenv("YTDLP_DEBUG") == "1":
        command.append("--verbose")
    return command + ["--", url]

def kill_process(proc):
    if proc.poll() is None:
        try:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except ProcessLookupError:
            pass
    proc.wait()

def work_size(work):
    total = 0
    for p in work.glob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except FileNotFoundError:
            pass
    return total

def classify_download_failure(lines):
    """Provide a useful but non-sensitive reason, without exposing raw logs."""
    text = " ".join(lines).lower()
    if any(x in text for x in ("sign in to confirm", "login_required", "private video", "members-only", "age-restricted", "not available in your country")):
        return "YouTube requires access or restricts this video. Use an official permitted download option."
    if any(x in text for x in ("403 forbidden", "http error 403", "http error 429", "too many requests")):
        return "YouTube refused or throttled the cloud server request. Try again later or use an official permitted download option."
    if "certificate verify failed" in text or "certificate_verify_failed" in text:
        return "The server could not establish a trusted connection to YouTube. Check the hosting logs."
    if any(x in text for x in ("timed out", "timeout", "unable to download api page", "connection refused", "temporary failure in name resolution", "network is unreachable", "failed to resolve")):
        return "The server could not retrieve YouTube's player data (network or timeout). Try again later or use an official download option."
    if "failed to extract any player response" in text:
        return "YouTube player response could not be retrieved. The cloud server or extractor may be affected. Try a different authorized public video or an official download option."
    if "requested format is not available" in text or "no video formats" in text:
        return "YouTube did not offer a compatible stream. Try a different quality or an authorized public video."
    if "ffmpeg" in text or "ffprobe" in text:
        return "The server could not convert the media with FFmpeg. Check the server logs."
    if "video unavailable" in text or "no longer available" in text:
        return "This video is unavailable. Check the link and permissions."
    return "YouTube did not provide a downloadable format. The item may be restricted, too long, unavailable, or blocked for this cloud server."

def safe_log_line(line):
    # Avoid publishing signed media URLs, credentials or other long request data.
    return re.sub(r"https?://[^\s]+", "[URL removed]", line)[:600]

def run_download(job_id, url, mode, quality, work):
    args = command_for(url, mode, quality, work)
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, start_new_session=(os.name == "posix"))
    lines = queue.Queue(maxsize=200)
    def reader():
        try:
            for line in proc.stdout:
                while True:
                    try:
                        lines.put(line.strip(), timeout=.5)
                        break
                    except queue.Full:
                        if proc.poll() is not None:
                            return
        finally:
            try:
                lines.put(None, timeout=1)
            except queue.Full:
                pass
    output_reader = threading.Thread(target=reader, daemon=True)
    output_reader.start()
    end = time.monotonic() + JOB_TIMEOUT
    done = 0
    diagnostics = deque(maxlen=20)
    try:
        while True:
            if time.monotonic() > end:
                raise RuntimeError("This job exceeded the free server time limit. Try a shorter video.")
            if work_size(work) > MAX_WORK_BYTES:
                raise RuntimeError("This job exceeded the free server storage limit. Try a lower quality or shorter video.")
            try:
                line = lines.get(timeout=.7)
            except queue.Empty:
                if proc.poll() is not None and not output_reader.is_alive():
                    break
                continue
            if line is None:
                break
            if line.startswith("XIOOY_PROGRESS:"):
                match = re.search(r"([\d.]+)%", line)
                if match:
                    pct = min(99, max(0, float(match.group(1))))
                    text = f"Downloading item {min(done+1, PLAYLIST_LIMIT)} (current stream)" if mode == "playlist" else "Downloading media (current stream)"
                    update(job_id, progress=pct, message=text, completed=done)
            elif line.startswith("XIOOY_DONE:"):
                done += 1
                update(job_id, message="Finalizing media", progress=99, completed=done)
            elif "ERROR" in line.upper() or "WARNING" in line.upper():
                diagnostics.append(safe_log_line(line))
                logging.warning("yt-dlp [%s]: %s", job_id[:8], diagnostics[-1])
            elif os.getenv("YTDLP_DEBUG") == "1" and (line.startswith("[debug]") or line.startswith("[youtube]")):
                logging.warning("yt-dlp debug [%s]: %s", job_id[:8], safe_log_line(line))
        code = proc.wait(timeout=10)
        if code and mode != "playlist":
            logging.warning("yt-dlp failed (%s) [%s]: %s", code, job_id[:8], " | ".join(diagnostics))
            raise RuntimeError(classify_download_failure(diagnostics))
        if diagnostics and done == 0:
            raise RuntimeError(classify_download_failure(diagnostics))
        if diagnostics:
            logging.warning("yt-dlp completed with warnings [%s]: %s", job_id[:8], " | ".join(diagnostics))
    finally:
        kill_process(proc)
        if proc.stdout:
            proc.stdout.close()

def worker(job_id, url, mode, quality):
    work = JOBS_DIR / job_id
    try:
        work.mkdir()
        update(job_id, state="running", message="Checking media and available formats")
        run_download(job_id, url, mode, quality, work)
        files = sorted(work.glob("*.mp4" if mode == "video" else "*.mp3"))
        files = [f for f in files if f.is_file() and f.stat().st_size > 0]
        if not files:
            raise RuntimeError("No media was saved. Try an authorized, shorter public video; YouTube may block cloud-server requests.")
        if sum(f.stat().st_size for f in files) > MAX_BYTES:
            raise RuntimeError("Output exceeds 80 MiB. Choose a shorter video or lower quality.")
        if mode == "playlist":
            output = work / "xiooy_playlist.zip"
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
                for f in files:
                    archive.write(f, f.name)
            if output.stat().st_size > MAX_BYTES:
                raise RuntimeError("Playlist ZIP exceeds 80 MiB.")
            for f in files:
                f.unlink()
            message = f"ZIP ready — {len(files)} track(s) saved from up to the first {PLAYLIST_LIMIT} entries. Unavailable or oversized entries may be skipped."
        else:
            output = files[0]
            message = "Your file is ready."
        for f in work.iterdir():
            if f != output:
                if f.is_dir():
                    shutil.rmtree(f, ignore_errors=True)
                else:
                    f.unlink(missing_ok=True)
        update(job_id, state="ready", progress=100, message=message, path=output, filename=output.name, size=output.stat().st_size, completed=len(files), finished=time.monotonic())
    except Exception as e:
        logging.warning("Job %s failed: %s", job_id, e)
        shutil.rmtree(work, ignore_errors=True)
        public = str(e) if isinstance(e, RuntimeError) else "Processing failed. Please try a shorter authorized video."
        update(job_id, state="error", message=public, finished=time.monotonic())
    finally:
        cleanup()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

@app.context_processor
def context():
    return {"site": SITE, "app_name": APP_NAME, "article_count": len(ARTICLES)}

@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' https://i.ytimg.com data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response

@app.get("/")
def home():
    return render_template("home.html", title="YouTube Video, MP3 & Thumbnail Downloader", description="Download authorized YouTube videos in MP4, audio in MP3, thumbnails and small playlists with XIOOY's simple online tools.", canonical="/", mode="video")

@app.get("/mp3")
@app.get("/thumbnail")
@app.get("/playlist")
def tool_page():
    mode = request.path[1:]
    info = {"mp3": ("YouTube MP3 Downloader", "Convert authorized YouTube audio to MP3 with selectable encoding quality."), "thumbnail": ("YouTube Thumbnail Downloader", "Preview and save available YouTube video thumbnails in JPG."), "playlist": ("YouTube Playlist to MP3 ZIP", "Convert up to five authorized playlist entries to MP3 and save a ZIP.")}
    title, desc = info[mode]
    return render_template("home.html", title=title, description=desc, canonical=request.path, mode=mode)

@app.get("/founder")
def founder():
    return render_template("founder.html", title="Trader Pasang — Founder", description="Meet Trader Pasang, Forex Trader, Web Developer and Digital Creator from Darjeeling, India, and founder of LungtaBox.", canonical="/founder")

@app.get("/blog")
def blog():
    return render_template("blog.html", title="Blog — Video, Audio & Thumbnail Guides", description="Practical guides about video formats, MP3 settings, thumbnails, playlists and responsible downloading.", canonical="/blog", articles=ARTICLES)

@app.get("/blog/<slug>")
def article(slug):
    item = ARTICLES_BY_SLUG.get(slug)
    if not item:
        abort(404)
    related = [a for a in ARTICLES if a["category"] == item["category"] and a["slug"] != slug][:3]
    return render_template("article.html", title=item["title"], description=item["description"], canonical=request.path, article=item, related=related)

@app.get("/privacy")
@app.get("/terms")
def policy():
    page = request.path[1:]
    return render_template("policy.html", title="Privacy Policy" if page == "privacy" else "Terms of Use", description="Information about XIOOY's data handling and responsible use.", canonical=request.path, page=page)

@app.get("/robots.txt")
def robots():
    return Response(f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /health\nSitemap: {SITE}/sitemap.xml\n", mimetype="text/plain")

@app.get("/sitemap.xml")
def sitemap():
    from xml.sax.saxutils import escape
    paths = ["/", "/mp3", "/thumbnail", "/playlist", "/founder", "/blog", "/privacy", "/terms"] + ["/blog/" + a["slug"] for a in ARTICLES]
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{escape(SITE + p)}</loc></url>" for p in paths) + "</urlset>"
    return Response(xml, mimetype="application/xml")

@app.get("/health")
def health():
    return jsonify(status="ok")

@app.post("/api/start")
def start():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Send a valid request."), 400
    mode, quality = body.get("mode"), body.get("quality")
    if not isinstance(mode, str) or mode not in {"video", "mp3", "playlist"}:
        return jsonify(error="Invalid download type."), 400
    if not isinstance(quality, str) or quality not in (VIDEO_QUALITIES if mode == "video" else AUDIO_QUALITIES):
        return jsonify(error="Invalid quality."), 400
    if body.get("authorized") is not True:
        return jsonify(error="Confirm that you are allowed to download this content."), 400
    try:
        url, _ = parse_url(body.get("url"), mode)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    cleanup()
    with LOCK:
        if any(j["state"] in {"queued", "running"} for j in JOBS.values()):
            return jsonify(error="Another download is processing. Wait until it finishes, then try again."), 503, {"Retry-After": "10"}
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"state": "queued", "progress": 0, "completed": 0, "message": "Preparing download"}
        threading.Thread(target=worker, args=(job_id, url, mode, quality), daemon=True).start()
    return jsonify(job=job_id), 202

@app.get("/api/status/<job_id>")
def status(job_id):
    with LOCK:
        j = JOBS.get(job_id)
        if not j:
            return jsonify(error="Download expired or the free server restarted. Start again."), 404
        return jsonify({k: v for k, v in j.items() if k in {"state","progress","message","completed","filename","size"}})

@app.get("/api/file/<job_id>")
def download(job_id):
    with LOCK:
        j = JOBS.get(job_id)
        if not j or j["state"] != "ready" or not j["path"].is_file():
            return jsonify(error="File is not available or has expired."), 404
        return send_file(j["path"], as_attachment=True, download_name=secure_filename(j["filename"]), max_age=0)

@app.post("/api/thumbnail")
def thumbnail():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("authorized") is not True:
        return jsonify(error="Confirm that you have permission to save the image."), 400
    try:
        _, vid = parse_url(body.get("url"), "thumbnail")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    size = body.get("quality")
    if not isinstance(size, str) or size not in THUMBS:
        return jsonify(error="Invalid image size."), 400
    if not THUMB_SLOTS.acquire(blocking=False):
        return jsonify(error="The thumbnail server is currently busy. Try again shortly."), 503, {"Retry-After": "3"}
    try:
        url = f"https://i.ytimg.com/vi/{vid}/{size}.jpg"
        with build_opener(NoRedirect()).open(Request(url, headers={"User-Agent": "XIOOY/1.0"}), timeout=8) as res:
            data = res.read(2 * 1024**2 + 1)
        if len(data) > 2 * 1024**2 or not data.startswith(b"\xff\xd8"):
            return jsonify(error="Image unavailable. Select another quality."), 404
        return send_file(io.BytesIO(data), mimetype="image/jpeg", as_attachment=True, download_name=f"xiooy_{vid}_{size}.jpg")
    except (URLError, OSError):
        return jsonify(error="That thumbnail size is unavailable. Choose another size or check the URL."), 404
    finally:
        THUMB_SLOTS.release()

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", title="Page not found", description="This page does not exist.", canonical="/", noindex=True), 404

@app.errorhandler(413)
def large_request(_):
    return jsonify(error="Request too large."), 413

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), threaded=True)
