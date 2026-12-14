# Xiooy.com — Cloudflare starter

A public, mobile-first media-tools starter for YouTube, Instagram, TikTok, Facebook and Snapchat.

## Important scope
This starter provides URL recognition, a responsive frontend, a Cloudflare Worker API, rate-limit hooks, and an honest capability response. It does **not** bypass platform restrictions or extract protected media. MP3/MP4 downloads should only be enabled for content the visitor owns, has permission to download, or that the platform explicitly makes downloadable.

Cloudflare Free is suitable for the lightweight site/API, not reliable heavy video extraction or FFmpeg transcoding. Do not advertise unrestricted downloads until a lawful, supported provider workflow exists.

## Stack
- Vite + React + TypeScript
- Cloudflare Worker (API)
- Wrangler
- D1 schema included for future usage records
- No customer login required for the initial release

## Local development
1. Install Node.js 20+.
2. Run `npm install`.
3. Run `npm run dev`.

## Deploy
1. Create a Cloudflare account and install Wrangler: `npm install`.
2. Authenticate: `npx wrangler login`.
3. Create a D1 database: `npx wrangler d1 create xiooy-db`.
4. Copy the returned database ID into `wrangler.toml`.
5. Apply schema: `npx wrangler d1 execute xiooy-db --file=./schema.sql`.
6. Deploy Worker: `npm run deploy:api`.
7. Add `www.xiooy.com` / apex domain to Pages and configure the Pages project to serve the `dist` directory. The Worker route above handles `/api/*` on `xiooy.com`; update the route if you choose a different canonical hostname.
8. Build frontend: `npm run build`.
9. Deploy frontend to Cloudflare Pages using the `dist` directory, or connect this repository to Pages.
10. Add `xiooy.com` in Cloudflare and follow its DNS instructions. Keep domain renewal with your registrar.

## Before public launch
- Add Turnstile site/secret keys and validate tokens in the Worker.
- Configure Cloudflare rate limiting/WAF rules.
- Add a privacy policy, terms, copyright/takedown contact and abuse reporting.
- Do not store third-party media files without rights.
- Add official API integrations only after reviewing each platform's current developer terms.
