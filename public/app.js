// UNSEEN SACH Studio: 3-step flow (Source -> Scenes + AI -> Render + Publish), one-time unlock per device.
const $ = (s, r = document) => r.querySelector(s);
const h = (tag, attrs = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs || {})) { if (k.startsWith('on')) e[k] = v; else if (k === 'html') e.innerHTML = v; else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v); } for (const c of kids.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : String(c)); return e; };
let key = localStorage.getItem('us.key') || '', state = null, step = Math.min(5, Number(localStorage.getItem('us.step') || 1)), pick = null;

// one-time device link: /#k=KEY stores the key and cleans the address bar
if (location.hash.startsWith('#k=')) { key = decodeURIComponent(location.hash.slice(3)); localStorage.setItem('us.key', key); history.replaceState(null, '', location.pathname); }

function note(t, bad = false) { const n = $('#notice'); n.textContent = t || ''; n.className = bad ? 'bad' : t ? 'ok' : ''; if (t && !bad) setTimeout(() => n.textContent === t && (n.textContent = '', n.className = ''), 4000); }
async function api(op, body = {}) {
  const r = await fetch('/api/proxy', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + key }, body: JSON.stringify({ op, ...body }) });
  if (r.status === 401 || r.status === 403) { localStorage.removeItem('us.key'); key = ''; gate(); throw Error('Key galat hai, dobara daalo'); }
  let d; try { d = await r.json(); } catch { throw Error('Server se sahi jawab nahi aaya, thodi der baad try karo'); }
  if (!r.ok) throw Error(d.detail || d.error || 'Kuch galat hua');
  return d;
}
const btn = (label, fn, cls = '') => h('button', { class: cls, onclick: async (e) => { const b = e.currentTarget; b.disabled = true; try { const m = await fn(); if (m) note(m); } catch (err) { note(err.message, true); } finally { b.disabled = false; } } }, label);
async function load() { state = await api('state'); Object.assign(state, { instant: state.instant, canva_ready: state.canva_ready }); render(); }
async function act(op, body, msg) { const r = await api(op, body); await load(); return msg || r.message || 'Ho gaya ✓'; }

// ------------------------------------------------------------------ helpers
const tz = () => state.settings.timezone || 'Asia/Kolkata';
const fmt = (iso) => new Intl.DateTimeFormat('en-IN', { timeZone: tz(), day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso));
const dayOf = (iso) => new Intl.DateTimeFormat('en-CA', { timeZone: tz() }).format(new Date(iso));
const STATUS = { queued: ['Line mein', 'q'], running: ['Ban raha hai…', 'run'], retry: ['Dobara try hoga', 'warn'], failed: ['Fail', 'bad'], held: ['Ruka hai', 'warn'],
  review: ['Approval chahiye', 'rev'], processing: ['YouTube par (private)', 'ok'], scheduled: ['Scheduled', 'ok'], published: ['Live ✓', 'live'] };
const pill = (s) => { const [t, c] = STATUS[s] || [s, 'q']; return h('span', { class: 'st ' + c }, t); };
const srcOf = (id) => state.sources.find((s) => s.id === id) || {};
const card = (title, ...kids) => h('section', { class: 'card' }, h('h3', {}, title), ...kids);
function putFile(slot, file, onp) { return new Promise((ok, bad) => { const x = new XMLHttpRequest(); x.open('POST', slot.url); x.setRequestHeader('Authorization', slot.token); x.setRequestHeader('X-Bz-File-Name', encodeURIComponent(slot.name)); x.setRequestHeader('Content-Type', 'b2/x-auto'); x.setRequestHeader('X-Bz-Content-Sha1', 'do_not_verify'); x.upload.onprogress = (e) => e.lengthComputable && onp(e.loaded / e.total); x.onload = () => (x.status === 200 ? ok() : bad(Error('Upload fail: HTTP ' + x.status))); x.onerror = () => bad(Error('Upload ruk gaya (network)')); x.send(file); }); }

// ------------------------------------------------------------------ step 1: source
function linkKind(v) {
  try { const u = new URL(v.startsWith('http') ? v : 'https://' + v); const host = u.hostname.replace(/^www\.|^m\./, ''); const path = u.pathname.split('/').filter(Boolean);
    if (host === 'youtube.com' && path[0] && (path[0].startsWith('@') || path[0] === 'channel' || path[0] === 'c')) return 'youtube';
    if (host === 'instagram.com' && path.length === 1) return 'instagram';
    if (/youtube\.com|youtu\.be|instagram\.com|facebook\.com|tiktok\.com/.test(host)) return 'post';
    return 'file'; } catch { return v.startsWith('@') ? 'youtube' : /^[\w.]+$/.test(v) ? 'instagram' : 'bad'; }
}
function stepSource() {
  const s = state.settings, input = h('input', { placeholder: 'YouTube channel / Instagram page / audio-video file link' });
  const own = h('input', { type: 'checkbox' }); const hint = h('small', { class: 'muted' }, 'Link daalo, baaki tool khud karega.');
  input.oninput = () => { const k = linkKind(input.value.trim()); hint.textContent = { youtube: '▶ YouTube channel: pin hoga, naye videos khud aate rahenge', instagram: '📸 Instagram page: pin hoga', file: '⬇️ File link: seedha Media Tray mein jayegi', post: '⚠ Single post/reel link nahi chalta: channel/page ka link ya file daalo', bad: 'Link sahi nahi lag raha' }[k] || ''; };
  const add = btn('➕ Add karo', async () => {
    const v = input.value.trim(); const k = linkKind(v); if (!v) throw Error('Pehle link daalo');
    if (k === 'youtube' || k === 'instagram') { await api('pin', { platform: k, handle: v, auth: own.checked ? 'authorized' : 'metadata' }); input.value = ''; await api('pins_check', {}).catch(() => {}); await load(); return 'Pin ho gaya ✓ videos list ho rahe hain'; }
    if (k === 'file') { if (!own.checked) throw Error('Tick karo: ye media mera hai / permission hai'); const r = await act('tray_import_url', { urls: [v], rights: true }); input.value = ''; return r; }
    throw Error('Ye link support nahi hai: channel/page link ya file link do');
  }, 'primary');
  const drop = h('label', { class: 'drop' }, h('b', {}, '⬆️ Audio / video yahan chhodo'), h('small', {}, 'MP3 · M4A · WAV · MP4 · max 180 MB · seedha cloud tray mein'), h('input', { type: 'file', multiple: true, accept: 'audio/*,video/*', hidden: true }));
  const bar = h('div', { class: 'bar' }, h('i'));
  const upload = async (files) => { if (!files.length) return; if (!own.checked) return note('Upload se pehle tick karo: ye media mera hai / permission hai', true);
    try { const { slots } = await api('tray_slots', { files: [...files].map((f) => ({ name: f.name, size: f.size })) });
      for (let i = 0; i < files.length; i++) await putFile(slots[i], files[i], (p) => (bar.firstChild.style.width = ((i + p) / files.length * 100) + '%'));
      note(await act('tray_add', { rights: true, items: slots.map((x, i) => ({ name: x.name, title: files[i].name.replace(/\.[^.]+$/, '') })) })); } catch (e) { note(e.message, true); } finally { bar.firstChild.style.width = 0; } };
  drop.querySelector('input').onchange = (e) => upload(e.target.files);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('over'); }; drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove('over'); upload(e.dataTransfer.files); };

  const pins = (s.pins || []).map((p) => h('li', {}, h('span', {}, p.platform === 'youtube' ? '▶' : '📸'), h('div', {}, h('b', {}, p.handle.replace(/^https?:\/\/(www\.)?/, '')), h('small', { class: /⚠/.test(p.status || '') ? 'warnc' : 'muted' }, p.status || 'check pending')),
    h('em', {}, p.auth === 'authorized' ? 'authorized' : 'reference'), btn('✕', () => act('unpin', { platform: p.platform, handle: p.handle }, 'Unpin ho gaya'), 'ghost sm')));

  const ready = state.sources.filter((x) => x.rights && (x.object_path || x.platform === 'instagram')), ref = state.sources.length - ready.length;
  const jobs = [...state.jobs].filter((j) => !['published'].includes(j.status)).sort((a, b) => a.publish_at.localeCompare(b.publish_at));
  const days = {}; jobs.forEach((j) => (days[dayOf(j.publish_at)] ||= []).push(j));
  const today = dayOf(new Date().toISOString());
  const cal = Object.entries(days).slice(0, 40).map(([d, list]) => h('div', { class: 'day' }, h('div', { class: 'dhead' }, h('b', {}, new Date(d + 'T00:00').toLocaleDateString('en-IN', { weekday: 'short', day: '2-digit', month: 'short' })), btn('▶ Is din ke sab banao', () => runDay(d), 'primary sm')),
    list.map((j) => h('div', { class: 'job' }, h('time', {}, fmt(j.publish_at).split(', ').pop()), h('span', { class: 'jt' }, j.title || srcOf(j.source_id).title || 'Video #' + j.id), pill(j.status),
      btn('Scenes →', () => { pick = j.id; go(2); }, 'ghost sm')))));
  return [
    card('🔗 1. Source add karo', h('div', { class: 'row' }, input, add), h('label', { class: 'check' }, own, ' Ye media mera hai ya owner ki permission hai (authorized)'), hint, drop, bar),
    card('📌 Pinned channels / pages', pins.length ? h('ul', { class: 'pins' }, pins) : h('p', { class: 'muted' }, 'Abhi koi pin nahi. Upar channel ya page ka link daalo.'),
      h('div', { class: 'row' }, btn('↻ Sab abhi check karo', () => act('pins_check', {}, 'Pins check ho gaye')), h('small', { class: 'muted' }, `${ready.length} video ready (authorized) · ${ref} sirf reference`))),
    card('📅 Content Calendar', h('div', { class: 'row' }, h('small', { class: 'muted' }, `Roz ${s.daily} video · ${(s.times || []).join(', ')} · max 300 line mein`),
      btn('📅 Calendar banao / update karo', () => act('calendar', { start: today }), 'primary')),
      cal.length ? h('div', { class: 'cal' }, cal) : h('p', { class: 'muted' }, 'Calendar khaali hai. Authorized media add karke "Calendar banao" dabao.')),
  ];
}

// ------------------------------------------------------------------ step 2: scenes + AI director (3D preview)
function planOf(j) { return (j?.history || []).find((x) => x && x.plan3d)?.plan3d || null; }
function stepScenes() {
  const jobs = [...state.jobs].sort((a, b) => b.publish_at.localeCompare(a.publish_at));
  if (!pick && jobs.length) pick = (jobs.find((j) => planOf(j)) || jobs[0]).id;
  const j = jobs.find((x) => x.id === pick); const p = planOf(j);
  const sel = h('select', { onchange: (e) => { pick = Number(e.target.value); render(); } }, jobs.map((x) => h('option', { value: x.id, selected: x.id === pick }, `#${x.id} · ${fmt(x.publish_at)} · ${(x.title || srcOf(x.source_id).title || '').slice(0, 40)}`)));
  const src = '/studio3d/index.html?live' + (p ? '&plan=' + encodeURIComponent('data:application/json,' + JSON.stringify(p)) : '');
  const shots = p ? h('table', { class: 'shots' }, h('tr', {}, h('th', {}, 'Time'), h('th', {}, '3D scene'), h('th', {}, 'Label')), p.shots.map((s) => h('tr', {}, h('td', {}, `${s.t0.toFixed(1)}–${s.t1.toFixed(1)}s`), h('td', {}, s.view), h('td', {}, s.label || '—'))))
    : h('p', { class: 'muted' }, j ? 'Is video ka scene plan render ke time AI Director banayega. Abhi demo preview dikh raha hai.' : 'Abhi koi video nahi. Step 1 mein source add karo.');
  const regen = j && btn('↻ Dobara banao', async () => { if (!confirm('Is video ko naye scenes ke saath dobara banayein?')) return; return act('regenerate', { id: j.id }); });
  const now = j && btn('⚡ Abhi render karo', () => runDay(dayOf(j.publish_at)), 'primary');
  return [h('div', { class: 'split' },
    h('div', { class: 'phone' }, h('iframe', { src, title: '3D preview', loading: 'lazy' })),
    h('div', {}, card('🎬 Video chuno', sel, j ? h('div', { class: 'meta' }, pill(j.status), h('b', {}, j.title || 'Title render ke baad aayega'), j.error ? h('small', { class: 'warnc' }, j.error) : null) : null),
      card('🤖 AI Director plan', p?.hook ? h('p', { class: 'hook' }, '🪝 ' + p.hook) : null, shots, h('small', { class: 'muted' }, (j?.history || []).find((x) => x.renderer) ? `Renderer: ${(j.history.find((x) => x.renderer)).renderer.toUpperCase()}` : '3D: body · chest · heart · blood flow · orbit (aur scenes jud rahe hain)')),
      j ? card('🎞️ Render', h('div', { class: 'row' }, now, regen), h('small', { class: 'muted' }, 'Rendering cloud mein hoti hai (GitHub Actions, free). Phone band kar sakte ho.')) : null))];
}

// ------------------------------------------------------------------ one-click day render (Osho-style: click once, everything runs)
async function runDay(day) {
  if (!state.settings.enabled) { if (!confirm('Autopilot paused hai. Chalu karke is din ke sab videos banayein?')) return; await api('settings', { settings: { enabled: true } }); }
  const r = await act('run_day', { day }); go(3); return r;
}
const STAGES = ['calendar', 'audio', 'director', 'render', 'canva', 'youtube_processing', 'done'];
const STAGE_TXT = { calendar: 'Line mein', audio: 'Audio nikal raha hai', director: 'AI Director scenes chun raha hai', render: '3D animation render', canva: 'Canva branding', youtube_processing: 'YouTube par upload', done: 'Done' };
async function download(j) { const { url } = await api('final_link', { id: j.id }); const a = h('a', { href: url, download: `unseen-sach-${j.id}.mp4` }); document.body.append(a); a.click(); a.remove(); return 'Download shuru ✓'; }

// ------------------------------------------------------------------ step 3: render (live progress + download)
function stepRender() {
  const today = dayOf(new Date().toISOString());
  const active = [...state.jobs].filter((j) => ['queued', 'running', 'retry', 'review', 'processing', 'held', 'failed'].includes(j.status)).sort((a, b) => a.publish_at.localeCompare(b.publish_at)).slice(0, 30);
  const rows = active.map((j) => { const i = Math.max(0, STAGES.indexOf(j.stage)); const done = ['review', 'processing', 'scheduled', 'published'].includes(j.status);
    return h('div', { class: 'res' }, h('span', { class: 'num' }, j.id), h('div', { class: 'grow' }, h('b', {}, j.title || srcOf(j.source_id).title || 'Video #' + j.id),
      h('small', { class: 'muted' }, fmt(j.publish_at) + ' · ' + (done ? 'Ban gaya ✓' : STAGE_TXT[j.stage] || j.stage)), h('div', { class: 'bar' }, h('i', { style: `width:${done ? 100 : Math.round(i / (STAGES.length - 1) * 100)}%` })), j.error ? h('small', { class: 'warnc' }, j.error) : null),
      pill(j.status), done ? btn('⬇ Download', () => download(j), 'ghost sm') : null, j.youtube_id ? h('a', { href: 'https://youtu.be/' + j.youtube_id, target: '_blank', rel: 'noopener', class: 'btnlink' }, '▶ YouTube') : null); });
  return [card('🎞️ Render', h('div', { class: 'row' }, btn('▶ Aaj ke sab videos banao', () => runDay(today), 'primary'), h('small', { class: 'muted' }, state.instant ? 'Click karte hi cloud render shuru: phone band kar sakte ho.' : 'Cloud render agle hourly run mein shuru hoga (instant start ke liye GitHub token chahiye).')),
      rows.length ? h('div', { class: 'board' }, rows) : h('p', { class: 'muted' }, 'Kuch render nahi ho raha. Step 1 mein calendar banao.'))];
}

// ------------------------------------------------------------------ step 4: canva
function stepCanva() {
  const s = state.settings, c = state.connections.canva;
  const i = h('input', { type: 'checkbox', checked: !!s.canva, disabled: !c });
  i.onchange = async () => { try { note(await act('settings', { settings: { canva: i.checked } }, 'Canva branding ' + (i.checked ? 'ON' : 'OFF'))); } catch (e) { i.checked = !i.checked; note(e.message, true); } };
  return [card('🎨 Canva branding', h('p', { class: 'muted' }, 'Render ke baad video apne aap tumhare Canva template mein jaata hai (logo, intro, outro), wahan se export hokar YouTube par upload hota hai. Canva fail ho to direct render wala video use hota hai, kuch nahi rukta.'),
    h('div', { class: 'row' }, c ? h('span', { class: 'st ok' }, '✓ Canva connected') : state.canva_ready ? btn('Canva connect karo', async () => { location.href = (await api('connect', { provider: 'canva' })).url; }, 'primary') : h('span', { class: 'st warn' }, 'Canva app keys set nahi hain'),
      h('label', { class: 'check' }, i, ' Har video Canva se branding ke baad upload karo')),
    state.canva_ready ? null : h('small', { class: 'warnc' }, 'Canva Developer portal par Connect API app banake uski Client ID/Secret aur Template ID cloud settings mein daalni hongi (ek baar). Canva ki API har plan par available nahi hoti.'))];
}

// ------------------------------------------------------------------ step 5: publish (autopilot + approvals)
function stepPublish() {
  const s = state.settings;
  const tog = (label, k) => { const i = h('input', { type: 'checkbox', checked: !!s[k] }); i.onchange = async () => { try { note(await act('settings', { settings: { [k]: i.checked } }, label + (i.checked ? ' ON' : ' OFF'))); } catch (e) { i.checked = !i.checked; note(e.message, true); } }; return h('label', { class: 'check' }, i, ' ' + label); };
  const yt = state.connections.youtube;
  const jobs = [...state.jobs].sort((a, b) => b.id - a.id);
  const board = jobs.map((j) => h('div', { class: 'res' }, h('span', { class: 'num' }, j.id), h('div', { class: 'grow' },
    h('b', {}, j.title || srcOf(j.source_id).title || 'Video #' + j.id), h('small', { class: 'muted' }, fmt(j.publish_at)), j.error ? h('small', { class: 'warnc' }, j.error) : null),
    pill(j.status), j.youtube_id ? h('a', { href: 'https://youtu.be/' + j.youtube_id, target: '_blank', rel: 'noopener', class: 'btnlink' }, '▶ Dekho') : null,
    j.status === 'review' ? btn('✔ Approve', () => act('approve', { id: j.id }), 'primary sm') : null));
  const devLink = btn('📱 Is device ko link karo', async () => { const url = location.origin + '/#k=' + encodeURIComponent(key); await navigator.clipboard.writeText(url).catch(() => prompt('Ye link copy karo:', url)); return 'Link copy ho gaya: phone par kholo, key nahi poochega. Ise kisi ko mat bhejna.'; }, 'ghost');
  return [
    card('🚦 Autopilot', h('div', { class: 'grid2' }, tog('Autopilot chalu (roz videos banenge)', 'enabled'), tog('Review mode: pehle private, approve ke baad public', 'review'), tog('Final video Media Tray mein rakho (download ke liye)', 'keep_generated_media'), tog('Auto calendar (pins se naye videos)', 'auto_calendar')),
      h('div', { class: 'row' }, s.enabled ? btn('⛔ EMERGENCY PAUSE', () => act('settings', { settings: { enabled: false } }, 'Sab ruk gaya. Koi upload nahi hoga.'), 'danger') : null,
        yt ? h('span', { class: 'st ok' }, '✓ YouTube: ' + (s.channel_name || 'connected')) : btn('YouTube connect karo', async () => { location.href = (await api('connect', { provider: 'youtube' })).url; }, 'primary'), devLink)),
    card('📺 YouTube videos', board.length ? h('div', { class: 'board' }, board) : h('p', { class: 'muted' }, 'Abhi koi video nahi bana.')),
  ];
}

// ------------------------------------------------------------------ media tray drawer
async function openTray() {
  const t = $('#tray'); t.hidden = !t.hidden; if (t.hidden) return;
  t.replaceChildren(h('h3', {}, '🗂️ Media Tray'), h('p', { class: 'muted' }, 'Load ho raha hai…'));
  try { const d = await api('tray'); const pct = (d.used / d.limit * 100);
    t.replaceChildren(h('div', { class: 'trayhead' }, h('h3', {}, '🗂️ Media Tray'), h('button', { class: 'ghost sm', onclick: () => (t.hidden = true) }, '✕')),
      h('div', { class: 'bar' }, h('i', { style: `width:${Math.max(1, pct)}%` })), h('small', { class: 'muted' }, `${(d.used / 1e9).toFixed(2)} GB / ${(d.limit / 1e9).toFixed(0)} GB · cloud mein, device par kuch nahi`),
      h('ul', { class: 'files' }, d.files.map((f) => { const slot = h('div'); return h('li', {}, h('span', { class: 'grow' }, f.name.replace(/^tray\/\d+-\d+-\w+-/, '')), h('small', { class: 'muted' }, (f.size / 1e6).toFixed(1) + ' MB'),
        btn('▶', async () => { const { url } = await api('tray_link', { name: f.name }); slot.replaceChildren(h(/\.mp4$/i.test(f.name) ? 'video' : 'audio', { src: url, controls: true, autoplay: true })); }, 'ghost sm'),
        btn('🗑', async () => { if (!confirm('Delete karein?')) return; await api('tray_delete', { name: f.name }); t.hidden = true; await openTray(); return 'Delete ho gaya'; }, 'ghost sm'), slot); })));
  } catch (e) { t.replaceChildren(h('p', { class: 'warnc' }, e.message)); }
}

// ------------------------------------------------------------------ shell
function go(n) { step = n; localStorage.setItem('us.step', n); render(); scrollTo(0, 0); }
function render() {
  document.querySelectorAll('#steps button').forEach((b) => b.classList.toggle('on', Number(b.dataset.step) === step));
  const s = state.settings, p = $('#pilot'); p.textContent = s.enabled ? '● Autopilot ON' : '❚❚ Paused'; p.className = 'pill ' + (s.enabled ? 'on' : 'off');
  $('#view').replaceChildren(...[stepSource, stepScenes, stepRender, stepCanva, stepPublish][step - 1](),
    h('div', { class: 'nextbar' }, step > 1 ? h('button', { class: 'ghost', onclick: () => go(step - 1) }, '← Peeche') : h('span'), step < 5 ? h('button', { class: 'primary', onclick: () => go(step + 1) }, 'Aage →') : h('span')));
}
function gate() { $('#gate').hidden = false; $('#gatekey').focus(); }
$('#gate form').onsubmit = async (e) => { e.preventDefault(); key = $('#gatekey').value.trim(); localStorage.setItem('us.key', key); try { await load(); $('#gate').hidden = true; } catch (err) { note(err.message, true); } };
document.querySelectorAll('#steps button').forEach((b) => (b.onclick = () => go(Number(b.dataset.step))));
$('#trayBtn').onclick = openTray;
$('#theme').onclick = () => localStorage.setItem('us.theme', document.documentElement.classList.toggle('light') ? 'light' : 'dark');
$('#pilot').onclick = async () => { const on = !state.settings.enabled; if (on && !confirm('Autopilot chalu karein? Review mode ON hai to videos pehle private jayenge.')) return; try { note(await act('settings', { settings: { enabled: on } }, on ? 'Autopilot ON' : 'Autopilot paused')); } catch (e) { note(e.message, true); } };
if (key) load().catch((e) => note(e.message, true)); else gate();
setInterval(() => key && !document.hidden && load().catch(() => {}), 60000);
