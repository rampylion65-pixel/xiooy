import hashlib, hmac, io, json, os, re, threading, time, uuid, zipfile
from pathlib import Path
from functools import wraps
from flask import Flask, request, jsonify, send_file, abort, Response
import yt_dlp

app = Flask(__name__)
BASE = Path(os.environ.get("XIOOY_DOWNLOADS", "/var/lib/xiooy/downloads"))
BASE.mkdir(parents=True, exist_ok=True)
SECRET = os.environ.get("ORACLE_HMAC", "")
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "youtube-nocookie.com"}
JOBS = {}
LOCK = threading.RLock()

def verify_sig(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not SECRET: return jsonify(error="Server authentication is not configured."), 503
        ts = request.headers.get("X-Xiooy-Ts", "")
        sig = request.headers.get("X-Xiooy-Sig", "")
        try: stamp = int(ts)
        except ValueError: return jsonify(error="Invalid signature timestamp."), 401
        if abs(int(time.time()) - stamp) > 60: return jsonify(error="Request expired."), 401
        body = request.get_data(as_text=True) if request.method == "POST" else ""
        payload = f"{ts}.{request.method}.{request.path}.{body}".encode()
        expected = hmac.new(SECRET.encode(), payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig): return jsonify(error="Invalid request signature."), 401
        return fn(*args, **kwargs)
    return wrapped

def youtube_url(raw):
    from urllib.parse import urlparse, parse_qs, urlencode
    try: u = urlparse(raw.strip())
    except Exception: raise ValueError("Invalid URL.")
    host = (u.hostname or "").lower()
    if host not in YOUTUBE_HOSTS: raise ValueError("Xiooy supports YouTube URLs only.")
    q = parse_qs(u.query)
    vid = None
    if host == "youtu.be": vid = u.path.strip("/").split("/")[0]
    elif u.path == "/watch": vid = (q.get("v") or [None])[0]
    else:
        parts = [x for x in u.path.split("/") if x]
        if len(parts) > 1 and parts[0] in {"shorts","embed","live","v"}: vid = parts[1]
    if vid and not VIDEO_ID.fullmatch(vid): raise ValueError("Invalid YouTube video ID.")
    list_id = (q.get("list") or [None])[0]
    if not vid and not list_id: raise ValueError("Use a YouTube video or playlist URL.")
    if vid: return f"https://www.youtube.com/watch?v={vid}" + (f"&list={list_id}" if list_id else ""), vid, list_id
    return f"https://www.youtube.com/playlist?list={list_id}", None, list_id

def restricted_error(exc):
    s = str(exc).lower()
    words = ("age-restricted", "sign in", "login", "members-only", "private video", "not available in your country", "region")
    if any(w in s for w in words):
        return {"available": False, "reason": "login_required", "note": "YouTube requires sign-in for this content"}
    return None

def ydl_info(url, flat=False):
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": flat, "ignoreerrors": False, "noplaylist": not flat}
    with yt_dlp.YoutubeDL(opts) as ydl: return ydl.extract_info(url, download=False)

@app.post("/resolve")
@verify_sig
def resolve():
    data = request.get_json(silent=True) or {}
    try: url, vid, list_id = youtube_url(data.get("url", ""))
    except ValueError as e: return jsonify(error=str(e)), 400
    try:
        if list_id:
            info = ydl_info(url, flat=True)
            entries = [x for x in (info.get("entries") or []) if x]
            preview = [{"id": x.get("id", ""), "title": x.get("title") or "Untitled video"} for x in entries[:10]]
            return jsonify(video_id=vid, title=info.get("title"), author=info.get("uploader"), thumbnail=f"/api/thumbnail?id={vid}" if vid else None, duration=None, is_playlist=True, playlist_count=len(entries), playlist_preview=preview)
        oembed_url = "https://www.youtube.com/oembed?url=" + __import__("urllib.parse").parse.quote(url, safe="") + "&format=json"
        import urllib.request
        with urllib.request.urlopen(oembed_url, timeout=12) as resp: meta = json.loads(resp.read())
        try:
            info = ydl_info(url, flat=False)
            duration = info.get("duration")
        except Exception as e:
            denied = restricted_error(e)
            if denied: return jsonify(denied), 200
            duration = None
        return jsonify(video_id=vid, title=meta.get("title"), author=meta.get("author_name"), thumbnail=f"/api/thumbnail?id={vid}", duration=duration, is_playlist=False)
    except Exception as e:
        denied = restricted_error(e)
        if denied: return jsonify(denied), 200
        return jsonify(error="YouTube could not provide metadata for this item."), 422

@app.post("/download")
@verify_sig
def download():
    data = request.get_json(silent=True) or {}
    try: url, vid, list_id = youtube_url(data.get("url", ""))
    except ValueError as e: return jsonify(error=str(e)), 400
    fmt = data.get("format")
    if fmt not in {"mp3", "mp4", "thumb"}: return jsonify(error="Unsupported format."), 400
    if fmt == "thumb":
        if not vid: return jsonify(error="A single video URL is required for a thumbnail."), 400
        import urllib.request
        for q in ("maxresdefault", "hqdefault"):
            try:
                req = urllib.request.Request(f"https://i.ytimg.com/vi/{vid}/{q}.jpg", headers={"User-Agent":"Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as r: content = r.read()
                if len(content) > 1000: return Response(content, mimetype="image/jpeg", headers={"Content-Disposition":f'attachment; filename="{vid}.jpg"'})
            except Exception: pass
        return jsonify(error="Thumbnail unavailable."), 404
    if list_id: return jsonify(error="Use playlist mode for playlist URLs."), 400
    work = BASE / uuid.uuid4().hex
    work.mkdir(parents=True, exist_ok=True)
    opts = {"quiet":True,"no_warnings":True,"outtmpl":str(work/"%(title).120B.%(ext)s"),"noplaylist":True}
    if fmt == "mp3":
        opts.update({"format":"bestaudio/best","postprocessors":[{"key":"FFmpegExtractAudio","preferredcodec":"mp3","preferredquality":"192"}]})
    else:
        opts.update({"format":"bestvideo[height<=1080][vcodec^=avc1]+bestaudio[acodec^=mp4a]/best[ext=mp4]","merge_output_format":"mp4"})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl: ydl.download([url])
        result = next((p for p in work.iterdir() if p.is_file()), None)
        if not result: raise RuntimeError("No output file was produced.")
        response = send_file(result, as_attachment=True, download_name=result.name, conditional=True)
        response.call_on_close(lambda: __import__("shutil").rmtree(work, ignore_errors=True))
        return response
    except Exception as e:
        __import__("shutil").rmtree(work, ignore_errors=True)
        denied = restricted_error(e)
        if denied: return jsonify(denied), 200
        return jsonify(error="This video could not be downloaded."), 422

def process_job(job_id, url, fmt):
    work = BASE / job_id
    work.mkdir(parents=True, exist_ok=True)
    def update(**kw):
        with LOCK: JOBS[job_id].update(kw, updated_at=int(time.time()))
    try:
        update(status="extracting")
        with yt_dlp.YoutubeDL({"quiet":True,"extract_flat":True,"skip_download":True}) as ydl:
            info = ydl.extract_info(url, download=False)
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries or len(entries) > 100: raise RuntimeError("Playlist must contain between 1 and 100 available videos.")
        update(total=len(entries), status="downloading")
        completed = 0
        for index, entry in enumerate(entries, 1):
            item_url = entry.get("webpage_url")
            candidate = entry.get("url")
            if not item_url and candidate and VIDEO_ID.fullmatch(str(candidate)): item_url = f"https://www.youtube.com/watch?v={candidate}"
            if not item_url and entry.get("id"): item_url = f"https://www.youtube.com/watch?v={entry['id']}"
            if not item_url: continue
            out = {"quiet":True,"no_warnings":True,"noplaylist":True,"outtmpl":str(work/f"{index:03d}_%(title).100B.%(ext)s")}
            if fmt == "mp3": out.update({"format":"bestaudio/best","postprocessors":[{"key":"FFmpegExtractAudio","preferredcodec":"mp3","preferredquality":"192"}]})
            else: out.update({"format":"bestvideo[height<=1080][vcodec^=avc1]+bestaudio[acodec^=mp4a]/best[ext=mp4]","merge_output_format":"mp4"})
            try:
                with yt_dlp.YoutubeDL(out) as ydl: ydl.download([item_url])
                completed += 1
                update(done=completed)
            except Exception as e:
                denied = restricted_error(e)
                if denied: continue
                # Continue other playlist entries; final count reflects successful items.
                update(done=completed)
        outputs = [p for p in work.iterdir() if p.is_file() and p.suffix.lower() in ((".mp3",) if fmt=="mp3" else (".mp4",))]
        if not outputs: raise RuntimeError("No playlist items could be downloaded.")
        update(status="zipping")
        zip_path = BASE / f"{job_id}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for p in outputs: z.write(p, p.name)
        update(status="done", zip_path=str(zip_path), done=len(outputs), total=len(entries))
    except Exception as e: update(status="error", error=str(e)[:300])

@app.post("/jobs/start")
@verify_sig
def start_job():
    b=request.get_json(silent=True) or {}
    try: url, vid, list_id = youtube_url(b.get("url",""))
    except ValueError as e: return jsonify(error=str(e)),400
    if not list_id or b.get("format") not in {"mp3","mp4"}: return jsonify(error="Invalid playlist job."),400
    jid=b.get("job_id")
    if not isinstance(jid,str) or not re.fullmatch(r"[a-f0-9]{32}",jid): return jsonify(error="Invalid job ID."),400
    with LOCK:
        if jid in JOBS: return jsonify(error="Duplicate job."),409
        JOBS[jid]={"status":"queued","total":0,"done":0,"zip_path":None,"error":None,"updated_at":int(time.time())}
    threading.Thread(target=process_job,args=(jid,url,b["format"]),daemon=True).start()
    return jsonify(ok=True)

@app.get("/jobs/<jid>")
@verify_sig
def job_status(jid):
    with LOCK: j=JOBS.get(jid)
    if not j: return jsonify(error="Job not found."),404
    return jsonify(j)

@app.get("/jobs/<jid>/zip")
@verify_sig
def job_zip(jid):
    with LOCK: j=JOBS.get(jid)
    if not j or j.get("status")!="done": return jsonify(error="ZIP not ready."),409
    p=Path(j["zip_path"])
    if not p.is_file() or BASE not in p.parents: return jsonify(error="ZIP not found."),404
    return send_file(p,as_attachment=True,download_name=f"xiooy-{jid}.zip",mimetype="application/zip")

@app.get("/health")
def health(): return jsonify(ok=True)

if __name__=="__main__": app.run(host="127.0.0.1",port=8080)
