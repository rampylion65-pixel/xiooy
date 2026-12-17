# XIOOY — Flowly V3 (Render)

Existing XIOOY site ko complete update: MP4, MP3, thumbnail, up to five
individual video links ko MP3 ZIP, Founder (Trader Pasang), 24 original
blog posts, SEO tags, sitemap.xml, robots.txt ra responsive design.

## Existing Render site update

1. ZIP extract garera existing GitHub repository ko root ma files copy garnus.
2. Git Bash ma afno existing repository kholnus, changes commit/push garnus.
3. https://dashboard.render.com/ ma xiooy.com serve garne existing Web Service
   kholnus. Environment ma tala ko values add garnus. Real keys lai GitHub,
   public frontend, screenshots, logs wa chat ma narakhnus.

| Environment variable | Value |
|---|---|
| FLOWLY_API_KEY_1 | First authorized key |
| FLOWLY_API_KEY_2 | Second authorized key |
| FLOWLY_API_KEY_3 | Third authorized key |
| FLOWLY_API_KEY_4 | Fourth authorized key |
| FLOWLY_POOL_AUTHORIZED | 1 |
| SITE_URL | https://xiooy.com |
| TRUST_PROXY | 1 |

4. Save Changes / Deploy garnus. Render ko runtime Docker ra Free instance
   rakhnu. Dockerfile le Python ra FFmpeg install garchha. New Render service,
   custom domain, DNS change athawa PC 24 ghanta on garnu pardaina.
5. Logs ma "Flowly provider slot 1: HTTP 200" jasto status dekhinchha.
   Credentials ra signed links log hudainan. Afnai authorized public video
   bata MP3, MP4, ra thumbnail test garnus.

## Authorized quota pool

- Operator le Flowly bata multi-account pooling ko permission paeko
  bhanera confirm garepachi matra FLOWLY_POOL_AUTHORIZED=1 garnus.
- Each authorized account ko 100 free **Tools API requests/day** shared
  quota ho; the same account's multiple keys share that quota. Four independent,
  explicitly authorized account quotas bhaye up to 400 free requests/day.
  API response success bhaye pani file download hunchha bhanne guarantee chaina.
- **Free-only: all four Flowly wallet balances $0 rakhnu, auto-funding nagarnu.**
  Flowly le remaining balance bhaye free quota pachi $0.002/request charge
  garna sakchha. App le 402 status matra quota exhausted/insufficient balance
  signal manchha. App ko in-memory state le billing cap enforce gardaina.
- Key 1 first, 402 aaye key 2, then 3, then 4. Duplicate keys deduplicate
  hunchhan. A 402 key is temporarily skipped according to Retry-After,
  otherwise 30 minutes, then provider is checked again on a new user request.
  Provider le daily reset manage garchha; exact reset time confirmed chaina.
  Render restart bhaye local cooldown reset hunchha but provider quota remains.
- A 429 throttling response pauses requests instead of switching keys.
  401, 403, bad links, media host denial and other errors do not switch keys.
  All keys exhausted bhaye quota reset pachi matra try garnus.
- Official docs: https://flowlycore.com/developers/
  API dashboard: https://flowlycore.com/dashboard/api-access/

## Formats and limits

- MP4 up to 720p, 480p, 360p (available quality at or below the selected limit).
  Video-only stream lai available audio sanga FFmpeg le merge garchha.
- MP3 output at 128/192/320 kbps encoding, source quality improved hudaina.
  Flowly example M4A audio stream lai local FFmpeg le real MP3 ma convert garchha.
- MP3 ZIP: full playlist URL Flowly API docs ma supported chaina. One to five
  individual video links, one per line paste garnus. Each track uses a separate
  API request; a failed track fails the ZIP rather than delivering partial files.
- Thumbnail direct YouTube image host bata aunchha; Flowly API quota use hudaina.
- Single file up to 20 min and 80 MiB; ZIP up to 5 tracks of 10 min each and
  80 MiB total. One media job concurrently; up to three thumbnail requests.
- Results temporary (20 min or sooner) and up to four completed results.
  Processing time budget approx 7 min. Render may suspend or restart.
- Returned signed media links may be expired, IP-restricted or unavailable on
  Render. Flowly API success does not guarantee media transfer; no access-control
  bypass or alternate provider is used. Flowly is the sole media extraction API.
- This is a public tool for media with download permission and platform-allowed
  use. Do not upload credentials or use private/restricted media.

## New deploy only (not needed for existing site)

Render New Web Service -> connect own GitHub repository -> Docker runtime ->
Free instance -> main branch -> root Dockerfile -> health check /health.
Set environment variables as above. Existing custom domain should remain;
new deployment instructions: https://render.com/docs/custom-domains and
https://render.com/docs/configure-cloudflare-dns . Do not delete unrelated DNS
records. For new Blueprint deployments only, render.yaml lists secret prompts.
Free quotas, hosting bandwidth and availability can change.

## SEO

- https://xiooy.com/sitemap.xml (32 URLs)
- https://xiooy.com/robots.txt
- https://xiooy.com/founder
- https://xiooy.com/blog (24 original posts)
- Submit sitemap.xml in Google Search Console, verify important pages.
  SEO ranking/indexing not guaranteed. Review privacy/terms before launch.

## Local tests

Python 3.12+, FFmpeg and FFprobe on PATH.
```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python app.py
```
Tests use simulated Flowly API/HTTP responses, generated local media and real
FFmpeg conversion. Live API, live Render deployment and browser visual QA
are not verified. Never put actual secrets in test fixtures.
