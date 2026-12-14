import { useMemo, useState } from 'react';
import { ArrowDownToLine, AudioLines, Check, ChevronDown, CircleHelp, Clipboard, Download, Globe2, Instagram, Link2, ShieldCheck, Sparkles, Video, Youtube } from 'lucide-react';

type Platform = 'YouTube' | 'Instagram' | 'TikTok' | 'Facebook' | 'Snapchat' | 'Unknown';
const platforms: Platform[] = ['YouTube', 'Instagram', 'TikTok', 'Facebook', 'Snapchat'];
function detectPlatform(raw: string): Platform {
  try {
    const host = new URL(raw).hostname.toLowerCase().replace(/^www\./, '');
    if (host === 'youtube.com' || host === 'youtu.be' || host.endsWith('.youtube.com')) return 'YouTube';
    if (host === 'instagram.com' || host.endsWith('.instagram.com')) return 'Instagram';
    if (host === 'tiktok.com' || host.endsWith('.tiktok.com')) return 'TikTok';
    if (host === 'facebook.com' || host === 'fb.watch' || host.endsWith('.facebook.com')) return 'Facebook';
    if (host === 'snapchat.com' || host.endsWith('.snapchat.com')) return 'Snapchat';
  } catch { /* invalid URL */ }
  return 'Unknown';
}
const descriptions: Record<Platform, string> = {
  YouTube: 'YouTube link detected. Availability depends on the content owner’s permissions and YouTube’s approved download options.',
  Instagram: 'Instagram link detected. Public link information and downloads are limited by account type, permissions and Meta’s platform rules.',
  TikTok: 'TikTok link detected. Use platform-authorized downloads or content you have permission to save.',
  Facebook: 'Facebook link detected. Availability depends on privacy settings, permissions and supported official features.',
  Snapchat: 'Snapchat link detected. Private or protected content is not available for unauthorized extraction.',
  Unknown: 'Paste a valid link from one of the five supported platforms.'
};
function App() {
  const [url, setUrl] = useState('');
  const [copied, setCopied] = useState(false);
  const [checked, setChecked] = useState(false);
  const platform = useMemo(() => detectPlatform(url.trim()), [url]);
  const valid = platform !== 'Unknown';
  async function analyze() {
    setChecked(true);
    if (!valid) return;
    try {
      await fetch('/api/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: url.trim() }) });
    } catch { /* UI remains useful when API is not deployed locally */ }
  }
  async function paste() {
    try { setUrl(await navigator.clipboard.readText()); } catch { /* clipboard permission may be denied */ }
  }
  return <main>
    <nav className="nav wrap"><a className="brand" href="#"><span className="brand-mark">x</span><span>xiooy<span className="dot">.</span></span></a><div className="nav-right"><span className="status"><i/> Free media tools</span><a className="nav-link" href="#how">How it works</a></div></nav>
    <section className="hero wrap">
      <div className="eyebrow"><Sparkles size={14}/> ONE LINK. SIMPLE MEDIA TOOLS.</div>
      <h1>Your media.<br/><span>Made accessible.</span></h1>
      <p className="sub">A simple place to work with links from your favourite platforms — with clear options based on availability and permission.</p>
      <div className="platforms">{platforms.map((p, i) => <span className="platform" key={p}><b className={'picon p'+i}>{p==='YouTube'?<Youtube/>:p==='Instagram'?<Instagram/>:p==='TikTok'?'♪':p==='Facebook'?'f':'◉'}</b>{p}</span>)}</div>
      <div className="input-card">
        <label htmlFor="url">PASTE YOUR VIDEO OR POST LINK</label>
        <div className="input-row"><Link2 className="link-icon"/><input id="url" value={url} onChange={e=>{setUrl(e.target.value);setChecked(false)}} onKeyDown={e=>e.key==='Enter'&&analyze()} placeholder="https://..."/><button className="paste" onClick={paste}><Clipboard size={16}/> Paste</button></div>
        <button className="primary" onClick={analyze}><Sparkles size={17}/> Analyze link <ArrowDownToLine size={17}/></button>
        {checked && <div className={'result '+(valid?'good':'bad')}><div className="result-head">{valid?<Check size={18}/>:<CircleHelp size={18}/>} {valid?platform+' detected':'Link not recognized'}</div><p>{descriptions[platform]}</p>{valid&&<div className="result-note"><ShieldCheck size={16}/> We only support content and actions that are authorized and technically available.</div>}</div>}
        <div className="secure"><ShieldCheck size={14}/> No account required <span>·</span> We do not save pasted links in this starter</div>
      </div>
      <div className="trust"><span><Globe2 size={15}/> Built for everyone</span><span><ShieldCheck size={15}/> Permission-first tools</span><span><Sparkles size={15}/> Simple experience</span></div>
    </section>
    <section className="features wrap" id="how"><div className="section-head"><div className="eyebrow">TOOLS & CAPABILITIES</div><h2>Everything in one simple place.</h2><p>Available features depend on the source platform, content permissions and supported workflows.</p></div>
      <div className="feature-grid"><article><div className="feature-icon"><Video/></div><h3>Video tools</h3><p>Work with video files and authorized downloads in supported formats.</p></article><article><div className="feature-icon"><AudioLines/></div><h3>Audio tools</h3><p>MP3 conversion for files you own or have permission to convert.</p></article><article><div className="feature-icon"><Download/></div><h3>Thumbnails & details</h3><p>View available thumbnails and public metadata where permitted.</p></article></div>
    </section>
    <footer className="wrap footer"><a className="brand" href="#"><span className="brand-mark">x</span><span>xiooy<span className="dot">.</span></span></a><span>© {new Date().getFullYear()} Xiooy. Use media responsibly.</span><div><a href="#privacy">Privacy</a><a href="#terms">Terms</a><a href="mailto:support@xiooy.com">Contact</a></div></footer>
  </main>;
}
export default App;
