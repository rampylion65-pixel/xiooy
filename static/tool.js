(() => {
  const form = document.getElementById('download-form');
  const url = document.getElementById('url'), quality = document.getElementById('quality');
  const submit = document.getElementById('submit'), status = document.getElementById('status');
  const message = document.getElementById('message'), progress = document.getElementById('progress');
  const progressLine = document.getElementById('progress-line'), percent = document.getElementById('percent');
  const file = document.getElementById('file'), mode = form.dataset.mode;
  let busy = false;
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  function show(text, error = false, pct = null) {
    status.hidden = false; status.classList.toggle('error', error); message.textContent = text;
    progressLine.hidden = pct === null;
    if (pct !== null) { progress.value = pct; percent.textContent = Math.round(pct) + '%'; }
  }
  async function responseError(res) {
    try { return (await res.json()).error || 'The request could not be completed.'; }
    catch { return 'The server is starting or temporarily unavailable. Try again in a moment.'; }
  }
  document.getElementById('paste').addEventListener('click', async () => {
    try { url.value = (await navigator.clipboard.readText()).trim(); url.dispatchEvent(new Event('input')); }
    catch { url.focus(); show('Use Ctrl+V or your device’s Paste command.'); }
  });
  function previewId(value) {
    try {
      const u = new URL(value);
      if (!['http:', 'https:'].includes(u.protocol)) return null;
      let id;
      if (u.hostname === 'youtu.be') id = u.pathname.split('/')[1];
      else if (['www.youtube.com','youtube.com','m.youtube.com','music.youtube.com'].includes(u.hostname)) id = u.pathname === '/watch' ? u.searchParams.get('v') : u.pathname.match(/^\/(shorts|live|embed)\/([\w-]{11})\/?$/)?.[2];
      return id && /^[\w-]{11}$/.test(id) ? id : null;
    } catch { return null; }
  }
  function preview() {
    if (mode !== 'thumbnail') return;
    const box = document.getElementById('preview'), img = document.getElementById('thumbnail-image'), note = document.getElementById('preview-note');
    const id = previewId(url.value.trim());
    box.hidden = !id; img.hidden = !id;
    if (id) {
      img.src = 'https://i.ytimg.com/vi/' + id + '/' + quality.value + '.jpg';
      note.textContent = 'Selected thumbnail preview.';
      img.onerror = () => { img.hidden = true; note.textContent = 'This size may be unavailable. Try another quality.'; };
      img.onload = () => { img.hidden = false; note.textContent = img.naturalWidth + ' × ' + img.naturalHeight + ' pixels (preview)'; };
    } else img.removeAttribute('src');
  }
  url.addEventListener('change', preview); quality.addEventListener('change', preview);
  form.addEventListener('submit', async e => {
    e.preventDefault(); if (busy || !form.reportValidity()) return;
    busy = true; submit.disabled = true; file.hidden = true; file.removeAttribute('href');
    show('Connecting to the server…', false, mode === 'thumbnail' ? null : 0);
    const payload = {url: url.value.trim(), mode, quality: quality.value, authorized: document.getElementById('authorized').checked};
    try {
      if (mode === 'thumbnail') {
        preview();
        const res = await fetch('/api/thumbnail', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
        if (!res.ok) throw Error(await responseError(res));
        const blob = await res.blob(), objectUrl = URL.createObjectURL(blob);
        const anchor = document.createElement('a');
        anchor.href = objectUrl; anchor.download = 'xiooy_' + previewId(payload.url) + '_' + payload.quality + '.jpg';
        anchor.click(); setTimeout(() => URL.revokeObjectURL(objectUrl), 15000);
        show('Thumbnail prepared. Your browser should save the image.'); return;
      }
      const res = await fetch('/api/start', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
      if (!res.ok) throw Error(await responseError(res));
      const {job} = await res.json();
      const end = Date.now() + 9 * 60 * 1000;
      let failures = 0;
      while (Date.now() < end) {
        await sleep(1500);
        let r;
        try { r = await fetch('/api/status/' + encodeURIComponent(job), {cache:'no-store'}); failures = 0; } catch { if (++failures >= 4) throw Error('Connection lost. Try again.'); continue; }
        if (!r.ok) throw Error(await responseError(r));
        const state = await r.json();
        show(state.message, state.state === 'error', state.state === 'error' ? null : state.progress);
        if (state.state === 'error') break;
        if (state.state === 'ready') {
          file.href = '/api/file/' + encodeURIComponent(job); file.download = state.filename || 'xiooy';
          file.textContent = 'Save file · ' + (state.size / 1048576).toFixed(1) + ' MiB ↓'; file.hidden = false; break;
        }
      }
      if (Date.now() >= end) throw Error('The request took too long. Please try again.');
    } catch (err) { show(err.message || 'Something went wrong. Try again.', true); }
    finally { busy = false; submit.disabled = false; }
  });
})();
