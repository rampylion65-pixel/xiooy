interface Env { DB?: D1Database; APP_ENV?: string }
interface D1Database { prepare(query: string): { bind(...values: unknown[]): { run(): Promise<unknown> } } }
const allowedHosts = ['youtube.com','youtu.be','instagram.com','tiktok.com','facebook.com','fb.watch','snapchat.com'];
function platformFor(host: string): string | null {
  const h = host.toLowerCase().replace(/^www\./, '');
  if (h === 'youtu.be' || h === 'youtube.com' || h.endsWith('.youtube.com')) return 'YouTube';
  if (h === 'instagram.com' || h.endsWith('.instagram.com')) return 'Instagram';
  if (h === 'tiktok.com' || h.endsWith('.tiktok.com')) return 'TikTok';
  if (h === 'facebook.com' || h === 'fb.watch' || h.endsWith('.facebook.com')) return 'Facebook';
  if (h === 'snapchat.com' || h.endsWith('.snapchat.com')) return 'Snapchat';
  return null;
}
function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' } });
}
export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === '/api/health') return json({ ok: true, service: 'xiooy-api' });
    if (url.pathname !== '/api/analyze' || request.method !== 'POST') return json({ error: 'Not found' }, 404);
    const length = Number(request.headers.get('content-length') || 0);
    if (length > 4096) return json({ error: 'Request too large' }, 413);
    let body: { url?: string };
    try { body = await request.json() as { url?: string }; } catch { return json({ error: 'Invalid JSON' }, 400); }
    if (typeof body.url !== 'string' || body.url.length > 2048) return json({ error: 'A valid URL is required' }, 400);
    let parsed: URL;
    try { parsed = new URL(body.url); } catch { return json({ error: 'Invalid URL' }, 400); }
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return json({ error: 'Only HTTP(S) URLs are supported' }, 400);
    const platform = platformFor(parsed.hostname);
    if (!platform) return json({ error: 'Unsupported platform' }, 422);
    // Deliberately do not fetch the submitted URL: this avoids SSRF and does not extract media.
    try { await env.DB?.prepare('INSERT INTO usage_events (platform, action) VALUES (?, ?)').bind(platform, 'analyze').run(); } catch { /* analytics must not block service */ }
    return json({
      ok: true,
      platform,
      url: parsed.origin + parsed.pathname,
      capabilities: ['link_recognition'],
      message: 'Platform recognized. Media access depends on platform permissions and supported official workflows.',
      downloads: { mp3: 'not_enabled', mp4: 'not_enabled' }
    });
  }
};
