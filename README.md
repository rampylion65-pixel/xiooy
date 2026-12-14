# Xiooy

YouTube-only single-video and playlist utility. Use it only for content you own or have permission to download. The service does not bypass YouTube sign-in, age, region, membership, or other access restrictions.

## Architecture

- Vite 5 / React 18 / TypeScript / Tailwind / Framer Motion frontend.
- Cloudflare Worker + Hono API, D1 job/rate-limit records, KV status cache and Turnstile.
- Oracle Cloud Always Free ARM VM runs Python, yt-dlp and FFmpeg. It binds to `127.0.0.1:8080` only.
- cloudflared publishes the VM API at `https://mp3.xiooy.com`; no inbound application port is opened.
- Worker-to-VM calls use HMAC-SHA256 with a 60-second timestamp window.

**Important operational notes:** Oracle Always Free capacity is region-dependent and not guaranteed. Free-tier quotas and eligibility can change. Domain registration is excluded. Cloudflare's current free-plan limits apply. The project does not guarantee $0 usage in every region/account, and you should monitor Oracle and Cloudflare quotas. Do not enable paid resources.

## Requirements

Node.js 20+, npm, Cloudflare account with Workers/Pages/D1/KV/Turnstile, and an Oracle Cloud account with an eligible Always Free Ampere A1 instance. Configure a Turnstile widget for `xiooy.com` and `www.xiooy.com`.

## 1. Oracle VM

Create an Always Free Ampere A1 VM, Ubuntu 22.04. Ensure your account actually has Always Free capacity before proceeding.

```bash
sudo apt update && sudo apt install -y python3 python3-pip python3-venv ffmpeg curl ufw
sudo useradd --system --home /opt/xiooy --shell /usr/sbin/nologin xiooy
sudo mkdir -p /opt/xiooy /var/lib/xiooy/downloads /etc/xiooy
sudo chown -R xiooy:xiooy /opt/xiooy /var/lib/xiooy
sudo python3 -m venv /opt/xiooy
sudo /opt/xiooy/bin/pip install --upgrade pip
```

Copy `backend/app.py` and `backend/requirements.txt` to `/opt/xiooy/`, then:

```bash
sudo cp backend/app.py backend/requirements.txt /opt/xiooy/
sudo chown -R xiooy:xiooy /opt/xiooy
sudo -u xiooy /opt/xiooy/bin/pip install -r /opt/xiooy/requirements.txt
sudo install -m 0644 backend/systemd/xiooy.service /etc/systemd/system/xiooy.service
```

Create a long random HMAC secret once, and use exactly the same value in the VM environment and Worker secret:

```bash
openssl rand -hex 32
sudo sh -c 'printf "ORACLE_HMAC=%s\n" "PASTE_THE_GENERATED_SECRET" > /etc/xiooy/env'
sudo chmod 600 /etc/xiooy/env
sudo systemctl daemon-reload
sudo systemctl enable --now xiooy.service
sudo systemctl status xiooy.service
```

Install cloudflared using Cloudflare's official Linux package instructions for Ubuntu/ARM64. Authenticate the tunnel:

```bash
cloudflared tunnel login
cloudflared tunnel create xiooy-mp3
cloudflared tunnel route dns xiooy-mp3 mp3.xiooy.com
```

Copy the generated tunnel UUID and credentials path into `backend/cloudflared/config.yml`, then install it:

```bash
sudo mkdir -p /etc/cloudflared
sudo cp backend/cloudflared/config.yml /etc/cloudflared/config.yml
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

The tunnel must route only to `http://127.0.0.1:8080`. Configure the firewall:

```bash
sudo ufw default deny incoming
sudo ufw allow 22/tcp
sudo ufw enable
```

Do not open port 8080 in the VM firewall or Oracle security list. The systemd unit runs Gunicorn on loopback only.

Install cleanup cron:

```bash
sudo install -m 0755 backend/cron/cleanup.sh /usr/local/sbin/xiooy-cleanup
echo '*/30 * * * * root /usr/local/sbin/xiooy-cleanup' | sudo tee /etc/cron.d/xiooy-cleanup
```

The VM keeps active job state in process memory; a VM/service restart interrupts in-flight work. Temporary file cleanup runs every 30 minutes. Worker D1 records are authoritative for public job lookup, but this initial implementation does not recover interrupted VM jobs automatically.

## 2. Cloudflare Worker, D1 and KV

From the repository root:

```bash
npm install
npx wrangler login
npx wrangler d1 create xiooy-db
```

Paste the returned `database_id` into `wrangler.toml`, replacing `REPLACE_WITH_D1_DATABASE_ID`.

```bash
npx wrangler d1 execute xiooy-db --file=./worker/schema.sql --remote
npx wrangler kv namespace create JOBS
```

Paste the returned KV namespace `id` into `wrangler.toml`, replacing `REPLACE_WITH_KV_NAMESPACE_ID`.

Set secrets. Use the exact HMAC secret installed on the VM:

```bash
npx wrangler secret put TURNSTILE_SECRET
npx wrangler secret put IP_SALT
npx wrangler secret put ORACLE_HMAC
```

Deploy the API:

```bash
npm run deploy:api
```

## 3. Frontend and Turnstile

Create a Turnstile widget in Cloudflare for `xiooy.com` and `www.xiooy.com`. Add its site key to `.env.production`:

```bash
printf 'VITE_TURNSTILE_KEY=PASTE_TURNSTILE_SITE_KEY\n' > .env.production
```

The frontend mounts Cloudflare Turnstile explicitly using `VITE_TURNSTILE_KEY`. The server rejects every POST without a verified token. If the site key is absent, the UI displays a configuration warning and POST requests remain unavailable.

Build and deploy Pages:

```bash
npm run build
npx wrangler pages project create xiooy
npx wrangler pages deploy dist --project-name=xiooy
```

In Cloudflare DNS, add `xiooy.com` and `www` and attach the Pages custom domain. Bind the Worker to `xiooy.com/api/*` (and `www.xiooy.com/api/*` if serving www) using Worker routes. Ensure Pages does not shadow the API route. Configure `mp3.xiooy.com` to the cloudflared tunnel.

## 4. Local development

```bash
npm install
npm run dev
```

For local Worker development, configure local D1/KV bindings and secrets using Wrangler. The VM API is intentionally not exposed publicly except through the authenticated tunnel hostname.

## API

- `POST /api/resolve`: YouTube URL validation, oEmbed metadata, playlist flat preview.
- `GET /api/thumbnail?id=VIDEO_ID`: cached YouTube thumbnail proxy with maxres/hq fallback.
- `POST /api/download`: single MP3 192kbps, MP4 H.264/AAC preference, or thumbnail.
- `POST /api/jobs`: enqueue playlist conversion (1–100 items).
- `GET /api/jobs/:id`: status.
- `GET /api/jobs/:id/stream`: SSE progress.
- `GET /api/jobs/:id/zip`: ZIP download.

All POST endpoints require Turnstile and are rate-limited at 20 requests/minute per salted IP hash. Bulk jobs are limited to five per hour per salted IP hash.

## Before production launch

This repository is a deployable starting implementation, not evidence of a live deployment or an independently audited production service. Verify the Oracle tunnel and secrets, test D1/KV bindings, test restricted and ordinary videos, verify ZIP downloads and SSE behavior, and run Lighthouse on the deployed domain. The Worker SSE route currently emits D1 snapshots; the browser also has a polling fallback. Do not advertise a Lighthouse score until measured.

The Worker/VM interface and runtime quotas should be load-tested. yt-dlp and YouTube behavior can change; keep yt-dlp updated and review YouTube terms and applicable copyright law.
