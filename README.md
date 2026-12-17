# XIOOY — Opachi RapidAPI V4 (Render)

Existing XIOOY site ko complete update. Opachi RapidAPI v2 integration,
MP4 video, MP3 audio, thumbnails, up to five individual links ko MP3 ZIP,
Trader Pasang founder page, 24 blog posts, sitemap/robots and responsive UI.

## Existing Render service update

1. RapidAPI ma Opachi YouTube MP4/MP3 Downloader Basic plan active chha bhane
   afno dashboard bata API key linus. Screenshot/chat ma exposed bhayeko key
   regenerate garnus. Actual keys public GitHub, screenshots wa frontend ma
   narakhnus.
2. Render ma xiooy.com serve garne existing Web Service -> Environment ma:
   - RAPIDAPI_KEY = afno active RapidAPI application key
   - SITE_URL = https://xiooy.com (existing)
   - TRUST_PROXY = 1 (existing)
3. V3 GitHub clone ko root ma V4 ZIP ka files copy garnus, obsolete tracked
   Flowly adapter/tests hataunus, commit ra push garnus. Git Bash example,
   after extracting the ZIP to Downloads/XIOOY-RapidAPI-V4:

```bash
cd ~/Downloads/xiooy-flowly-repo &&
git pull --ff-only origin main &&
cp -a ~/Downloads/XIOOY-RapidAPI-V4/. . &&
git rm --ignore-unmatch flowly.py tests/test_flowly.py &&
git add -A &&
git commit -m "XIOOY Opachi RapidAPI V4" &&
git push origin main
```

   Use only the actual existing clone and confirm it has no uncommitted work.
   V4 uses only RAPIDAPI_KEY, not any FLOWLY_* variables. Old Flowly variables
   can be removed on Render after confirming V4 is live, if no other apps need
   them. No DNS or custom domain changes required; use existing service.
4. Render deploy finish bhayepachi authorized short public video test garnus.
   Logs ma "Opachi create: HTTP 200", "Opachi status: HTTP 200" (or other
   successful 2xx status) dekhinchha. The provider's FINISH state and a
   verified saved file are required for a successful download.

## API flow and formats

- RapidAPI host: youtube-mp4-mp3-downloader.p.rapidapi.com
- POST /api/v2/request creates one job, with video ID and format options.
- GET /api/v2/request/status?uid=... polls every ~3 seconds until FINISH /
  ERROR / EXPIRED. No duplicate create requests or automatic provider retry.
- MP4: type merged, container mp4, maximum 360/480/720p. Basic may return
  AV1 or VP9 video; older devices may not decode these. H.264 is not requested
  since the provider restricts it to paid plans.
- MP3: type audio, container m4a; FFmpeg converts AAC audio locally to actual
  128/192/320 kbps MP3. The native MP3 API is restricted to the provider's
  MEGA plan; V4 requests only the Basic-compatible M4A file.
- XIOOY downloads the short-lived provider file on Render with size and time
  bounds, validates the stream with FFprobe, converts/remuxes and presents a
  temporary file. The RapidAPI key is never sent to the media file host.
- Thumbnail direct YouTube image host; no RapidAPI media job needed.
- MP3 ZIP: up to 5 individual video links, one per line. Full YouTube playlist
  URLs unsupported. Each track creates a separate metered job.
- Provider's API quotas, bandwidth and allowed content still apply.

## Free usage, billing and limits

Confirm the current Basic plan and remaining download units, request allowance,
and any platform bandwidth/overage charges in the RapidAPI dashboard. A
free subscription does not necessarily mean unlimited free downloads.
Each create request consumes applicable download units, and status polling
counts against request allowance. Do not add paid services unless you knowingly
choose them. 429 stops API requests for Retry-After (or 60 seconds when absent).
No multi-account rotation or bypass. A quota/cooldown in process memory is
not a guaranteed billing cap. Keep track of usage on the provider's dashboard.

Render limits preserved: at most one concurrent media job, up to 80 MiB output,
20 minutes per single video (10 minutes per ZIP track). The size/duration are
validated after the provider prepares the file, so failed or oversized files
can already have consumed API quota. The combined job time limit is roughly
7 minutes; files kept temporarily for 20 minutes or until the service restarts /
storage cleanup occurs. Render free instance may sleep, restart, run out of
bandwidth or be throttled. PC can be off.

## Docs and operational notes

- Opachi overview and documented endpoints:
  https://rapidapi.com/opachi/api/youtube-mp4-mp3-downloader
- Pricing: https://rapidapi.com/opachi/api/youtube-mp4-mp3-downloader/pricing
- XIOOY remains restricted to permitted content; private/restricted material
  and platform protection bypass are not supported.
- Privacy text updated to identify RapidAPI and Opachi.
- SEO: founder, 24 blog posts, sitemap.xml (32 URLs), robots.txt unchanged.
  Search ranking and indexing are not guaranteed.
- Docker includes Python, FFmpeg and FFprobe. Existing Render runtime Docker;
  health endpoint /health. For new Blueprint only, render.yaml prompts for
  RAPIDAPI_KEY.

## Tests

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The V4 adapter tests use simulated API/status/error responses and generated
local fixtures for actual FFmpeg MP3 and MP4 conversions. The user verified a
real Opachi M4A transfer in Git Bash. V4's live Render integration and MP4
network transfer have not been tested. The current build environment did not
have Flask installed, so the existing Flask page/API suite was not rerun here.
