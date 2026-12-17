# XIOOY — Render Free Deployment

YouTube MP4, MP3, JPG thumbnail ra playlist MP3 ZIP tools, Founder page (Trader Pasang), 24 original English blog guides, sitemap, robots, responsive mobile UI.

Yo project tapai ko purano app.py ko playlist/MP3 ZIP ra background progress concept lai base banayera Render Free ko lagi redesign gareko ho. Original app.py change gareko chaina.

## V2 update (existing Render deployment)

- Purano 3 requests / 10 minutes ra thumbnail time-based request limit hataeko chha.
- One active media job, 80 MiB output, duration ra processing limits chai rakheko chha.
- Official newer yt-dlp nightly release 2026.12.14.235905.dev0 pin gareko chha; dependency install/build ma Node, FFmpeg ra yt-dlp version verify hunchha.
- Network timeout 25 seconds, bounded retry, detailed warnings ra classified error messages.
- Render backend live YouTube test gareko chaina; extractor update le player response problem solve garna sakchha, tara network/YouTube restrictions bhaye guarantee chaina. Cookies, proxies or access-control bypass features chainan.
- Existing GitHub repo ma V2 ZIP ka files root mai overwrite garnus (app.py, requirements.txt, Dockerfile, templates/policy.html, README.md, tests/test_app.py changed). Commit/push main, Render auto-deploy ko wait garnus. DNS change nagarnus.
- If error remains, Render Logs ma yt-dlp warning (especially network timeout, 403, or player response message) check garnus. Temporary detailed debug garna Render Environment ma YTDLP_DEBUG=1 set garna milchha; diagnosis pachi remove garnus.

## 1. GitHub ma upload garnus

1. ZIP extract garnus.
2. https://github.com/new kholera free repository banaunus. Repository name **xiooy**.
3. **Add file → Upload files** (empty repo ma "uploading an existing file") click garnus.
4. Extract bhayeko folder bhitra ko files ra folders sabai upload garnus. Repository ko root mai app.py, Dockerfile, requirements.txt, render.yaml, articles.json, templates/ ra static/ hunu parchha. Extra nested xiooy folder nabanaunus.
5. Commit changes garnus. Private repository pani connect garna milchha.

Git Bash use garne ho bhane folder kholera:
```bash
git init
git add .
git commit -m "Deploy XIOOY"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/xiooy.git
git push -u origin main
```
YOUR-USERNAME lai tapai ko GitHub username le replace garnus. GitHub ma sign-in/authorization garnu parna sakchha.

## 2. Render ma deploy garnus (free)

1. https://dashboard.render.com/ ma GitHub account bata sign in garnus.
2. New → Web Service.
3. xiooy GitHub repository select garnus. GitHub le permission mage xiooy repo ko access dinus.
4. Settings:
   - Name: xiooy (available chaina bhane xiooy-app)
   - Language / Runtime: Docker (Python runtime choose nagarnus)
   - Branch: main
   - Root Directory: blank, repository root
   - Region: Singapore (available bhaye; natra any available region)
   - Dockerfile Path: ./Dockerfile
   - Instance Type: Free (paid option choose nagarnus)
   - Health Check Path: /health
5. Environment Variables ma SITE_URL = https://xiooy.com, TRUST_PROXY = 1 rakhnu.
6. Deploy Web Service click garnus ra build logs hernus. Dockerfile le Python, FFmpeg, Node.js ra yt-dlp install garchha; build/start commands manually set garnu pardaina.
7. Render le diyeko actual https://YOUR-SERVICE.onrender.com URL kholera home, MP3, thumbnail, blog ra founder page hernus.

Alternative: New → Blueprint bata repository connect garda included render.yaml le free Docker web service banaune configuration dinchha. Web Service ra Blueprint dubai nagarnus; euta matra use garnus.

**Billing:** Free instance ra free workspace choose garnus. Bank card add garnu awashyak hudaina bhane add nagarnus. Render pricing/free limits change huna sakchhan; dashboard ko current plan confirm garnus. Free limit exceed bhaye service suspend huna sakchha. Domain renewal, tapai ko network ra external charges chuttai hun.

## 3. xiooy.com domain Cloudflare sanga connect garnus

Render deploy successful bhayepachhi:

1. Render service → Settings → Custom Domains → Add Custom Domain → xiooy.com.
2. Render ma www.xiooy.com automatic add bhayena bhane add garnus, yadi www pani use garna chahanu hunchha.
3. https://dash.cloudflare.com → xiooy.com → DNS → Records.
4. Afnai service ko actual Render address copy garnus (example matra: xiooy.onrender.com).
5. Yo record banaunus:

| Type | Name | Target | Proxy | TTL |
|---|---|---|---|---|
| CNAME | @ | actual-name.onrender.com | DNS only (grey cloud) | Auto |
| CNAME | www | actual-name.onrender.com | DNS only (grey cloud) | Auto |

Root/www ma purano conflicting website record matra replace garnus. Email ko MX/TXT ra unrelated subdomain ko records delete nagarnus. Render ko instruction anusar root/www ko conflicting AAAA hataunus. DNS change le purano website replace hunchha, tesaile use ma chha bhane pahile backup garnus.

6. Render ma Verify button click garnus. Certificate issue huna time lagna sakchha.
7. https://xiooy.com kholera check garnus. SSL Render le manage garchha. Cloudflare Tunnel chaidaina. DNS only rakhnu sajilo chha. Pachi orange cloud use garne ho bhane TLS Full (strict) set garnus, Flexible nagarnus.

Official guides:
- https://render.com/docs/free
- https://render.com/docs/docker
- https://render.com/docs/custom-domains
- https://render.com/docs/configure-cloudflare-dns
- https://render.com/pricing

## 4. SEO and Search Console

- Public sitemap: https://xiooy.com/sitemap.xml (32 unique URLs)
- Robots: https://xiooy.com/robots.txt
- Blog: https://xiooy.com/blog (24 original English short guides)
- Founder: https://xiooy.com/founder (tapai ko supplied text)
- Pratyek article ma title, description, canonical URL, article structured data ra related links chhan.
- Google Search Console: https://search.google.com/search-console
  1. Domain property ma xiooy.com add garnus.
  2. Google le diyeko verification TXT Cloudflare DNS ma add garnus.
  3. Verification pachi Sitemaps ma sitemap.xml submit garnus.
  4. Important pages URL Inspection bata check garnus.
- Google ranking, traffic ya indexing guarantee hudaina. Posts lai original screenshots, examples, creator experience ra timely updates le improve garnu ramro. Articles edit garna build_articles.py change garera python build_articles.py run garnus, athawa articles.json direct edit garnus.

## 5. Important free server limits

- 15 minutes inactive huda Render sleep hunchha; next visitor aaye start hunchha, around one minute lagna sakchha. Tapai ko PC off bhaye pani cloud service independent chha.
- Free workspace ma current bandwidth/storage/compute caps chhan. Public website ma downloads le bandwidth quickly consume garchha. Current pricing hernus.
- App limit: no per-IP or global time-based request cap. One media conversion and up to three thumbnail requests can process simultaneously. Render free bandwidth and hosting limits still apply.
- MP4 360/480/720p ceiling; MP3 128/192/320 kbps encoding; source quality ra formats availability ma depend garchha.
- Single video: up to 20 min. Playlist: first 5 entries, each up to 10 min.
- Final file/ZIP: 80 MiB maximum. Temporary processing budget: about 240 MiB per active job. Job timeout: 7 minutes.
- Up to 4 completed jobs are retained for about 20 minutes; earlier deletion/restart possible. Files permanent storage hoina.
- Free cloud server ko IP lai YouTube le deny garna sakchha. Bot verification, private/restricted content ra other unsupported formats lai bypass garne features chainan. Account password/cookies required chainan. Media downloads working guarantee hudaina.
- YouTube ko terms ra copyright permissions follow garnus. Afno media, explicitly permitted content ra platform le allow gareko download ko lagi matra use garnus. Original creator exports/official methods preferable.
- Site ma ad network, tracking analytics, login, paid database ya paid API chaina.
- 24 blog posts ko content automatically publishable chha tara live Google SEO performance test gareko chaina. Privacy/terms pages draft general text hun; public launch agadi tapai le actual operator details ra policies review garnus.

## 6. Test / local development

Python 3.12+, FFmpeg, Node 22+ system PATH ma install garnus.

```bash
python -m pip install -r requirements.txt
python app.py
```
http://127.0.0.1:5000 open garnus. Render ma Docker automatically dependencies install garchha.

```bash
python -m unittest discover -s tests -v
```

Local tests mocked media data use garchhan; actual YouTube network download, Docker image build or live Render deployment verify gareko chaina. Browser visual QA pani browser binary unavailable bhayeko le complete bhayena. Real authorized link testing Render live bhaye pachi garnus. If yt-dlp becomes outdated, update requirements.txt to a tested newer release and redeploy. Do not add cookies or proxies to try bypassing restrictions.

**Support/troubleshooting:** Render Logs hernus. Cloudflare domain certificate verify nabhaye DNS only ra actual CNAME target confirm garnus. MP3/MP4 error bhaye official permitted download method use garnus.
