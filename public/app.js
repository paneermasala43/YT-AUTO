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
let lastRun = null;
async function load() {
  state = await api('state'); render();
  const run = state.jobs.find((j) => j.status === 'running');
  if (run && (!lastRun || lastRun.id !== run.id || lastRun.stage !== run.stage)) { pick = run.id; if (flowStep(run.stage)) go(flowStep(run.stage)); }
  if (!run && lastRun) { const j = state.jobs.find((x) => x.id === lastRun.id); go(5); if (j && j.youtube_id) note('✅ Video #' + j.id + ' YouTube par upload ho gaya'); else if (j && j.error) note(j.error, true); }
  lastRun = run ? { id: run.id, stage: run.stage } : null;
}
async function act(op, body, msg) { const r = await api(op, body); await load(); return msg || r.message || 'Ho gaya ✓'; }

// ------------------------------------------------------------------ helpers
const tz = () => state.settings.timezone || 'Asia/Kolkata';
const fmt = (iso) => new Intl.DateTimeFormat('en-IN', { timeZone: tz(), day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso));
const dayOf = (iso) => new Intl.DateTimeFormat('en-CA', { timeZone: tz() }).format(new Date(iso));
const STATUS = { queued: ['Line mein', 'q'], running: ['Ban raha hai…', 'run'], retry: ['Dobara try hoga', 'warn'], failed: ['Fail', 'bad'], held: ['Ruka hai', 'warn'],
  review: ['Approval chahiye', 'rev'], processing: ['✓ YouTube par upload', 'ok'], scheduled: ['✓ Uploaded · scheduled', 'live'], published: ['✓ Live on YouTube', 'live'] };
const pill = (s) => { const [t, c] = STATUS[s] || [s, 'q']; return h('span', { class: 'st ' + c }, t); };
const srcOf = (id) => state.sources.find((s) => s.id === id) || {};
const card = (title, ...kids) => h('section', { class: 'card' }, h('h3', {}, title), ...kids);
function putFile(slot, file, onp) { return new Promise((ok, bad) => { const x = new XMLHttpRequest(); x.open('POST', slot.url); x.setRequestHeader('Authorization', slot.token); x.setRequestHeader('X-Bz-File-Name', encodeURIComponent(slot.name)); x.setRequestHeader('Content-Type', 'b2/x-auto'); x.setRequestHeader('X-Bz-Content-Sha1', 'do_not_verify'); x.upload.onprogress = (e) => e.lengthComputable && onp(e.loaded / e.total); x.onload = () => (x.status === 200 ? ok() : bad(Error('Upload fail: HTTP ' + x.status))); x.onerror = () => bad(Error('Upload ruk gaya (network)')); x.send(file); }); }

// ------------------------------------------------------------------ step 1: calendar (front page) + channels + source
function linkKind(v) {
  try { const u = new URL(v.startsWith('http') ? v : 'https://' + v); const host = u.hostname.replace(/^www\.|^m\./, ''); const path = u.pathname.split('/').filter(Boolean);
    if (host === 'youtube.com' && path[0] && (path[0].startsWith('@') || path[0] === 'channel' || path[0] === 'c')) return 'youtube';
    if (host === 'youtu.be' || (host === 'youtube.com' && (path[0] === 'watch' || path[0] === 'shorts'))) return 'video';
    if (/youtube\.com|youtu\.be|instagram\.com|facebook\.com|tiktok\.com/.test(host)) return 'post';
    return 'file'; } catch { return v.startsWith('@') ? 'youtube' : 'bad'; }
}
const chans = () => state.channels || [];
const chanName = (id) => (chans().find((c) => c.id === id) || chans()[0] || {}).name || 'Channel';
const chanIdx = (id) => Math.max(0, chans().findIndex((c) => c.id === id));
function calendarCard() {
  const today = dayOf(new Date().toISOString());
  const jobs = [...state.jobs].filter((j) => dayOf(j.publish_at) >= today || ['held', 'failed', 'review'].includes(j.status)).sort((a, b) => a.publish_at.localeCompare(b.publish_at));
  const days = {}; jobs.forEach((j) => (days[dayOf(j.publish_at)] ||= []).push(j));
  const list = Object.entries(days).slice(0, 21).map(([d, js]) => h('div', { class: 'day' + (d === today ? ' today' : '') }, h('div', { class: 'dhead' }, h('b', {}, d === today ? 'Aaj · ' + new Date(d + 'T00:00').toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) : new Date(d + 'T00:00').toLocaleDateString('en-IN', { weekday: 'short', day: '2-digit', month: 'short' })), h('small', { class: 'muted' }, js.length + ' video'), js.some((j) => ['queued', 'retry'].includes(j.status)) ? btn('▶ Is din ke sab banao', () => runDay(d), 'primary sm') : null),
    js.map((j) => h('div', { class: 'job' }, h('time', {}, fmt(j.publish_at).split(', ').pop()), chans().length > 1 ? h('span', { class: 'chip c' + (chanIdx(j.target_channel) % 4) }, chanName(j.target_channel)) : null,
      h('span', { class: 'jt' }, j.title || srcOf(j.source_id).title || 'Video #' + j.id), pill(j.status), j.youtube_id ? h('a', { href: 'https://youtu.be/' + j.youtube_id, target: '_blank', rel: 'noopener', class: 'btnlink' }, '▶') : null))));
  return card('📅 Content Calendar', h('small', { class: 'muted' }, state.settings.enabled ? 'Sab automatic: har ghante cloud check karta hai, time se pehle video banta hai aur seedha YouTube par schedule ho jaata hai.' : '⏸ Autopilot paused hai: upar "Paused" dabake chalu karo.'),
    list.length ? h('div', { class: 'cal' }, list) : h('p', { class: 'muted' }, 'Calendar khaali hai. Neeche audio/video upload karo, ye apne aap calendar mein lag jayega.'));
}
function channelsCard() {
  const s = state.settings;
  const rows = chans().map((c, i) => { const sel = h('select', { onchange: async (e) => { try { note(await act('channel', { id: c.id, daily: Number(e.target.value) })); } catch (err) { note(err.message, true); } } }, [1, 2, 3, 4].map((n) => h('option', { value: n, selected: Number(c.daily || 1) === n }, n + ' video / din')));
    const on = h('input', { type: 'checkbox', checked: c.on !== false }); on.onchange = async () => { try { note(await act('channel', { id: c.id, on: on.checked })); } catch (e) { on.checked = !on.checked; note(e.message, true); } };
    return h('li', {}, h('span', { class: 'dot c' + (i % 4) }), h('div', {}, h('b', {}, c.name || c.id), h('small', { class: 'muted' }, c.handle ? '@' + c.handle : c.id)), sel, h('label', { class: 'check' }, on, ' On'),
      i ? btn('✕', async () => { if (!confirm(`${c.name} hatayein? Iske queued videos calendar se hat jayenge.`)) return; return act('channel', { id: c.id, remove: true }); }, 'ghost sm') : h('span', { class: 'muted sm' }, 'main')); });
  const rnd = h('input', { type: 'checkbox', checked: !!s.random_times }); rnd.onchange = async () => { try { note(await act('settings', { settings: { random_times: rnd.checked } }, rnd.checked ? 'Har din alag time ✓' : 'Fixed time')); } catch (e) { rnd.checked = !rnd.checked; note(e.message, true); } };
  const w = s.window || ['09:00', '21:30'], wa = h('input', { type: 'time', value: w[0] }), wb = h('input', { type: 'time', value: w[1] });
  const saveW = async () => { try { note(await act('settings', { settings: { window: [wa.value, wb.value] } }, 'Upload window save ✓')); } catch (e) { note(e.message, true); } }; wa.onchange = wb.onchange = saveW;
  return card('📺 YouTube Channels', chans().length && chans()[0].id ? h('ul', { class: 'pins' }, rows) : h('p', { class: 'muted' }, 'Abhi koi channel connected nahi.'),
    h('div', { class: 'row' }, btn('➕ YouTube channel jodo', async () => { location.href = (await api('connect', { provider: 'youtube' })).url; }, 'primary'), h('small', { class: 'muted' }, 'Google par jo channel chunoge wahi judega. Doosra channel: dobara dabao aur doosra chuno.')),
    h('div', { class: 'row' }, h('label', { class: 'check' }, rnd, ' Har din upload time badlo (random)'), h('span', { class: 'muted' }, 'beech mein:'), wa, h('span', { class: 'muted' }, 'se'), wb));
}
function stepSource() {
  const input = h('input', { placeholder: 'YouTube channel link ya video link (topic reference)' });
  const own = h('input', { type: 'checkbox', checked: true }); const hint = h('small', { class: 'muted' }, 'Upload karo ya link daalo: baaki sab automatic.');
  const target = h('select', {}, h('option', { value: '' }, 'Auto (sab channels mein baant do)'), chans().filter((c) => c.id).map((c) => h('option', { value: c.id }, c.name)));
  input.oninput = () => { const k = linkKind(input.value.trim()); hint.textContent = { youtube: '▶ Channel: uske saare videos ke topics calendar mein aa jayenge', video: '🎬 Video: iska topic calendar mein aa jayega', file: '⬇️ Apni audio/video file: seedha calendar mein', post: '⚠ Sirf YouTube links chalte hain', bad: 'Link sahi nahi lag raha' }[k] || ''; };
  const add = btn('➕ Add karo', async () => {
    const v = input.value.trim(); const k = linkKind(v); if (!v) throw Error('Pehle link daalo');
    if (k === 'youtube') { await api('pin', { platform: 'youtube', handle: v, auth: 'metadata' }); input.value = ''; note('Channel ke videos laa raha hoon…'); return act('pins_check', {}); }
    if (k === 'video') { input.value = ''; return act('reference', { url: v }); }
    if (k === 'file') { if (!own.checked) throw Error('Tick karo: ye media mera hai / permission hai'); const r = await act('tray_import_url', { urls: [v], rights: true }); input.value = ''; return r; }
    throw Error('Ye link support nahi hai: file upload karo');
  }, 'primary');
  const drop = h('label', { class: 'drop' }, h('b', {}, '⬆️ Audio / video yahan chhodo'), h('small', {}, 'MP3 · M4A · WAV · MP4 · max 180 MB · upload hote hi calendar mein lag jayega'), h('input', { type: 'file', multiple: true, accept: 'audio/*,video/*', hidden: true }));
  const bar = h('div', { class: 'bar' }, h('i'));
  const upload = async (files) => { if (!files.length) return; if (!own.checked) return note('Upload se pehle tick karo: ye media mera hai / permission hai', true);
    try { const { slots } = await api('tray_slots', { files: [...files].map((f) => ({ name: f.name, size: f.size })) });
      for (let i = 0; i < files.length; i++) await putFile(slots[i], files[i], (p) => (bar.firstChild.style.width = ((i + p) / files.length * 100) + '%'));
      note(await act('tray_add', { rights: true, items: slots.map((x, i) => ({ name: x.name, title: files[i].name.replace(/\.[^.]+$/, ''), channel: target.value })) })); } catch (e) { note(e.message, true); } finally { bar.firstChild.style.width = 0; } };
  drop.querySelector('input').onchange = (e) => upload(e.target.files);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('over'); }; drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove('over'); upload(e.dataTransfer.files); };
  const pins = (state.settings.pins || []).filter((p) => p.platform === 'youtube').map((p) => h('li', {}, h('span', {}, '▶'), h('div', {}, h('b', {}, p.handle.replace(/^https?:\/\/(www\.)?/, '')), h('small', { class: 'muted' }, p.status || 'check pending')),
    h('em', {}, p.auth === 'authorized' ? 'authorized' : 'reference'), btn('✕', () => act('unpin', { platform: p.platform, handle: p.handle }, 'Unpin ho gaya'), 'ghost sm')));
  return [channelsCard(),
    card('🔗 Channel / video link daalo', h('p', { class: 'muted' }, 'Link sirf topic deta hai: har video ki apni original Hindi script + AI voice + 3D animation banti hai. Kisi ka audio/video copy nahi hota.'), h('div', { class: 'row' }, input, add), h('div', { class: 'row' }, h('span', { class: 'muted' }, 'Kis channel par:'), target), h('label', { class: 'check' }, own, ' Ye media mera hai ya owner ki permission hai'), hint, drop, bar,
      pins.length ? h('ul', { class: 'pins' }, pins) : null), calendarCard()];
}

// ------------------------------------------------------------------ step 2: scenes + AI director (3D preview)
function planOf(j) { return (j?.history || []).find((x) => x && x.plan3d)?.plan3d || null; }
function stepScenes() {
  const jobs = [...state.jobs].sort((a, b) => b.publish_at.localeCompare(a.publish_at));
  if (!pick && jobs.length) pick = (jobs.find((j) => planOf(j)) || jobs[0]).id;
  const j = jobs.find((x) => x.id === pick); const p = planOf(j);
  const sel = h('select', { onchange: (e) => { pick = Number(e.target.value); render(); } }, jobs.map((x) => h('option', { value: x.id, selected: x.id === pick }, `#${x.id} · ${fmt(x.publish_at)} · ${(x.title || srcOf(x.source_id).title || '').slice(0, 40)}`)));
  const src = '/studio3d/index.html?live' + (p ? '&plan=' + encodeURIComponent('data:application/json,' + JSON.stringify(p)) : '');
  const run0 = state.jobs.find((x) => x.status === 'running'); if (run0 && !pick) pick = run0.id;
  const shots = p ? h('table', { class: 'shots' }, h('tr', {}, h('th', {}, 'Time'), h('th', {}, '3D scene'), h('th', {}, 'Label')), p.shots.map((s) => h('tr', {}, h('td', {}, `${s.t0.toFixed(1)}–${s.t1.toFixed(1)}s`), h('td', {}, s.view), h('td', {}, s.label || '—'))))
    : h('p', { class: 'muted' }, j ? 'Scene plan render ke time AI Director banayega.' : 'Abhi koi video nahi. Step 1 mein source add karo.');
  const regen = j && btn('↻ Dobara banao', async () => { if (!confirm('Is video ko naye scenes ke saath dobara banayein?')) return; return act('regenerate', { id: j.id }); });
  const now = j && btn('⚡ Abhi render karo', () => runDay(dayOf(j.publish_at)), 'primary');
  return [h('div', { class: 'split' },
    h('div', { class: 'phone' }, p ? h('iframe', { src, title: '3D preview', loading: 'lazy' }) : h('div', { class: 'ph' }, h('b', {}, '🎬'), h('p', {}, j && j.status === 'running' ? 'AI Director scenes chun raha hai… preview thodi der mein' : 'Autopilot jab is video ko banayega, uska 3D preview yahan aayega'))),
    h('div', {}, card('🎬 Video chuno', sel, j ? h('div', { class: 'meta' }, pill(j.status), h('b', {}, j.title || 'Title render ke baad aayega'), j.error ? h('small', { class: 'warnc' }, j.error) : null) : null),
      card('🤖 AI Director plan', p?.hook ? h('p', { class: 'hook' }, '🪝 ' + p.hook) : null, shots,
        p?.words?.length ? h('details', {}, h('summary', {}, '📝 Subtitles (' + p.words.length + ' words)'), h('p', { class: 'subs' }, p.words.map((w) => (Array.isArray(w) ? w[2] : w.w || w.word || w)).join(' '))) : null, h('small', { class: 'muted' }, (j?.history || []).find((x) => x.renderer) ? `Renderer: ${(j.history.find((x) => x.renderer)).renderer.toUpperCase()}` : '3D: body · chest · heart · blood flow · orbit (aur scenes jud rahe hain)')),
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
      pill(j.status), j.youtube_id ? h('a', { href: 'https://youtu.be/' + j.youtube_id, target: '_blank', rel: 'noopener', class: 'btnlink' }, '▶ YouTube') : null); });
  return [card('🎞️ Render', h('div', { class: 'row' }, btn('▶ Aaj ke sab videos banao', () => runDay(today), 'primary'), h('small', { class: 'muted' }, state.instant ? 'Click karte hi cloud render shuru: phone band kar sakte ho.' : 'Cloud render agle hourly run mein shuru hoga (instant start ke liye GitHub token chahiye).')),
      rows.length ? h('div', { class: 'board' }, rows) : h('p', { class: 'muted' }, 'Kuch render nahi ho raha. Step 1 mein calendar banao.'))];
}

// ------------------------------------------------------------------ step 4: canva (required step before YouTube)
function stepCanva() {
  const s = state.settings, c = state.connections.canva;
  const i = h('input', { type: 'checkbox', checked: !!s.canva, disabled: !c });
  i.onchange = async () => { try { note(await act('settings', { settings: { canva: i.checked } }, 'Canva step ' + (i.checked ? 'ON' : 'OFF'))); } catch (e) { i.checked = !i.checked; note(e.message, true); } };
  return [card('🎨 Canva (render ke baad, YouTube se pehle)', h('ol', { class: 'flowlist' }, h('li', {}, '3D render ready'), h('li', {}, 'Video Canva mein jaata hai (tumhara template: logo / intro / outro)'), h('li', {}, 'Canva se MP4 export'), h('li', {}, 'Wahi export seedha YouTube par publish')),
    h('div', { class: 'row' }, c ? h('span', { class: 'st ok' }, '✓ Canva connected') : state.canva_ready ? btn('Canva connect karo', async () => { location.href = (await api('connect', { provider: 'canva' })).url; }, 'primary') : h('span', { class: 'st warn' }, 'Canva app keys abhi set nahi'),
      h('label', { class: 'check' }, i, ' Har video Canva se hokar hi upload ho (zaroori)')),
    s.canva ? h('small', { class: 'muted' }, 'Canva fail ho to video upload nahi hota: dobara try hota hai (max 3).') : null)];
}

// ------------------------------------------------------------------ step 5: publish (autopilot + approvals)
function stepPublish() {
  const s = state.settings;
  const tog = (label, k) => { const i = h('input', { type: 'checkbox', checked: !!s[k] }); i.onchange = async () => { try { note(await act('settings', { settings: { [k]: i.checked } }, label + (i.checked ? ' ON' : ' OFF'))); } catch (e) { i.checked = !i.checked; note(e.message, true); } }; return h('label', { class: 'check' }, i, ' ' + label); };
  const yt = state.connections.youtube;
  const jobs = [...state.jobs].sort((a, b) => b.id - a.id);
  const made = jobs.filter((j) => j.youtube_id || j.status === 'failed' || j.status === 'held');
  const board = made.map((j, i) => { const cap = [j.title, j.description].filter(Boolean).join('\n\n');
    return h('div', { class: 'group' }, h('div', { class: 'ghead' }, h('span', { class: 'num' }, made.length - i), h('div', { class: 'grow' }, h('b', {}, j.title || srcOf(j.source_id).title || 'Video #' + j.id), h('small', { class: 'muted' }, fmt(j.publish_at) + (chans().length > 1 ? ' · ' + chanName(j.target_channel) : ''))), pill(j.status),
        j.status === 'review' ? btn('✔ Approve', () => act('approve', { id: j.id }), 'primary sm') : null),
      j.youtube_id ? h('div', { class: 'gbody' }, h('div', { class: 'short' }, h('iframe', { src: 'https://www.youtube-nocookie.com/embed/' + j.youtube_id, title: 'YouTube Short', loading: 'lazy', allowfullscreen: true })),
        h('div', { class: 'capbox' }, h('small', { class: 'muted' }, 'YouTube Shorts · caption + hashtags'), h('pre', {}, cap || '—'), h('div', { class: 'row' }, btn('📋 Copy', async () => { await navigator.clipboard.writeText(cap); return 'Caption copy ho gaya ✓'; }, 'ghost sm'), h('a', { href: 'https://studio.youtube.com/video/' + j.youtube_id + '/edit', target: '_blank', rel: 'noopener', class: 'btnlink' }, 'YouTube Studio ↗'))))
        : h('small', { class: 'warnc' }, j.error || 'Upload nahi hua')); });
  const devLink = btn('📱 Is device ko link karo', async () => { const url = location.origin + '/#k=' + encodeURIComponent(key); await navigator.clipboard.writeText(url).catch(() => prompt('Ye link copy karo:', url)); return 'Link copy ho gaya: phone par kholo, key nahi poochega. Ise kisi ko mat bhejna.'; }, 'ghost');
  return [
    card('🚦 Autopilot', h('div', { class: 'grid2' }, tog('Autopilot chalu (roz videos banenge)', 'enabled'), tog('Upload se pehle mujhse poochho (approval)', 'review'), tog('Auto calendar (naye uploads apne aap lagao)', 'auto_calendar')),
      h('div', { class: 'row' }, s.enabled ? btn('⛔ EMERGENCY PAUSE', () => act('settings', { settings: { enabled: false } }, 'Sab ruk gaya. Koi upload nahi hoga.'), 'danger') : null,
        yt ? h('span', { class: 'st ok' }, '✓ YouTube: ' + (s.channel_name || 'connected')) : btn('YouTube connect karo', async () => { location.href = (await api('connect', { provider: 'youtube' })).url; }, 'primary'), devLink)),
    card('🎬 Final videos (naya sabse upar)', board.length ? h('div', { class: 'board' }, board) : h('p', { class: 'muted' }, 'Abhi koi video nahi bana. Autopilot banate hi yahan dikhega.')),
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

// ------------------------------------------------------------------ autopilot bar (Osho-style live pipeline)
const FLOW = [['audio', 1, 'Audio'], ['director', 2, 'Scenes + AI'], ['render', 3, '3D Render'], ['canva', 4, 'Canva'], ['upload', 5, 'YouTube']];
const flowStep = (stage) => ({ audio: 1, director: 2, render: 3, canva: 4, upload: 5, youtube_processing: 5, approval: 5, done: 5 }[stage] || 0);
function apbar() {
  const s = state.settings, bar = $('#apbar'); const run = state.jobs.find((j) => j.status === 'running');
  const next = [...state.jobs].filter((j) => ['queued', 'retry'].includes(j.status)).sort((a, b) => a.publish_at.localeCompare(b.publish_at))[0];
  const cur = run ? flowStep(run.stage) : 0;
  document.querySelectorAll('#steps button').forEach((b) => b.classList.toggle('live', Number(b.dataset.step) === cur));
  bar.className = run ? 'on' : '';
  bar.replaceChildren(h('div', { class: 'apin' }, h('b', {}, run ? '🤖 Autopilot · Video #' + run.id : s.enabled ? '🤖 Autopilot ON' : '⏸ Autopilot paused'),
    run ? h('div', { class: 'flow' }, FLOW.map(([k, n, label]) => h('span', { class: n < cur ? 'done' : n === cur ? 'now' : '', onclick: () => go(n) }, (n < cur ? '✓ ' : n === cur ? '● ' : '') + label)))
      : h('small', { class: 'muted' }, next ? `Agla video: ${fmt(next.publish_at)}${chans().length > 1 ? ' · ' + chanName(next.target_channel) : ''} · time se ~2 ghante pehle apne aap banna shuru hoga` : 'Calendar khaali: Step 1 mein audio upload karo'),
    run ? h('small', { class: 'muted' }, (run.title || srcOf(run.source_id).title || '') + ' · phone band kar sakte ho, sab cloud mein chal raha hai') : null));
}

// ------------------------------------------------------------------ shell
function go(n) { step = n; localStorage.setItem('us.step', n); render(); scrollTo(0, 0); }
function render() {
  document.querySelectorAll('#steps button').forEach((b) => b.classList.toggle('on', Number(b.dataset.step) === step));
  apbar(); const s = state.settings, p = $('#pilot'); p.textContent = s.enabled ? '● Autopilot ON' : '❚❚ Paused'; p.className = 'pill ' + (s.enabled ? 'on' : 'off');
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

setInterval(() => { if (!key || document.hidden || !state) return; const run = state.jobs.some((j) => j.status === 'running'); if (run || Date.now() % 60000 < 15000) load().catch(() => {}); }, 15000);
