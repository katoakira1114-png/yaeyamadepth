'use strict';
// 風と潮（wx.js）
// 1) 風の予報を地図に流れる線（Windy のような表示）と矢印で出す。Open-Meteo（気象庁MSM/GSM、CC BY 4.0）を
//    八重山を覆う格子で3日分取り、端末に残す（圏外でも最後に取った予報を見られる）。
// 2) 潮位: 気象庁の推算潮位（石垣、毎時）を年ごとに取って端末に残し、時刻で補間する。
// 3) 航跡: Wi-Fi のとき、その日の10分ごとの位置に、その時刻・その座標の潮位と風（予報モデル。10日以内は
//    アメダスの観測も）を付け、Google ドライブ yaeyama_tracks に CSV と GPX を自動で送る（Android アプリ）。
// app.js / extras.js のグローバル（META, view, g2s, s2g, ll2g, g2ll, dpr, VW, VH, kv, trk, loadTrack, cleanTrack,
// dayKey, hm, pad2, esc, toast, depthAt, NATIVE, here）を使う。

const WX = {on: false, fc: null, hour: 0, tide: {}, busy: false};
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
  if (!WX.fc) try { WX.fc = JSON.parse(localStorage.getItem('wxfc') || 'null'); } catch (e) {}
  const fresh = WX.fc && Date.now() - WX.fc.made < 3 * 3600e3;
  if ((fresh && !force) || !navigator.onLine) return WX.fc;
  const b = wxBounds(), lats = [], lons = [];
  for (let j = 0; j < FC_NY; j++) for (let i = 0; i < FC_NX; i++) { lats.push((b.la1 - (b.la1 - b.la0) * j / (FC_NY - 1)).toFixed(3)); lons.push((b.lo0 + (b.lo1 - b.lo0) * i / (FC_NX - 1)).toFixed(3)); }
  try {
    const u = `https://api.open-meteo.com/v1/forecast?latitude=${lats}&longitude=${lons}&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&models=jma_seamless&forecast_days=3&past_days=0&wind_speed_unit=ms&timezone=GMT&timeformat=unixtime`;
    const r = await fetch(u); if (!r.ok) throw new Error(r.status);
    const a = await r.json(), t0 = a[0].hourly.time[0] * 1000, n = a[0].hourly.time.length;
    const U = [], V = [], G = [];
    for (let k = 0; k < n; k++) { const u1 = [], v1 = [], g1 = []; for (const p of a) { const s = p.hourly.wind_speed_10m[k] ?? 0, d = (p.hourly.wind_direction_10m[k] ?? 0) * Math.PI / 180; u1.push(+(-s * Math.sin(d)).toFixed(2)); v1.push(+(-s * Math.cos(d)).toFixed(2)); g1.push(p.hourly.wind_gusts_10m[k] ?? null); } U.push(u1); V.push(v1); G.push(g1); }
    WX.fc = {made: Date.now(), t0, n, b, U, V, G};
    localStorage.setItem('wxfc', JSON.stringify(WX.fc));
  } catch (e) { if (!WX.fc) throw e; }
  return WX.fc;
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
  const ti = tideInfo(t), w = here ? fcAt(here.lat, here.lon, t) : null;
  $('wxtime').textContent = `${d.getMonth() + 1}/${d.getDate()}(${wd}) ${pad2(d.getHours())}:00`;
  $('wxinfo').innerHTML = [w ? '現在地の' + windText(w) : '', tideText(ti)].filter(Boolean).join(' ・ ') || '（予報を取得できていません）';
}
async function wxToggle() {
  WX.on = !WX.on; $('bWind').classList.toggle('on', WX.on); $('wxbar').hidden = !WX.on;
  localStorage.setItem('wxon', WX.on ? '1' : '0');
  if (!WX.on) { if (wg) wg.clearRect(0, 0, VW, VH); return; }
  try { await fcLoad(); } catch (e) { toast('風の予報を取れませんでした（電波のある所で開いてください）'); }
  tideYear(new Date().getFullYear());
  if (WX.fc) { const h = Math.round((Date.now() - WX.fc.t0) / 3600e3); WX.hour = Math.max(0, Math.min(WX.fc.n - 1, h)); $('wxslider').max = WX.fc.n - 1; $('wxslider').value = WX.hour; }
  const age = WX.fc ? Math.round((Date.now() - WX.fc.made) / 3600e3) : null;
  if (age >= 3) toast(`風の予報は ${age} 時間前に取ったものです（電波のある所で更新されます）`);
  wPanel(); lastView = ''; wStart();
}
$('bWind').onclick = wxToggle;
$('wxslider').oninput = e => { WX.hour = +e.target.value; wPanel(); lastView = ''; };
let wxPlay = 0;
$('wxplay').onclick = () => {
  if (wxPlay) { clearInterval(wxPlay); wxPlay = 0; $('wxplay').textContent = '▶'; return; }
  $('wxplay').textContent = '■';
  wxPlay = setInterval(() => { if (!WX.fc) return; WX.hour = (WX.hour + 1) % WX.fc.n; $('wxslider').value = WX.hour; wPanel(); lastView = ''; }, 700);
};
addEventListener('fix', () => { if (WX.on) wPanel(); });
// the map redraws on its own canvas; the wind layer only needs to know the view changed (checked each frame)

// tap: wind and tide at the tapped point (and the track there, if any)
function wxTapExtra(pt) {
  const [lat, lon] = g2ll(pt[0], pt[1]), t = WX.on ? wTime() : Date.now();
  const w = fcAt(lat, lon, t), ti = tideInfo(t);
  let s = (w || ti) ? `<br><small>${WX.on ? '表示中の時刻' : '今'}: ${[windText(w), tideText(ti)].filter(Boolean).join(' ・ ')}</small>` : '';
  const r = trackRowNear(pt);
  if (r) s += `<br><small>航跡 ${hm(r.t)} の記録: ${[r.ws != null ? `風 <b>${dirName(r.wd)} ${r.ws.toFixed(1)}m/s</b>（予報モデル）` : '', r.obs ? `観測 ${r.obs.n} ${dirName(r.obs.wd)} ${r.obs.ws}m/s` : '', r.tide != null ? `潮位 <b>${r.tide}cm</b>（${r.trend}）` : '', r.wave != null ? `波 ${r.wave}m` : ''].filter(Boolean).join(' ・ ')}</small>`;
  return s;
}
let wxRows = {day: null, rows: null};
function trackRowNear(pt) {
  if (!wxRows.rows || wxRows.day !== shownDay || !showTrack) return null;
  let best = null, bd = 30 * dpr / view.s;
  for (const r of wxRows.rows) { const [gx, gy] = ll2g(r.lat, r.lon), d = Math.hypot(gx - pt[0], gy - pt[1]); if (d < bd) { bd = d; best = r; } }
  return best;
}
async function wxRowsFor(day) { if (wxRows.day !== day) { const w = await kv.get('wx:' + day).catch(() => null); wxRows = {day, rows: w ? w.rows : null}; } return wxRows.rows; }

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
  for (const r of rows) { const d = new Date(r.t); L.push([`${day} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`, r.lat, r.lon, r.depth ?? '', r.tide ?? '', r.trend ?? '', r.wd != null ? dirName(r.wd) : '', r.ws ?? '', r.wg ?? '', r.wave ?? '', r.obs ? r.obs.n : '', r.obs ? (r.obs.calm ? '静穏' : dirName(r.obs.wd)) : '', r.obs ? r.obs.ws : ''].join(',')); }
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
    if (wxRows.day) { wxRows.day = null; await wxRowsFor(shownDay); }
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
