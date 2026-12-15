'use strict';
// 風と潮（wx.js）
// 1) 風の予報を地図に流れる線（Windy のような表示）と矢印で出す。Open-Meteo（気象庁MSM/GSM、CC BY 4.0）を
//    八重山を覆う格子で3日分取り、端末に残す（圏外でも最後に取った予報を見られる）。
// 2) 潮位: 気象庁の推算潮位（石垣、毎時）を年ごとに取って端末に残し、時刻で補間する。
// 3) 航跡: Wi-Fi のとき、その日の10分ごとの位置に、その時刻・その座標の潮位と風（予報モデル。10日以内は
//    アメダスの観測も）を付け、Google ドライブ yaeyama_tracks に CSV と GPX を自動で送る（Android アプリ）。
// app.js / extras.js のグローバル（META, view, g2s, s2g, ll2g, g2ll, dpr, VW, VH, kv, trk, loadTrack, cleanTrack,
// dayKey, hm, pad2, esc, toast, depthAt, NATIVE, here）を使う。

const WX = {on: false, fc: null, fcNow: null, mode: 'now', ctx: null, hour: 0, tide: {}, busy: false}; // fc = the field on show: fcNow (forecast) or a past one (mode 'then')
const OM_ATTR = '風の予報: Open-Meteo（気象庁MSM/GSM, CC BY 4.0）／潮位: 気象庁 推算潮位（石垣）／観測: 気象庁アメダス';
const DIRS16 = ['北', '北北東', '北東', '東北東', '東', '東南東', '南東', '南南東', '南', '南南西', '南西', '西南西', '西', '西北西', '北西', '北北西'];
const dirName = deg => DIRS16[Math.round(((deg % 360) + 360) % 360 / 22.5) % 16];
const jstDay = t => { const d = new Date(t + 9 * 3600e3); return d.toISOString().slice(0, 10); };
const isWifi = () => { const c = navigator.connection; return navigator.onLine && (!c || !c.type || c.type === 'wifi' || c.type === 'ethernet'); };
const onCell = () => { const c = navigator.connection; return !!(c && c.type === 'cellular'); };

// ---------- 潮位（気象庁 推算潮位 石垣 IS、毎時 cm、潮位表基準面から） ----------
function tideParse(txt) {
  const days = {};
  for (const ln of txt.split('\n')) {
    if (ln.length < 80) continue;
    const h = []; for (let i = 0; i < 24; i++) h.push(+ln.slice(i * 3, i * 3 + 3));
    const y = 2000 + +ln.slice(72, 74), m = +ln.slice(74, 76), d = +ln.slice(76, 78);
    const ext = (o) => { const out = []; for (let k = 0; k < 4; k++) { const s = ln.slice(o + k * 7, o + k * 7 + 7); if (s.startsWith('9999')) continue; out.push([+s.slice(0, 2), +s.slice(2, 4), +s.slice(4, 7)]); } return out; };
    days[`${y}-${pad2(m)}-${pad2(d)}`] = {h, hi: ext(80), lo: ext(108)};
  }
  return days;
}
async function tideYear(y) {
  if (WX.tide[y]) return WX.tide[y];
  let txt = localStorage.getItem('tide:IS:' + y);
  if (!txt && navigator.onLine) {
    try { const r = await fetch(`https://www.data.jma.go.jp/kaiyou/data/db/tide/suisan/txt/${y}/IS.txt`); if (r.ok) { txt = await r.text(); if (txt.length > 40000) localStorage.setItem('tide:IS:' + y, txt); } } catch (e) {}
  }
  if (!txt) return null;
  return (WX.tide[y] = tideParse(txt));
}
function tideAtSync(t) { // cm, Catmull-Rom between the hourly values (JST)
  const j = new Date(t + 9 * 3600e3), y = j.getUTCFullYear(), T = WX.tide[y]; if (!T) return null;
  const day = j.toISOString().slice(0, 10), D = T[day]; if (!D) return null;
  const hf = j.getUTCHours() + j.getUTCMinutes() / 60 + j.getUTCSeconds() / 3600, h = Math.floor(hf), f = hf - h;
  const nb = (k) => { if (k >= 0 && k < 24) return D.h[k]; const o = new Date(Date.UTC(y, j.getUTCMonth(), j.getUTCDate() + (k < 0 ? -1 : 1))), od = WX.tide[o.getUTCFullYear()]?.[o.toISOString().slice(0, 10)]; return od ? od.h[(k + 24) % 24] : D.h[Math.max(0, Math.min(23, k))]; };
  const p0 = nb(h - 1), p1 = nb(h), p2 = nb(h + 1), p3 = nb(h + 2);
  return 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f + (-p0 + 3 * p1 - 3 * p2 + p3) * f * f * f);
}
function tideInfo(t) { // {cm, trend, next: [kind, time, cm]}
  const cm = tideAtSync(t); if (cm == null) return null;
  const trend = tideAtSync(t + 600e3) - cm;
  let next = null;
  for (let k = 0; k < 2 && !next; k++) {
    const day = jstDay(t + k * 86400e3), y = +day.slice(0, 4), D = WX.tide[y]?.[day]; if (!D) continue;
    const ev = [...D.hi.map(e => ['満潮', ...e]), ...D.lo.map(e => ['干潮', ...e])].map(([n, hh, mm, c]) => [n, Date.parse(day + 'T' + pad2(hh) + ':' + pad2(mm) + ':00+09:00'), c]).filter(e => e[1] > t).sort((a, b) => a[1] - b[1]);
    next = ev[0] || null;
  }
  return {cm: Math.round(cm), trend: trend > 0.3 ? '上げ' : trend < -0.3 ? '下げ' : '止まり', next};
}
const tideText = ti => ti ? `潮位 <b>${ti.cm}cm</b>（${ti.trend}${ti.next ? `、次の${ti.next[0]} ${hm(ti.next[1])} ${ti.next[2]}cm` : ''}）` : '';

// ---------- 風の予報（格子） ----------
function wxBounds() { // lat/lon box of the app grid
  const c = [[0, 0], [META.nx * META.st, 0], [0, META.ny * META.st], [META.nx * META.st, META.ny * META.st]].map(([x, y]) => g2ll(x, y));
  return {la0: Math.min(...c.map(p => p[0])), la1: Math.max(...c.map(p => p[0])), lo0: Math.min(...c.map(p => p[1])), lo1: Math.max(...c.map(p => p[1]))};
}
const FC_NX = 10, FC_NY = 8;
async function fcLoad(force) {
  if (!WX.fcNow) try { WX.fcNow = JSON.parse(localStorage.getItem('wxfc') || 'null'); } catch (e) {}
  if (WX.mode === 'now') WX.fc = WX.fcNow;
  const fresh = WX.fcNow && Date.now() - WX.fcNow.made < 3 * 3600e3;
  if ((fresh && !force) || !navigator.onLine) return WX.fcNow;
  const b = wxBounds(), lats = [], lons = [];
  for (let j = 0; j < FC_NY; j++) for (let i = 0; i < FC_NX; i++) { lats.push((b.la1 - (b.la1 - b.la0) * j / (FC_NY - 1)).toFixed(3)); lons.push((b.lo0 + (b.lo1 - b.lo0) * i / (FC_NX - 1)).toFixed(3)); }
  try {
    const u = `https://api.open-meteo.com/v1/forecast?latitude=${lats}&longitude=${lons}&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&models=jma_seamless&forecast_days=3&past_days=0&wind_speed_unit=ms&timezone=GMT&timeformat=unixtime`;
    const r = await fetch(u); if (!r.ok) throw new Error(r.status);
    const a = await r.json(), t0 = a[0].hourly.time[0] * 1000, n = a[0].hourly.time.length;
    const U = [], V = [], G = [];
    for (let k = 0; k < n; k++) { const u1 = [], v1 = [], g1 = []; for (const p of a) { const s = p.hourly.wind_speed_10m[k] ?? 0, d = (p.hourly.wind_direction_10m[k] ?? 0) * Math.PI / 180; u1.push(+(-s * Math.sin(d)).toFixed(2)); v1.push(+(-s * Math.cos(d)).toFixed(2)); g1.push(p.hourly.wind_gusts_10m[k] ?? null); } U.push(u1); V.push(v1); G.push(g1); }
    WX.fcNow = {made: Date.now(), t0, n, b, U, V, G};
    if (WX.mode === 'now') WX.fc = WX.fcNow;
    localStorage.setItem('wxfc', JSON.stringify(WX.fcNow));
  } catch (e) { if (!WX.fcNow) throw e; }
  return WX.fcNow;
}
// the wind of a past day over the same grid (for the day of a track: "当時の風"). Past values do not change, so kept for good.
async function fcLoadPast(t0, t1) {
  const d0 = new Date(t0).toISOString().slice(0, 10), d1 = new Date(t1).toISOString().slice(0, 10), key = 'wxpast:' + d0 + '~' + d1;
  const c = await kv.get(key).catch(() => null); if (c) return c;
  if (!navigator.onLine) return null;
  const b = wxBounds(), lats = [], lons = [];
  for (let j = 0; j < FC_NY; j++) for (let i = 0; i < FC_NX; i++) { lats.push((b.la1 - (b.la1 - b.la0) * j / (FC_NY - 1)).toFixed(3)); lons.push((b.lo0 + (b.lo1 - b.lo0) * i / (FC_NX - 1)).toFixed(3)); }
  const base = Date.now() - t0 > 80 * 86400e3 ? 'https://historical-forecast-api.open-meteo.com/v1/forecast' : 'https://api.open-meteo.com/v1/forecast';
  const r = await fetch(`${base}?latitude=${lats}&longitude=${lons}&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&models=jma_seamless&start_date=${d0}&end_date=${d1}&wind_speed_unit=ms&timezone=GMT&timeformat=unixtime`);
  if (!r.ok) throw new Error(r.status);
  const a = await r.json(), tt = a[0].hourly.time, n = tt.length, U = [], V = [], G = [];
  for (let k = 0; k < n; k++) { const u1 = [], v1 = [], g1 = []; for (const p of a) { const sp = p.hourly.wind_speed_10m[k] ?? 0, d = (p.hourly.wind_direction_10m[k] ?? 0) * Math.PI / 180; u1.push(+(-sp * Math.sin(d)).toFixed(2)); v1.push(+(-sp * Math.cos(d)).toFixed(2)); g1.push(p.hourly.wind_gusts_10m[k] ?? null); } U.push(u1); V.push(v1); G.push(g1); }
  const F = {made: Date.now(), t0: tt[0] * 1000, n, b, U, V, G, past: true};
  if (Date.now() - t1 > 86400e3) kv.set(key, F).catch(() => {});
  return F;
}
// which day "当時" means: the shared track that was opened, or your own past track on show
function wxSetCtx(kind, label, pts) { if (pts && pts.length > 1) { WX.ctx = {kind, label, pts, t0: pts[0][0], t1: pts[pts.length - 1][0]}; wxModeUI(); } }
function wxModeUI() {
  const m = $('wxmode'); if (!m) return;
  const o = m.querySelector('option[value=then]'); o.disabled = !WX.ctx; o.textContent = WX.ctx ? `当時（${WX.ctx.label}）` : '当時（航跡を開くと選べます）';
  m.value = WX.mode;
}
async function wxApplyMode(atTime) {
  if (WX.mode === 'then' && WX.ctx) {
    try { WX.fc = await fcLoadPast(WX.ctx.t0, WX.ctx.t1); } catch (e) { WX.fc = null; }
    if (!WX.fc) { toast('当時の風を取れませんでした（電波のある所で開いてください）'); WX.mode = 'now'; wxModeUI(); return wxApplyMode(); }
    const t = atTime || WX.ctx.t0; WX.hour = Math.max(0, Math.min(WX.fc.n - 1, Math.round((t - WX.fc.t0) / 3600e3)));
    for (const y of new Set([new Date(WX.ctx.t0).getFullYear(), new Date(WX.ctx.t1).getFullYear()])) await tideYear(y);
  } else {
    WX.mode = 'now';
    try { await fcLoad(); } catch (e) { toast('風の予報を取れませんでした（電波のある所で開いてください）'); }
    WX.fc = WX.fcNow;
    if (WX.fc) WX.hour = Math.max(0, Math.min(WX.fc.n - 1, Math.round(((atTime || Date.now()) - WX.fc.t0) / 3600e3)));
  }
  if (WX.fc) { $('wxslider').max = WX.fc.n - 1; $('wxslider').value = WX.hour; }
  wPanel(); lastView = '';
}
function fcAt(lat, lon, t) { // {u, v, s, deg, g} bilinear in space, linear in time
  const F = WX.fc; if (!F) return null;
  const x = (lon - F.b.lo0) / (F.b.lo1 - F.b.lo0) * (FC_NX - 1), y = (F.b.la1 - lat) / (F.b.la1 - F.b.la0) * (FC_NY - 1);
  if (x < -0.5 || y < -0.5 || x > FC_NX - 0.5 || y > FC_NY - 0.5) return null;
  const kt = (t - F.t0) / 3600e3; if (kt < 0 || kt > F.n - 1) return null;
  const k0 = Math.floor(kt), k1 = Math.min(F.n - 1, k0 + 1), ft = kt - k0;
  const xi = Math.max(0, Math.min(FC_NX - 2, Math.floor(x))), yi = Math.max(0, Math.min(FC_NY - 2, Math.floor(y))), fx = Math.max(0, Math.min(1, x - xi)), fy = Math.max(0, Math.min(1, y - yi));
  const bil = (A, k) => { const i = yi * FC_NX + xi; return (A[k][i] * (1 - fx) + A[k][i + 1] * fx) * (1 - fy) + (A[k][i + FC_NX] * (1 - fx) + A[k][i + FC_NX + 1] * fx) * fy; };
  const u = bil(F.U, k0) * (1 - ft) + bil(F.U, k1) * ft, v = bil(F.V, k0) * (1 - ft) + bil(F.V, k1) * ft;
  const g = F.G[k0] && F.G[k0][yi * FC_NX + xi];
  const s = Math.hypot(u, v), deg = (Math.atan2(-u, -v) * 180 / Math.PI + 360) % 360;
  return {u, v, s, deg, g};
}
const windText = w => w ? `風 <b>${dirName(w.deg)} ${w.s.toFixed(1)}m/s</b>${w.g ? `（突風${Math.round(w.g)}）` : ''}` : '';

// ---------- 風の表示（流れる線＋矢印、別のキャンバスで重ねる） ----------
const WCOL = [[0, [98, 113, 183]], [3, [57, 160, 200]], [6, [76, 190, 120]], [9, [210, 210, 80]], [12, [235, 150, 50]], [15, [220, 70, 60]], [20, [180, 60, 160]], [30, [110, 30, 110]]];
function wcol(s, a) { let i = 1; while (i < WCOL.length - 1 && s > WCOL[i][0]) i++; const [s0, c0] = WCOL[i - 1], [s1, c1] = WCOL[i], f = Math.max(0, Math.min(1, (s - s0) / (s1 - s0))); return `rgba(${c0.map((c, k) => Math.round(c + (c1[k] - c) * f)).join(',')},${a})`; }
let wcv = null, wg = null, parts = [], lastView = '', wRaf = 0, bgCv = null;
function wCanvas() {
  if (!wcv) { wcv = document.createElement('canvas'); wcv.id = 'windcv'; wcv.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;pointer-events:none'; $('map').after(wcv); }
  if (wcv.width !== VW || wcv.height !== VH) { wcv.width = VW; wcv.height = VH; lastView = ''; }
  return wg = wcv.getContext('2d');
}
function wTime() { return WX.fc ? WX.fc.t0 + WX.hour * 3600e3 : Date.now(); }
function wSample(sx, sy, t) { const [gx, gy] = s2g(sx, sy), [lat, lon] = g2ll(gx, gy); return fcAt(lat, lon, t); }
function wBackground(t) { // speed colour field, coarse, drawn once per view / hour
  const n = 48, m = Math.round(n * VH / VW); if (!bgCv) bgCv = document.createElement('canvas'); bgCv.width = n; bgCv.height = m;
  const g = bgCv.getContext('2d'), im = g.createImageData(n, m);
  for (let j = 0; j < m; j++) for (let i = 0; i < n; i++) { const w = wSample((i + .5) / n * VW, (j + .5) / m * VH, t), k = (j * n + i) * 4; if (!w) continue; const c = wcol(w.s, 1).match(/\d+/g); im.data[k] = +c[0]; im.data[k + 1] = +c[1]; im.data[k + 2] = +c[2]; im.data[k + 3] = 80; }
  g.putImageData(im, 0, 0);
}
function wArrows(t) {
  const step = 110 * dpr; wg.save(); wg.lineWidth = 1.6 * dpr; wg.font = `600 ${11 * dpr}px sans-serif`; wg.textAlign = 'center'; wg.textBaseline = 'top';
  for (let y = step / 2; y < VH; y += step) for (let x = step / 2; x < VW; x += step) {
    const w = wSample(x, y, t); if (!w) continue;
    const L = 16 * dpr, a = Math.atan2(w.v, w.u), dx = Math.cos(a) * L, dy = -Math.sin(a) * L; // u east, v north; screen y down
    wg.strokeStyle = 'rgba(255,255,255,.9)'; wg.beginPath(); wg.moveTo(x - dx, y - dy); wg.lineTo(x + dx, y + dy);
    const h = 6 * dpr, b = Math.atan2(dy, dx); wg.lineTo(x + dx - h * Math.cos(b - .5), y + dy - h * Math.sin(b - .5)); wg.moveTo(x + dx, y + dy); wg.lineTo(x + dx - h * Math.cos(b + .5), y + dy - h * Math.sin(b + .5)); wg.stroke();
    wg.fillStyle = 'rgba(0,0,0,.55)'; wg.fillText(w.s.toFixed(0), x + 1, y + 13 * dpr + 1); wg.fillStyle = '#fff'; wg.fillText(w.s.toFixed(0), x, y + 13 * dpr);
  }
  wg.restore();
}
function wFrame() {
  wRaf = 0; if (!WX.on || !WX.fc || paused2d) { if (wg) wg.clearRect(0, 0, VW, VH); return; }
  wCanvas();
  const t = wTime(), key = [view.cx, view.cy, view.s, VW, VH, WX.hour].map(v => Math.round(v * 1000)).join(',');
  if (key !== lastView) { lastView = key; parts = []; wBackground(t); }
  const N = Math.round(VW * VH / (2600 * dpr * dpr));
  while (parts.length < N) parts.push({x: Math.random() * VW, y: Math.random() * VH, age: Math.floor(Math.random() * 80)});
  wg.globalCompositeOperation = 'copy'; wg.imageSmoothingEnabled = true; wg.globalAlpha = 1; wg.drawImage(bgCv, 0, 0, VW, VH);
  wg.globalCompositeOperation = 'source-over';
  if (!wFrame.trail || wFrame.trail.width !== VW || wFrame.trail.height !== VH) { wFrame.trail = document.createElement('canvas'); wFrame.trail.width = VW; wFrame.trail.height = VH; }
  const tg = wFrame.trail.getContext('2d');
  tg.globalCompositeOperation = 'destination-in'; tg.fillStyle = 'rgba(0,0,0,.9)'; tg.fillRect(0, 0, VW, VH); tg.globalCompositeOperation = 'source-over';
  tg.lineWidth = 1.5 * dpr; tg.lineCap = 'round';
  const k = 0.45 * dpr;
  for (const p of parts) {
    const w = wSample(p.x, p.y, t);
    if (!w || ++p.age > 90) { p.x = Math.random() * VW; p.y = Math.random() * VH; p.age = 0; continue; }
    const nx = p.x + w.u * k, ny = p.y - w.v * k;
    tg.strokeStyle = wcol(w.s, .95); tg.beginPath(); tg.moveTo(p.x, p.y); tg.lineTo(nx, ny); tg.stroke();
    p.x = nx; p.y = ny; if (nx < 0 || ny < 0 || nx > VW || ny > VH) { p.x = Math.random() * VW; p.y = Math.random() * VH; p.age = 0; }
  }
  wg.drawImage(wFrame.trail, 0, 0);
  wArrows(t);
  wRaf = requestAnimationFrame(wFrame);
}
function wStart() { if (!wRaf) wRaf = requestAnimationFrame(wFrame); }
function wPanel() {
  const t = wTime(), d = new Date(t), wd = '日月火水木金土'[d.getDay()];
  const ti = tideInfo(t), then = WX.mode === 'then' && WX.ctx, pp = then ? posAt(WX.ctx.pts, t) : null;
  const w = then ? fcAt(pp[1], pp[2], t) : here ? fcAt(here.lat, here.lon, t) : null;
  $('wxtime').textContent = `${d.getMonth() + 1}/${d.getDate()}(${wd}) ${pad2(d.getHours())}:00`;
  $('wxinfo').innerHTML = [w ? (then ? '航跡の場所の' : '現在地の') + windText(w) : '', tideText(ti)].filter(Boolean).join(' ・ ') || '（風を取得できていません）';
}
async function wxToggle() {
  WX.on = !WX.on; $('bWind').classList.toggle('on', WX.on); $('wxbar').hidden = !WX.on;
  localStorage.setItem('wxon', WX.on ? '1' : '0');
  if (!WX.on) { if (wg) wg.clearRect(0, 0, VW, VH); return; }
  tideYear(new Date().getFullYear()); wxModeUI();
  await wxApplyMode();
  const age = WX.mode === 'now' && WX.fc ? Math.round((Date.now() - WX.fc.made) / 3600e3) : null;
  if (age >= 3) toast(`風の予報は ${age} 時間前に取ったものです（電波のある所で更新されます）`);
  wPanel(); lastView = ''; wStart();
}
$('bWind').onclick = wxToggle;
$('wxmode').onchange = e => { WX.mode = e.target.value; wxApplyMode(); };
$('wxslider').oninput = e => { WX.hour = +e.target.value; wPanel(); lastView = ''; };
let wxPlay = 0;
$('wxplay').onclick = () => {
  if (wxPlay) { clearInterval(wxPlay); wxPlay = 0; $('wxplay').textContent = '▶'; return; }
  $('wxplay').textContent = '■';
  wxPlay = setInterval(() => { if (!WX.fc) return; WX.hour = (WX.hour + 1) % WX.fc.n; $('wxslider').value = WX.hour; wPanel(); lastView = ''; }, 700);
};
addEventListener('fix', () => { if (WX.on) wPanel(); });
// the map redraws on its own canvas; the wind layer only needs to know the view changed (checked each frame)

// ---------- 航跡をタップ（PCはマウスを当てる）と、その時刻・潮位・風 ----------
let wxRows = {day: null, rows: null};
function rowsAt(rows, t) { // values at time t, interpolated between the 10-minute rows
  if (!rows || !rows.length) return null;
  let i = rows.findIndex(r => r.t > t); if (i < 0) i = rows.length; const a = rows[Math.max(0, i - 1)], b = rows[Math.min(rows.length - 1, i)];
  const f = b.t > a.t ? Math.max(0, Math.min(1, (t - a.t) / (b.t - a.t))) : 0, near = f < .5 ? a : b, o = {obs: near.obs, wave: near.wave, wg: near.wg};
  if (a.tide != null && b.tide != null) { o.tide = Math.round(a.tide + (b.tide - a.tide) * f); o.trend = b.tide > a.tide + .3 ? '上げ' : b.tide < a.tide - .3 ? '下げ' : near.trend; }
  if (a.ws != null && b.ws != null) { const uv = r => [-r.ws * Math.sin(r.wd * Math.PI / 180), -r.ws * Math.cos(r.wd * Math.PI / 180)], [u0, v0] = uv(a), [u1, v1] = uv(b), u = u0 + (u1 - u0) * f, v = v0 + (v1 - v0) * f;
    o.ws = Math.hypot(u, v); o.wd = (Math.atan2(-u, -v) * 180 / Math.PI + 360) % 360; }
  if (Math.abs(near.t - t) > 40 * 60e3) return null;
  return o;
}
function trackLines() { // the tracks on the map: [{pts, rows, kind}]
  const L = [];
  if (showTrack) { const pts = curShown(); if (pts.length > 1) L.push({pts, rows: wxRows.day === shownDays.join(',') ? wxRows.rows : null, kind: 'own', day: shownDay}); }
  if (WX.shared && WX.shared.pts.length > 1) L.push({pts: WX.shared.pts, rows: WX.shared.rows, kind: 'shared', day: WX.shared.day});
  return L;
}
function trackHitAt(sx, sy, lim) { // nearest point on a drawn track to a screen point -> {t, lat, lon, line}
  let best = null, bd = lim;
  for (const L of trackLines()) {
    const P = L.pts; let prev = g2s(...ll2g(P[0][1], P[0][2]));
    for (let i = 1; i < P.length; i++) {
      const cur = g2s(...ll2g(P[i][1], P[i][2]));
      if (!trkBreak(P[i - 1], P[i])) {
        const dx = cur[0] - prev[0], dy = cur[1] - prev[1], l2 = dx * dx + dy * dy, f = l2 ? Math.max(0, Math.min(1, ((sx - prev[0]) * dx + (sy - prev[1]) * dy) / l2)) : 0;
        const d = Math.hypot(prev[0] + dx * f - sx, prev[1] + dy * f - sy);
        if (d < bd) { bd = d; const a = P[i - 1], b = P[i]; best = {t: a[0] + (b[0] - a[0]) * f, lat: a[1] + (b[1] - a[1]) * f, lon: a[2] + (b[2] - a[2]) * f, line: L}; }
      }
      prev = cur;
    }
  }
  return best;
}
function trackInfoHTML(h, short) {
  const o = rowsAt(h.line.rows, h.t), ti = !o || o.tide == null ? tideInfo(h.t) : null, d = new Date(h.t);
  const when = `${d.getMonth() + 1}/${d.getDate()} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  const parts = [];
  if (o && o.tide != null) parts.push(`潮位 <b>${o.tide}cm</b>（${o.trend}）`); else if (ti) parts.push(`潮位 <b>${ti.cm}cm</b>（${ti.trend}）`);
  if (o && o.ws != null) parts.push(`風 <b>${dirName(o.wd)} ${o.ws.toFixed(1)}m/s</b>${o.wg ? `（突風${o.wg}）` : ''}`);
  if (o && o.obs) parts.push(`観測 ${o.obs.n} ${o.obs.calm ? '静穏' : dirName(o.obs.wd) + ' ' + o.obs.ws + 'm/s'}`);
  if (o && o.wave != null && !short) parts.push(`波 ${o.wave}m`);
  if (!o && !short) parts.push('<small>風は Wi-Fi のときに付きます</small>');
  return `<b>${h.line.kind === 'shared' ? '共有された航跡' : '航跡'} ${when}</b>${short ? '<br>' : ' ・ '}${parts.join(' ・ ')}`;
}
function wxTrackHit(sx, sy) { // called from tapHit (extras.js)
  const h = trackHitAt(sx, sy, 24 * dpr); if (!h) return false;
  WX.hit = h; tapPt = ll2g(h.lat, h.lon); requestDraw(); showTap();
  if (WX.on && WX.mode === 'then' && WX.fc && WX.ctx && h.t >= WX.ctx.t0 - 3600e3 && h.t <= WX.ctx.t1 + 3600e3) { WX.hour = Math.max(0, Math.min(WX.fc.n - 1, Math.round((h.t - WX.fc.t0) / 3600e3))); $('wxslider').value = WX.hour; wPanel(); lastView = ''; }
  return true;
}
function wxTapExtra(pt) {
  let s = '';
  const h = WX.hit; if (h) { const g = ll2g(h.lat, h.lon); if (Math.hypot(g[0] - pt[0], g[1] - pt[1]) < 0.01) s += '<br>' + trackInfoHTML(h) + (h.line.kind === 'shared' ? ' <button id="bShTrkDel" style="margin-top:6px;padding:5px 12px">共有された航跡を消す</button>' : ''); else WX.hit = null; }
  const [lat, lon] = g2ll(pt[0], pt[1]), t = WX.on ? wTime() : Date.now();
  const w = fcAt(lat, lon, t), ti = tideInfo(t);
  if (!WX.hit && (w || ti)) s += `<br><small>${WX.on ? '表示中の時刻' : '今'}: ${[windText(w), tideText(ti)].filter(Boolean).join(' ・ ')}</small>`;
  setTimeout(() => { const b = $('bShTrkDel'); if (b) b.onclick = () => { WX.shared = null; WX.hit = null; localStorage.removeItem('sharedTrk'); sharedTrackRow(); tapPt = null; $('tap').hidden = true; requestDraw(); }; }, 0);
  return s;
}
// PC: show the same thing when the mouse is over a track
let tipT = 0;
addEventListener('pointermove', e => {
  if (e.pointerType !== 'mouse' || e.buttons || e.target.id !== 'map') { const tp = $('wxtip'); if (tp) tp.hidden = true; return; }
  if (performance.now() - tipT < 60) return; tipT = performance.now();
  let tp = $('wxtip'); if (!tp) { tp = document.createElement('div'); tp.id = 'wxtip'; tp.className = 'card'; tp.style.cssText = 'position:fixed;pointer-events:none;padding:6px 9px;font-size:12px;z-index:5;max-width:260px'; document.body.appendChild(tp); }
  const h = trackHitAt(e.clientX * dpr, e.clientY * dpr, 14 * dpr);
  if (!h) { tp.hidden = true; return; }
  tp.innerHTML = trackInfoHTML(h, true); tp.hidden = false; tp.style.left = (e.clientX + 14) + 'px'; tp.style.top = (e.clientY + 14) + 'px';
});
function wxDrawOverlay() { // shared track (cyan) and the tapped point on a track
  const S = WX.shared;
  if (S && S.pts.length > 1) {
    ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.lineWidth = 3 * dpr; ctx.strokeStyle = '#3fe0ff'; ctx.globalAlpha = .9; ctx.beginPath();
    S.pts.forEach((p, i) => { const [sx, sy] = g2s(...ll2g(p[1], p[2])); !i || trkBreak(S.pts[i - 1], p) ? ctx.moveTo(sx, sy) : ctx.lineTo(sx, sy); });
    ctx.stroke(); ctx.globalAlpha = 1;
    const [ax, ay] = g2s(...ll2g(S.pts[0][1], S.pts[0][2])); ctx.fillStyle = '#3fe0ff'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2 * dpr; ctx.beginPath(); ctx.arc(ax, ay, 6 * dpr, 0, 7); ctx.fill(); ctx.stroke();
  }
  if (WX.hit && tapPt) { const [sx, sy] = g2s(...ll2g(WX.hit.lat, WX.hit.lon)); ctx.lineWidth = 3 * dpr; ctx.strokeStyle = '#fff'; ctx.fillStyle = '#1f6fd6'; ctx.beginPath(); ctx.arc(sx, sy, 7 * dpr, 0, 7); ctx.fill(); ctx.stroke(); }
}
addEventListener('trackchange', () => {
  if (showTrack) wxRowsFor(shownDays).then(() => requestDraw());
  if (!$('trk').hidden && !(shownDays.length === 1 && shownDays[0] === trk.day)) { wxSetCtx('own', daysLabel(shownDays), curShown()); if (WX.on && WX.mode === 'then') wxApplyMode(); }
});

// ---------- この日の航跡を共有（リンク・ファイル） ----------
async function packZ(obj) { const cs = new Blob([JSON.stringify(obj)]).stream().pipeThrough(new CompressionStream('deflate-raw')), u = new Uint8Array(await new Response(cs).arrayBuffer()); let b = ''; for (let i = 0; i < u.length; i++) b += String.fromCharCode(u[i]); return btoa(b).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
async function unpackZ(s) { const b = atob(s.replace(/-/g, '+').replace(/_/g, '/')), u = Uint8Array.from(b, c => c.charCodeAt(0)); return JSON.parse(await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text()); }
// LINE does not turn a very long address into a link (2026-12-15: a 5000-character link was dead), so the shared
// track is simplified (Douglas-Peucker, keeping pen lifts) until the whole link is short enough.
function simplify(pts, tol) {
  const keep = new Uint8Array(pts.length); keep[0] = keep[pts.length - 1] = 1;
  for (let i = 1; i < pts.length; i++) if (trkBreak(pts[i - 1], pts[i])) keep[i - 1] = keep[i] = 1;
  const xy = pts.map(p => [p[2] * 101000, p[1] * 111000]);
  const st = []; let a = 0; for (let i = 1; i < pts.length; i++) if (keep[i]) { st.push([a, i]); a = i; }
  while (st.length) {
    const [i0, i1] = st.pop(); if (i1 - i0 < 2) continue;
    const [x0, y0] = xy[i0], [x1, y1] = xy[i1], dx = x1 - x0, dy = y1 - y0, L = Math.hypot(dx, dy) || 1;
    let bd = -1, bi = -1;
    for (let i = i0 + 1; i < i1; i++) { const d = Math.abs((xy[i][0] - x0) * dy - (xy[i][1] - y0) * dx) / L; if (d > bd) { bd = d; bi = i; } }
    if (bd > tol) { keep[bi] = 1; st.push([i0, bi], [bi, i1]); }
  }
  return pts.filter((_, i) => keep[i]);
}
async function trackPack(days, tol = 3, rowStep = 1) {
  days = [].concat(days); const day = daysLabel(days);
  const pts = trackPack.pts && trackPack.key === day ? trackPack.pts : await ptsForDays(days); if (pts.length < 2) return null;
  if (!(trackPack.key === day && trackPack.rows !== undefined)) { trackPack.rows = await wxForDays(days); }
  trackPack.key = day; trackPack.pts = pts;
  const wr = trackPack.rows;
  const P = simplify(pts, tol), t0 = Math.round(P[0][0] / 1000), la0 = Math.round(P[0][1] * 1e5), lo0 = Math.round(P[0][2] * 1e5);
  const T = [], A = [], O = []; let pt = t0, pa = la0, po = lo0;
  for (const p of P) { const t = Math.round(p[0] / 1000), a = Math.round(p[1] * 1e5), o = Math.round(p[2] * 1e5); T.push(t - pt); A.push(a - pa); O.push(o - po); pt = t; pa = a; po = o; }
  const ST = AMEDAS.map(a => a[1]);
  const R = wr ? wr.filter((r, i) => i % rowStep === 0 || i === wr.length - 1).map(r => [Math.round((r.t / 1000 - t0) / 60), r.tide ?? null, r.ws != null ? Math.round(r.ws * 10) : null, r.wd != null ? Math.round(r.wd / 5) : null, r.wg ?? null, r.obs ? ST.indexOf(r.obs.n) : null, r.obs ? Math.round(r.obs.ws * 10) : null, r.obs ? (r.obs.calm ? -1 : Math.round(r.obs.wd / 5)) : null, r.wave != null ? Math.round(r.wave * 10) : null]) : [];
  // rows column by column, each as differences (they change slowly, so they compress to almost nothing)
  const C = R.length ? R[0].map((_, c) => { let p = 0; return R.map(r => { const v = r[c]; if (v == null) return null; const d = v - p; p = v; return d; }); }) : [];
  return {v: 3, d: day, t0, a0: la0, o0: lo0, T, A, O, C};
}
function trackUnpack(k) {
  const ST = AMEDAS.map(a => a[1]), pts = []; let t = k.t0, a = k.a0, o = k.o0;
  for (let i = 0; i < k.T.length; i++) { t += k.T[i]; a += k.A[i]; o += k.O[i]; pts.push([t * 1000, a / 1e5, o / 1e5, 10]); }
  if (k.v >= 3 && k.C && k.C.length) { // columns of differences back to rows
    const n = k.C[0].length, acc = k.C.map(() => 0); k.R = [];
    for (let i = 0; i < n; i++) k.R.push(k.C.map((col, c) => col[i] == null ? null : (acc[c] += col[i])));
  }
  const rows = (k.R || []).map((r, i, R) => ({t: (k.t0 + r[0] * 60) * 1000, tide: r[1], ws: r[2] != null ? r[2] / 10 : null, wd: r[3] != null && k.v >= 2 ? r[3] * 5 : r[3], wg: r[4], obs: r[5] != null && r[5] >= 0 ? {n: ST[r[5]], ws: r[6] / 10, wd: r[7] < 0 ? 0 : k.v >= 2 ? r[7] * 5 : r[7], calm: r[7] < 0} : null, wave: r[8] != null ? r[8] / 10 : null, lat: r.length > 9 ? (k.a0 + r[9]) / 1e5 : null, lon: r.length > 9 ? (k.o0 + r[10]) / 1e5 : null}));
  rows.forEach((r, i) => { const n = rows[i + 1] || r, p = rows[i - 1] || r; r.trend = r.tide == null ? '' : (n.tide - p.tide > .3 ? '上げ' : n.tide - p.tide < -.3 ? '下げ' : '止まり'); });
  return {day: k.d, pts, rows};
}
async function shareTrackLink(day) {
  let key = ''; try { key = localStorage.getItem('k') || ''; } catch (e) {}
  const web = location.protocol === 'https:' && !NATIVE && !/^(localhost|127\.)/.test(location.hostname);
  const base = (web ? location.origin + location.pathname : SHARE_BASE) + '#trk=', ks = key ? '&k=' + key.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '') : '';
  trackPack.key = null; let url = null;
  for (const [tol, rs] of [[3, 1], [5, 1], [5, 2], [8, 2], [8, 3], [12, 3], [15, 3], [20, 6], [30, 6], [50, 12], [100, 12], [250, 24], [600, 48]]) {
    const k = await trackPack(day, tol, rs); if (!k) { toast('この日の航跡がありません'); return; }
    url = base + await packZ(k) + ks;
    if (url.length <= 1000) break; // LINE makes a link only of a short enough address
  }
  const title = `${daysLabel([].concat(day))} の航跡`, text = `${title}（潮位・風つき）\n八重山 水深マップで見られます（ブラウザで開けます）。線をタップすると、その時刻の潮位と風が出ます。`;
  if (NATIVE && NATIVE.shareText) { try { await NATIVE.shareText(title, text, url); return; } catch (e) { if (/cancel/i.test(e.message || '')) return; } }
  else if (navigator.share) { try { await navigator.share({title, text, url}); return; } catch (e) { if (e.name === 'AbortError') return; } }
  $('shtxt').value = text + '\n' + url; $('bShLine').href = 'https://line.me/R/share?text=' + encodeURIComponent(text + '\n' + url); $('sh').hidden = false;
}
async function shareTrackFile(days) {
  days = [].concat(days); const day = daysLabel(days);
  const pts = await ptsForDays(days); if (pts.length < 2) { toast('この日の航跡がありません'); return; }
  const wr = await wxForDays(days), w = wr ? {rows: wr} : null;
  const name = `航跡_${day}.csv`, body = w ? csvOf(day, w.rows) : csvOf(day, pts.map(p => ({t: p[0], lat: p[1], lon: p[2]})));
  if (NATIVE && NATIVE.shareFile) { try { await NATIVE.shareFile(name, body); } catch (e) { if (!/cancel/i.test(e.message || '')) toast('共有できませんでした'); } return; }
  const file = new File([body], name, {type: 'text/csv'});
  try { if (navigator.canShare && navigator.canShare({files: [file]})) { await navigator.share({files: [file]}); return; } } catch (e) { if (e.name === 'AbortError') return; }
  const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = name; document.body.appendChild(a); a.click(); a.remove();
}
// a shared track that came with the link (#trk=...)
const TRK_HASH = (location.hash.match(/[#&]trk=([A-Za-z0-9_-]+)/) || [])[1] || null;
async function sharedTrackInit() {
  try {
    if (TRK_HASH) { // keep it and remember to show it: the page may reload once right away (app update), losing the address
      WX.shared = trackUnpack(await unpackZ(TRK_HASH));
      localStorage.setItem('sharedTrk', TRK_HASH); localStorage.setItem('sharedTrkGo', '1');
      history.replaceState(null, '', location.pathname + location.search);
    } else { const z = localStorage.getItem('sharedTrk'); if (z) WX.shared = trackUnpack(await unpackZ(z)); }
  } catch (e) { WX.shared = null; if (TRK_HASH) toast('共有された航跡を読み込めませんでした。リンクが途中で切れていないか確かめてください'); }
  if (WX.shared) wxSetCtx('shared', WX.shared.day, WX.shared.pts);
  if (WX.shared && localStorage.getItem('sharedTrkGo') === '1') { localStorage.removeItem('sharedTrkGo'); WX.mode = 'then'; wxModeUI(); goSharedTrack(true); if (WX.on) wxApplyMode(); }
  sharedTrackRow();
  requestDraw();
}
// start the map at the shared track (its start and the area around it), not at where the receiver is
function goSharedTrack(arrive) {
  const S = WX.shared; if (!S || !S.pts.length) return;
  setFollow(false); wxSetCtx('shared', S.day, S.pts); if (!arrive && WX.on && WX.mode === 'then') wxApplyMode();
  const p0 = S.pts[0], near = S.pts.filter(p => hav(p0, p) < 2000), g = near.map(p => ll2g(p[1], p[2])), xs = g.map(p => p[0]), ys = g.map(p => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  view.cx = (x0 + x1) / 2; view.cy = (y0 + y1) / 2; view.s = Math.max(0.03 * dpr, Math.min(VW / (x1 - x0 + 200), VH / (y1 - y0 + 300), 0.6 * dpr));
  requestDraw();
  toast(arrive ? `共有された航跡（${S.day}）を水色の線で表示しています。●が出発点です。線をタップすると潮位と風、右の風ボタンで当時の風が見られます` : `共有された航跡（${S.day}）`);
}
function sharedTrackRow() { // in the track sheet: go back to the shared track later
  let el = $('shTrkRow');
  if (!el) { const host = $('trkstat'); if (!host) return; el = document.createElement('p'); el.id = 'shTrkRow'; host.after(el); }
  if (!WX.shared) { el.hidden = true; return; }
  el.hidden = false; el.innerHTML = `<button id="bShTrkGo" style="padding:5px 12px">共有された航跡（${esc(WX.shared.day)}）を見る</button>`;
  $('bShTrkGo').onclick = () => { $('trk').hidden = true; goSharedTrack(false); };
}
async function wxRowsFor(day) { // one day, or the days of a run shown as one track
  const days = [].concat(day), key = days.join(',');
  if (wxRows.day !== key) { const R = []; let any = false; for (const d of days) { const w = await kv.get('wx:' + d).catch(() => null); if (w) { any = true; R.push(...w.rows); } } wxRows = {day: key, rows: any ? R.sort((a, b) => a.t - b.t) : null}; }
  return wxRows.rows;
}
async function wxForDays(days) { // rows for the days (filling in missing days when online)
  const R = []; let any = false;
  for (const d of days) { let w = await kv.get('wx:' + d).catch(() => null); if (!w && navigator.onLine) { toast('潮位と風を付けています…'); w = await enrichDay(d).catch(() => null); } if (w) { any = true; R.push(...w.rows); } }
  return any ? R.sort((a, b) => a.t - b.t) : null;
}
const daysLabel = days => days.length > 1 ? `${days[0]}〜${days[days.length - 1]}` : days[0];

// ---------- 航跡に潮位と風を付ける ----------
const WX_VER = 2; // 2: 10日より前の観測（気象庁の過去データ）も付ける
function posAt(pts, t) { let i = pts.findIndex(p => p[0] >= t); if (i < 0) return pts[pts.length - 1]; if (i === 0) return pts[0]; const a = pts[i - 1], b = pts[i], f = (t - a[0]) / Math.max(1, b[0] - a[0]); return [t, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]; }
// 風の観測所（気象庁アメダス）: [コード, 名前, 緯度, 経度, 過去データの種類, 番号]
const AMEDAS = [['94081', '石垣島', 24.3367, 124.1633, 's', 47918], ['94001', '伊原間', 24.5067, 124.28, 'a', 1145], ['94086', '盛山', 24.395, 124.245, 'a', 1639], ['94062', '西表島', 24.4267, 123.765, 's', 47917], ['94101', '大原', 24.265, 123.8717, 'a', 1251], ['94116', '波照間', 24.055, 123.7667, 'a', 1354], ['94017', '与那国島', 24.4667, 123.01, 's', 47912]];
// 10日より前: 気象庁「過去の気象データ検索」の10分値の表（何年前でも取れる）を読む
async function etrnDay(st, ymd) { // {'HH:MM': {ws, wd|null(静穏)}}
  const ck = `etrn:${st[0]}:${ymd}`, c = await kv.get(ck).catch(() => null); if (c) return c;
  const [y, m, d] = ymd.split('-').map(Number);
  const r = await fetch(`https://www.data.jma.go.jp/stats/etrn/view/10min_${st[4]}1.php?prec_no=91&block_no=${st[5]}&year=${y}&month=${m}&day=${d}&view=`);
  if (!r.ok) return null;
  const t = new DOMParser().parseFromString(await r.text(), 'text/html').querySelector('table#tablefix1'); if (!t) return null;
  const iw = st[4] === 's' ? 6 : 4, out = {};
  for (const tr of t.rows) {
    const c = [...tr.cells].map(x => x.textContent.trim()); if (!/^\d\d:\d\d$/.test(c[0])) continue;
    const ws = parseFloat(c[iw]), dn = (c[iw + 1] || '').replace(/[\s)\]#×]/g, ''); if (isNaN(ws)) continue;
    const k = DIRS16.indexOf(dn); out[c[0]] = {ws, wd: k >= 0 ? k * 22.5 : null};
  }
  if (!Object.keys(out).length) return null;
  if (Date.now() - Date.parse(ymd + 'T23:59:59+09:00') > 86400e3) kv.set(ck, out).catch(() => {}); // 確定した日だけ保存
  return out;
}
async function amedasFor(rows) { // nearest station's observed 10-min wind
  const recent = Date.now() - rows[0].t < 9.5 * 86400e3, blocks = new Map();
  for (const r of rows) {
    const st = AMEDAS.map(a => [Math.hypot((a[2] - r.lat) * 111, (a[3] - r.lon) * 101), a]).sort((x, y) => x[0] - y[0])[0][1];
    const tq = Math.round(r.t / 600e3) * 600e3, j = new Date(tq + 9 * 3600e3);
    r._st = st;
    if (recent) { const hh = Math.floor(j.getUTCHours() / 3) * 3; r._k = `${st[0]}/${j.toISOString().slice(0, 10).replace(/-/g, '')}_${pad2(hh)}`; r._ts = j.toISOString().slice(0, 16).replace(/[-T:]/g, '') + '00'; }
    else { const midnight = j.getUTCHours() === 0 && j.getUTCMinutes() === 0, jd = midnight ? new Date(j.getTime() - 86400e3) : j; r._k = `E${st[0]}|${jd.toISOString().slice(0, 10)}`; r._ts = midnight ? '24:00' : j.toISOString().slice(11, 16); }
    blocks.set(r._k, null);
  }
  await Promise.all([...blocks.keys()].map(async k => { try {
    if (k[0] === 'E') { const [code, ymd] = k.slice(1).split('|'); blocks.set(k, await etrnDay(AMEDAS.find(a => a[0] === code), ymd)); }
    else { const r = await fetch(`https://www.jma.go.jp/bosai/amedas/data/point/${k}.json`); if (r.ok) blocks.set(k, await r.json()); }
  } catch (e) {} }));
  for (const r of rows) {
    const b = blocks.get(r._k), o = b && b[r._ts];
    if (o && 'ws' in o) r.obs = {n: r._st[1], ws: o.ws, wd: o.wd ?? 0, calm: o.wd == null};
    else if (o && o.wind && o.windDirection && o.windDirection[0] != null) r.obs = {n: r._st[1], ws: o.wind[0], wd: (o.windDirection[0] % 16) * 22.5, calm: o.windDirection[0] === 0};
    delete r._st; delete r._k; delete r._ts;
  }
}
async function enrichDay(day) {
  const pts = day === trk.day ? trk.pts : await loadTrack(day);
  if (pts.length < 2) return null;
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0], rows = [];
  for (let t = Math.ceil(t0 / 600e3) * 600e3; t <= t1; t += 600e3) { const p = posAt(pts, t); rows.push({t, lat: +p[1].toFixed(5), lon: +p[2].toFixed(5)}); }
  if (!rows.length || rows[rows.length - 1].t !== t1) rows.push({t: t1, lat: pts[pts.length - 1][1], lon: pts[pts.length - 1][2]});
  // tide (JMA, offline once the year is saved)
  for (const y of new Set(rows.map(r => new Date(r.t + 9 * 3600e3).getUTCFullYear()))) await tideYear(y);
  for (const r of rows) { const ti = tideInfo(r.t); if (ti) { r.tide = ti.cm; r.trend = ti.trend; } }
  // wind / gust / waves from the forecast model at each hour's position (Open-Meteo, archive of past forecasts)
  const hours = new Map(); for (const r of rows) { const h = Math.floor(r.t / 3600e3); if (!hours.has(h)) { const p = posAt(pts, h * 3600e3 + 1800e3); hours.set(h, [+p[1].toFixed(3), +p[2].toFixed(3)]); } }
  const H = [...hours.entries()], dStart = new Date(H[0][0] * 3600e3).toISOString().slice(0, 10), dEnd = new Date(H[H.length - 1][0] * 3600e3 + 3600e3).toISOString().slice(0, 10);
  const old = Date.now() - t0 > 80 * 86400e3, base = old ? 'https://historical-forecast-api.open-meteo.com/v1/forecast' : 'https://api.open-meteo.com/v1/forecast';
  const q = `latitude=${H.map(h => h[1][0])}&longitude=${H.map(h => h[1][1])}&start_date=${dStart}&end_date=${dEnd}&timezone=GMT&timeformat=unixtime`;
  let ok = false;
  try {
    const r = await fetch(`${base}?${q}&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&models=jma_seamless&wind_speed_unit=ms`); if (!r.ok) throw new Error(r.status);
    let a = await r.json(); if (!Array.isArray(a)) a = [a];
    const at = (k, t) => { const s = a[k].hourly, tt = s.time.map(x => x * 1000), i = tt.findIndex(x => x > t), j = Math.max(0, i - 1), i2 = i < 0 ? j : i, f = i < 0 ? 0 : (t - tt[j]) / Math.max(1, tt[i2] - tt[j]);
      const uv = n => { const sp = s.wind_speed_10m[n] ?? 0, d = (s.wind_direction_10m[n] ?? 0) * Math.PI / 180; return [-sp * Math.sin(d), -sp * Math.cos(d)]; };
      const [u0, v0] = uv(j), [u1, v1] = uv(i2), u = u0 + (u1 - u0) * f, v = v0 + (v1 - v0) * f;
      return {ws: +Math.hypot(u, v).toFixed(1), wd: Math.round((Math.atan2(-u, -v) * 180 / Math.PI + 360) % 360), wg: s.wind_gusts_10m[j] != null ? Math.round(s.wind_gusts_10m[j]) : null}; };
    for (const row of rows) Object.assign(row, at(H.findIndex(h => h[0] === Math.floor(row.t / 3600e3)), row.t));
    ok = true;
  } catch (e) { /* offline / service down: try again next time */ }
  try {
    const r = await fetch(`https://marine-api.open-meteo.com/v1/marine?${q}&hourly=wave_height,wave_direction`); if (r.ok) {
      let a = await r.json(); if (!Array.isArray(a)) a = [a];
      for (const row of rows) { const k = H.findIndex(h => h[0] === Math.floor(row.t / 3600e3)), s = a[k].hourly, i = s.time.findIndex(x => x * 1000 > row.t) - 1, v = s.wave_height[Math.max(0, i)]; if (v != null) row.wave = +v.toFixed(1); }
    }
  } catch (e) {}
  await amedasFor(rows);
  for (const r of rows) { try { const [gx, gy] = ll2g(r.lat, r.lon), d = await depthAt(gx, gy); if (d) r.depth = d.d === -1 ? '陸' : d.d === -2 ? '構造物' : Math.round(d.d * 10) / 10; } catch (e) {} }
  if (!ok) return null;
  const rec = {ver: WX_VER, made: Date.now(), n: pts.length, last: pts[pts.length - 1][0], rows};
  await kv.set('wx:' + day, rec);
  if (wxRows.day === day) wxRows.rows = rows;
  return rec;
}

// ---------- 書き出し（CSV・GPX）とドライブへの自動送信 ----------
function csvOf(day, rows) {
  const L = ['日時,緯度,経度,推定水深(m),潮位(cm),潮の向き,風向,風速(m/s),突風(m/s),波の高さ(m),観測所,観測の風向,観測の風速(m/s)'];
  for (const r of rows) { const d = new Date(r.t); L.push([`${dayKey(r.t)} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`, r.lat, r.lon, r.depth ?? '', r.tide ?? '', r.trend ?? '', r.wd != null ? dirName(r.wd) : '', r.ws ?? '', r.wg ?? '', r.wave ?? '', r.obs ? r.obs.n : '', r.obs ? (r.obs.calm ? '静穏' : dirName(r.obs.wd)) : '', r.obs ? r.obs.ws : ''].join(',')); }
  L.push('', '"' + OM_ATTR + '。風・波は予報モデルの値で、潮位は石垣港の推算潮位（場所による差は含まない）。水深は推定値。"');
  return '﻿' + L.join('\r\n') + '\r\n';
}
function gpxOf(day, pts, rows) {
  const iso = t => new Date(t).toISOString(), rmap = new Map(rows.map(r => [r.t, r]));
  const wpt = rows.filter((r, i) => i % 3 === 0).map(r => `<wpt lat="${r.lat}" lon="${r.lon}"><time>${iso(r.t)}</time><name>${hm(r.t)}</name><desc>${esc([r.tide != null ? `潮位${r.tide}cm(${r.trend})` : '', r.ws != null ? `風 ${dirName(r.wd)} ${r.ws}m/s` : '', r.wave != null ? `波${r.wave}m` : '', r.depth != null ? `水深${r.depth}` : ''].filter(Boolean).join(' '))}</desc></wpt>`).join('\n');
  return `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="八重山 水深マップ" xmlns="http://www.topografix.com/GPX/1/1">\n${wpt}\n<trk><name>航跡_${day}</name><trkseg>\n${pts.map(p => `<trkpt lat="${p[1]}" lon="${p[2]}"><time>${iso(p[0])}</time></trkpt>`).join('\n')}\n</trkseg></trk>\n</gpx>\n`;
}
const DRV = () => window.Capacitor && window.Capacitor.isPluginAvailable && window.Capacitor.isPluginAvailable('DriveUpload') ? window.Capacitor.Plugins.DriveUpload : null;
let drvTok = null;
async function drvToken() { if (drvTok && Date.now() - drvTok.t < 45 * 60e3) return drvTok.v; const {token} = await DRV().authorize(); drvTok = {v: token, t: Date.now()}; return token; }
async function drvApi(path, opt = {}) { const tok = await drvToken(); const r = await fetch('https://www.googleapis.com' + path, {...opt, headers: {Authorization: 'Bearer ' + tok, ...(opt.headers || {})}}); if (!r.ok) throw new Error('ドライブ ' + r.status); return r.json(); }
async function drvFolder() {
  const c = localStorage.getItem('drvTrkFolder'); if (c) return c;
  const q = encodeURIComponent("name='yaeyama_tracks' and mimeType='application/vnd.google-apps.folder' and trashed=false");
  const a = await drvApi(`/drive/v3/files?q=${q}&fields=files(id)`);
  const id = a.files.length ? a.files[0].id : (await drvApi('/drive/v3/files?fields=id', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: 'yaeyama_tracks', mimeType: 'application/vnd.google-apps.folder'})})).id;
  localStorage.setItem('drvTrkFolder', id); return id;
}
async function drvPut(folder, name, mime, body) {
  const q = encodeURIComponent(`name='${name}' and '${folder}' in parents and trashed=false`);
  const a = await drvApi(`/drive/v3/files?q=${q}&fields=files(id)`);
  if (a.files.length) return drvApi(`/upload/drive/v3/files/${a.files[0].id}?uploadType=media`, {method: 'PATCH', headers: {'Content-Type': mime}, body});
  const fd = new FormData();
  fd.append('metadata', new Blob([JSON.stringify({name, parents: [folder]})], {type: 'application/json'}));
  fd.append('file', new Blob([body], {type: mime}));
  return drvApi('/upload/drive/v3/files?uploadType=multipart&fields=id', {method: 'POST', body: fd});
}
async function trackDays() { return (await kv.keys()).filter(k => /^trk:\d{4}-\d\d-\d\d$/.test(k)).map(k => k.slice(4)).sort(); }
async function wxSync(manual) {
  if (WX.busy) return; WX.busy = true;
  const msg = s => { const e = $('wxsync'); if (e) e.textContent = s; };
  try {
    if (!navigator.onLine) { if (manual) msg('電波がありません。Wi-Fi につながったときに自動で続けます。'); return; }
    if (!manual && !isWifi()) return;
    for (const y of [new Date().getFullYear(), new Date().getFullYear() + (new Date().getMonth() === 11 ? 1 : 0)]) await tideYear(y);
    const days = await trackDays(); let done = 0, sent = 0;
    for (const day of days) {
      const pts = day === trk.day ? trk.pts : await loadTrack(day); if (pts.length < 2) continue;
      let w = await kv.get('wx:' + day).catch(() => null);
      const changed = !w || w.ver !== WX_VER || w.n !== pts.length || w.last !== pts[pts.length - 1][0];
      const obsLater = w && !w.rows.some(r => r.obs) && Date.now() - w.made > 6 * 3600e3;
      if (changed || obsLater) { msg(`潮位と風を付けています… ${day}`); w = await enrichDay(day) || w; done++; }
      if (!w || !DRV()) continue;
      const up = await kv.get('up:' + day).catch(() => null);
      if (up && up.made === w.made) continue;
      if (onCell() && !manual) continue;
      msg(`ドライブに送っています… ${day}`);
      const folder = await drvFolder();
      await drvPut(folder, `航跡_${day}.csv`, 'text/csv', csvOf(day, w.rows));
      await drvPut(folder, `航跡_${day}.gpx`, 'application/gpx+xml', gpxOf(day, pts, w.rows));
      await kv.set('up:' + day, {made: w.made, at: Date.now()}); sent++;
    }
    localStorage.setItem('wxSyncAt', String(Date.now()));
    msg(`最終: ${new Date().toLocaleString('ja-JP')}（潮位・風を付けた日 ${done}、ドライブに送った日 ${sent}）` + (DRV() ? '' : '。ブラウザ版はドライブに送れないので、アプリで使ってください'));
    if (wxRows.day) { wxRows.day = null; await wxRowsFor(shownDays); }
  } catch (e) { msg('⚠ 途中で止まりました: ' + (e.message || e) + '（次に Wi-Fi につながったとき続きから）'); }
  finally { WX.busy = false; }
}
// Wi-Fi に戻った・アプリに戻った・30分ごと、に自動で回す
const autoSync = () => { if (localStorage.getItem('wxAuto') !== '0') wxSync(false); };
addEventListener('online', () => setTimeout(autoSync, 3000));
if (navigator.connection && navigator.connection.addEventListener) navigator.connection.addEventListener('change', () => setTimeout(autoSync, 3000));
document.addEventListener('visibilitychange', () => { if (!document.hidden) setTimeout(autoSync, 5000); });
setInterval(autoSync, 30 * 60e3);
async function wxInit() {
  sharedTrackInit();
  const b1 = $('bTrkShare'); if (b1) b1.onclick = () => shareTrackLink(shownDays);
  const b2 = $('bTrkCsv'); if (b2) b2.onclick = () => shareTrackFile(shownDays);
  const au = $('wxauto'); if (au) { au.checked = localStorage.getItem('wxAuto') !== '0'; au.onchange = () => { localStorage.setItem('wxAuto', au.checked ? '1' : '0'); if (au.checked) autoSync(); }; }
  const bs = $('bWxSync'); if (bs) bs.onclick = () => wxSync(true);
  if (localStorage.getItem('wxon') === '1') wxToggle();
  tideYear(new Date().getFullYear());
  if (navigator.onLine) fcLoad().catch(() => {});
  setTimeout(autoSync, 8000);
}
// 航跡シートの「潮位と風」欄
async function wxSheet(day) {
  const rows = await wxRowsFor(day), el = $('wxtbl'); if (!el) return;
  if (!rows) { el.innerHTML = '<small>まだ付いていません。Wi-Fi のときに自動で付きます（下のボタンでも）。</small>'; return; }
  const pick = rows.filter((r, i) => i % 3 === 0 || i === rows.length - 1);
  el.innerHTML = `<div style="overflow:auto;max-height:14em"><table style="font-size:12.5px;border-collapse:collapse;width:100%">` +
    `<tr style="color:var(--mute)"><td>時刻</td><td>潮位</td><td>風（予報）</td><td>観測</td><td>波</td><td>水深</td></tr>` +
    pick.map(r => `<tr style="border-top:1px solid var(--line)"><td>${hm(r.t)}</td><td>${r.tide != null ? r.tide + 'cm' + (r.trend === '上げ' ? '↑' : r.trend === '下げ' ? '↓' : '→') : ''}</td><td>${r.ws != null ? dirName(r.wd) + ' ' + r.ws : ''}</td><td>${r.obs ? (r.obs.calm ? '静穏' : dirName(r.obs.wd) + ' ' + r.obs.ws) : ''}</td><td>${r.wave ?? ''}</td><td>${r.depth ?? ''}</td></tr>`).join('') + '</table></div>';
}
