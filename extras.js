'use strict';
// Track log, waypoints, geotagged photos and the switch to the 3D view.
// Shares app.js's top-level bindings (META, here, view, g2s, requestDraw, ...); app.js calls the hooks
// drawOverlays / onFix / tapHit / tapExtra / tapWire / extrasInit when they exist.

// ---------- small IndexedDB key-value store (survives better than localStorage, holds photo blobs) ----------
const kv = (() => {
  let dbp = null;
  const db = () => dbp || (dbp = new Promise((ok, ng) => {
    const r = indexedDB.open('yaeyama', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('kv');
    r.onsuccess = () => ok(r.result); r.onerror = () => ng(r.error);
  }));
  const tx = async (mode, f) => {
    const d = await db();
    return new Promise((ok, ng) => { const t = d.transaction('kv', mode), r = f(t.objectStore('kv')); t.oncomplete = () => ok(r && r.result); t.onerror = () => ng(t.error); });
  };
  return {get: k => tx('readonly', s => s.get(k)), set: (k, v) => tx('readwrite', s => s.put(v, k)), del: k => tx('readwrite', s => s.delete(k)), keys: () => tx('readonly', s => s.getAllKeys())};
})();

const pad2 = n => String(n).padStart(2, '0');
const dayKey = t => { const d = new Date(t); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; };
const hm = t => { const d = new Date(t); return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`; };
const fmtDist = m => m >= 1000 ? (m / 1000).toFixed(2) + ' km' : Math.round(m) + ' m';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
function toast(msg) { const t = $('toast'); t.textContent = msg; t.hidden = false; clearTimeout(toast.h); toast.h = setTimeout(() => { t.hidden = true; }, 3500); }

// ---------- track ----------
// points are [time ms, lat, lon, accuracy m]; one record per day ("trk:YYYY-MM-DD")
let trk = {day: dayKey(Date.now()), pts: []}, trkDirty = false, shownDay = dayKey(Date.now()), shownPts = null, showTrack = true;
// GPS fixes sometimes arrive late or stale (a background batch delivered after the app wakes, or an old cached fix
// repeated between fresh ones). Drawn in arrival order they make long spokes back to an old place, so a track is kept
// in time order and lone far-off points (out and straight back at an impossible speed) are dropped.
// 2026-12-15: v1 (single out-and-back spikes only) missed bursts of several stale fixes and repeats of an old cached fix,
// so v2 keeps a chain of believable points: a point is taken only if it can be reached from the last kept one at a
// plausible speed; a jump is believed only when several distinct fixes in a row agree with the new place.
const hav = (p, q) => { const R = 6371e3, r = Math.PI / 180, a = Math.sin((q[1] - p[1]) * r / 2) ** 2 + Math.cos(p[1] * r) * Math.cos(q[1] * r) * Math.sin((q[2] - p[2]) * r / 2) ** 2; return 2 * R * Math.asin(Math.min(1, Math.sqrt(a))); };
const gdist = hav;
function isSpike(a, s, b) { // s jumps away from a and comes straight back to b
  const d1 = gdist(a, s), d2 = gdist(s, b), d0 = gdist(a, b), v1 = d1 / Math.max(1, (s[0] - a[0]) / 1000), v2 = d2 / Math.max(1, (b[0] - s[0]) / 1000);
  return d1 > 80 && d2 > 80 && d0 < 0.5 * Math.min(d1, d2) && (v1 > 25 || v2 > 25);
}
let reachWalk = false; // true while cleaning a day that was on foot (walking speed is the limit)
function reachable(a, b) { // could you get from fix a to fix b? (walk, car, boat; a plane only over long gaps)
  const d = hav(a, b), dt = Math.max(1, (b[0] - a[0]) / 1000), slack = (reachWalk ? 30 : 60) + (a[3] || 20) + (b[3] || 20);
  if (d <= slack) return true;
  return (d - slack) / dt <= (reachWalk ? 3 : dt > 1800 ? 280 : 45);
}
// 2026-12-15 v5: how the day was travelled. 'walk' = on foot (over 3 m/s is impossible), 'move' = car/boat too,
// 'auto' = on foot unless the track has a real vehicle run (5+ legs in a row, each under 400 m, all over 4 m/s).
const trkMode = day => { try { return localStorage.getItem('trkmode:' + day) || 'auto'; } catch (e) { return 'auto'; } };
function hasVehicleRun(o) {
  let run = 0;
  for (let i = 1; i < o.length; i++) { const d = hav(o[i - 1], o[i]), v = d / Math.max(1, (o[i][0] - o[i - 1][0]) / 1000); run = d < 400 && v > 4 ? run + 1 : 0; if (run >= 5) return true; }
  return false;
}
function cleanTrack(pts, mode) {
  if (mode === 'walk') { reachWalk = true; try { return cleanTrack1(pts); } finally { reachWalk = false; } }
  const o = cleanTrack1(pts);
  if (mode === 'move' || hasVehicleRun(o)) return o;
  reachWalk = true; try { return cleanTrack1(pts); } finally { reachWalk = false; }
}
function cleanTrack1(pts) {
  let o = pts.filter(p => p && isFinite(p[0]) && isFinite(p[1]) && isFinite(p[2]) && Math.abs(p[1]) <= 90 && Math.abs(p[2]) <= 180).sort((a, b) => a[0] - b[0]);
  o = o.filter((p, i) => !i || p[0] !== o[i - 1][0]);
  if (o.length < 3) return o;
  // an old cached fix delivered again: exactly the same coordinates as an earlier, non-neighbouring fix far from here
  const seen = new Map(), o2 = [];
  for (const p of o) {
    const k = p[1].toFixed(6) + ',' + p[2].toFixed(6), q = seen.get(k), last = o2[o2.length - 1];
    if (q && last && q !== last && hav(last, p) > 150) continue;
    seen.set(k, p); o2.push(p);
  }
  o = o2;
  // start from a fix that the next few fixes agree with
  let s = 0;
  for (; s < Math.min(o.length - 3, 40); s++) if (reachable(o[s], o[s + 1]) && reachable(o[s + 1], o[s + 2]) && reachable(o[s], o[s + 2])) break;
  if (s >= Math.min(o.length - 3, 40)) s = 0;
  const keep = [o[s]]; let pend = [];
  const distinct = a => new Set(a.map(p => p[1].toFixed(5) + ',' + p[2].toFixed(5))).size;
  for (let i = s + 1; i < o.length; i++) {
    const p = o[i];
    if (reachable(keep[keep.length - 1], p)) { keep.push(p); pend = []; continue; }
    if (pend.length && !reachable(pend[pend.length - 1], p)) pend = [];
    pend.push(p);
    // believe the jump once 5 distinct fixes over 2 minutes or more agree with the new place
    if (pend.length >= 5 && distinct(pend) >= 4 && pend[pend.length - 1][0] - pend[0][0] >= 120e3) { keep.push(...pend); pend = []; }
  }
  // fixes before the chosen start that lead into it at a believable pace (the real start of the walk)
  for (let i = s - 1; i >= 0; i--) if (reachable(o[i], keep[0])) keep.unshift(o[i]);
  return dropExcursions(keep);
}
// 2026-12-15 v3: an excursion = one or a few fixes that leave the place you are and come back to it within 10 minutes,
// faster than you were moving around then (zig-zags between two spots, a short burst of far-off fixes).
// A real detour at your own pace (walking out to the water and back) is kept.
function dropExcursions(o) {
  for (let pass = 0; pass < 3; pass++) {
    const sp = []; for (let i = 1; i < o.length; i++) sp.push(hav(o[i - 1], o[i]) / Math.max(1, (o[i][0] - o[i - 1][0]) / 1000));
    const localV = i => { const w = sp.slice(Math.max(0, i - 15), i + 15).sort((a, b) => a - b); return w.length ? w[w.length >> 2] : 1; }; // lower quartile: robust to the jumps themselves
    const drop = new Set();
    for (let i = 0; i < o.length - 2; i++) {
      if (drop.has(i)) continue;
      const a = o[i];
      for (let j = i + 2; j < o.length && j - i <= 25 && o[j][0] - a[0] <= 10 * 60e3; j++) {
        const back = hav(a, o[j]), tol = 25 + (a[3] || 20) + (o[j][3] || 20);
        if (back > tol) continue;
        let far = 0, kf = i + 1; for (let k = i + 1; k < j; k++) { const d = hav(a, o[k]); if (d > far) { far = d; kf = k; } }
        const v = far / Math.max(1, (o[kf][0] - a[0]) / 1000), vb = hav(o[kf], o[j]) / Math.max(1, (o[j][0] - o[kf][0]) / 1000), lim = Math.max(5, 3 * localV(i));
        if (far > Math.max(120, 3 * back) + (o[kf][3] || 20) && (v > lim || vb > lim)) { for (let k = i + 1; k < j; k++) drop.add(k); i = j - 1; }
        break;
      }
      if (drop.has(i + 1)) continue;
      // a sparse trip out to a far place and straight back (a few lone fixes, no track in between): nothing shows it was real
      for (let j = i + 2; j < o.length && j - i <= 8 && o[j][0] - a[0] <= 3 * 3600e3; j++) {
        const back = hav(a, o[j]); if (back > Math.max(200, 40 + (a[3] || 20) + (o[j][3] || 20))) continue;
        let far = 0, minLeg = Infinity; for (let k = i + 1; k <= j; k++) { far = Math.max(far, hav(a, o[k])); if (k < j) minLeg = Math.min(minLeg, hav(o[k - 1], o[k])); }
        minLeg = Math.min(minLeg, hav(o[j - 1], o[j]));
        if (far > 800 && minLeg > 250) { for (let k = i + 1; k < j; k++) drop.add(k); i = j - 1; }
        break;
      }
    }
    if (!drop.size) break;
    o = o.filter((_, k) => !drop.has(k));
  }
  return o;
}
// where to lift the pen when drawing: a long silent gap with a big move (recording paused, a flight)
const trkBreak = (a, b) => (b[0] - a[0] > 10 * 60e3 && hav(a, b) > 2000) || !reachable(a, b);
async function loadTrack(day) {
  const cur = (await kv.get('trk:' + day).catch(() => null)) || [], orig = await kv.get('trkraw:' + day).catch(() => null);
  // clean from the original fixes (kept since 12/8) plus anything recorded after them
  const raw = orig && orig.length ? [...orig, ...cur.filter(p => p[0] > orig[orig.length - 1][0])] : cur;
  const pts = cleanTrack(raw, trkMode(day));
  if (pts.length !== cur.length || pts.some((p, i) => p !== cur[i] && (p[0] !== cur[i][0]))) {
    if (!orig) await kv.set('trkraw:' + day, raw).catch(() => {});
    await kv.set('trk:' + day, pts).catch(() => {});
  }
  return pts;
}
async function saveTrack() { if (!trkDirty) return; trkDirty = false; await kv.set('trk:' + trk.day, trk.pts).catch(() => { trkDirty = true; }); }
setInterval(saveTrack, 15000);
document.addEventListener('visibilitychange', () => { if (document.hidden) saveTrack(); else if (wakeOn) requestWake(); });
addEventListener('pagehide', saveTrack);
// 2026-12-15: an outing that runs past midnight is stored per day but shown as one track (shownDays).
let shownDays = [shownDay], joinPrev = null; // joinPrev: earlier days of the run when it reaches today
const trkJoin = () => { try { return localStorage.getItem('trkJoin') !== '0'; } catch (e) { return true; } };
function curShown() {
  if (!shownDays.includes(trk.day)) return shownPts || [];
  if (!joinPrev || !joinPrev.length) return trk.pts;
  if (curShown.n !== trk.pts.length || curShown.p !== joinPrev) { curShown.c = joinPrev.concat(trk.pts); curShown.n = trk.pts.length; curShown.p = joinPrev; }
  return curShown.c;
}
const nextDayKey = k => dayKey(Date.parse(k + 'T12:00:00') + 86400e3);
async function dayEnds(day) { const p = day === trk.day ? trk.pts : await loadTrack(day); return p.length ? [p[0][0], p[p.length - 1][0]] : null; }
async function joinDays(day, keys) { // neighbouring days whose records continue into each other (gap of 3 hours or less)
  const ks = [...new Set(keys)].sort(), i = ks.indexOf(day), out = [day], GAP = 3 * 3600e3;
  if (i < 0) return out;
  const linked = async (a, b) => { if (nextDayKey(a) !== b) return false; const x = await dayEnds(a), y = await dayEnds(b); return !!(x && y && y[0] - x[1] <= GAP); };
  for (let j = i; j > 0 && await linked(ks[j - 1], ks[j]); j--) out.unshift(ks[j - 1]);
  for (let j = i; j < ks.length - 1 && await linked(ks[j], ks[j + 1]); j++) out.push(ks[j + 1]);
  return out;
}
async function ptsForDays(days) { const a = []; for (const d of days) a.push(...(d === trk.day ? trk.pts : await loadTrack(d))); return a.sort((x, y) => x[0] - y[0]); }

let trkLoaded = false, trkPending = [];
function onFix(p) {
  const {latitude: lat, longitude: lon, accuracy: acc} = p.coords, t = p.timestamp || Date.now();
  if (acc > 50) return;
  if (!trkLoaded) { trkPending.push(p); return; } // today's saved track is still loading: don't start a second one
  if (Date.now() - t > 10 * 60000 && dayKey(t) !== trk.day) return; // a stale fix from another day
  const day = dayKey(t);
  if (day !== trk.day) { saveTrack(); if (shownDays.includes(trk.day)) { joinPrev = (joinPrev || []).concat(trk.pts); shownDays = trkJoin() ? [...shownDays, day] : [day]; if (!trkJoin()) joinPrev = null; shownDay = day; } trk = {day, pts: []}; }
  const last = trk.pts[trk.pts.length - 1];
  if (last) {
    const [a, b] = ll2g(last[1], last[2]), [c, d] = ll2g(lat, lon), m = Math.hypot(a - c, b - d);
    if (m < 5 && t - last[0] < 60000) return;
    if (m < 1) return;
  }
  const q = [t, +lat.toFixed(6), +lon.toFixed(6), Math.round(acc)];
  if (last && t > last[0] && !reachable(last, q)) { // a far jump: hold it until several fixes agree with the new place
    const P = onFix.pend || (onFix.pend = []);
    if (P.length && !reachable(P[P.length - 1], q)) P.length = 0;
    P.push(q);
    if (!(P.length >= 5 && new Set(P.map(x => x[1].toFixed(5) + ',' + x[2].toFixed(5))).size >= 4 && P[P.length - 1][0] - P[0][0] >= 120e3)) return;
    trk.pts.push(...P.slice(0, -1)); P.length = 0;
  } else if (onFix.pend) onFix.pend.length = 0;
  if (last && t < last[0]) { trk.pts.push(q); trk.pts.sort((a, b) => a[0] - b[0]); } else trk.pts.push(q); // late delivery: keep time order
  const n = trk.pts.length; // the point before this one went far away and came straight back: drop it
  if (n >= 3 && isSpike(trk.pts[n - 3], trk.pts[n - 2], trk.pts[n - 1])) trk.pts.splice(n - 2, 1);
  trkDirty = true;
  clearTimeout(onFix.h);
  if (document.hidden) saveTrack(); else onFix.h = setTimeout(saveTrack, 2000); // the page can be killed at any moment on a phone
  window.dispatchEvent(new Event('trackchange'));
}
function trackStats(pts) {
  let m = 0;
  for (let i = 1; i < pts.length; i++) if (!trkBreak(pts[i - 1], pts[i])) m += hav(pts[i - 1], pts[i]);
  return {m, t0: pts.length ? pts[0][0] : 0, t1: pts.length ? pts[pts.length - 1][0] : 0};
}
// position at time t from the track of that day (interpolated, within 10 minutes of a fix)
async function positionAt(t) {
  const pts = dayKey(t) === trk.day ? trk.pts : await loadTrack(dayKey(t));
  if (!pts.length) return null;
  let i = pts.findIndex(p => p[0] >= t);
  if (i === 0) return t >= pts[0][0] - 600000 ? {lat: pts[0][1], lon: pts[0][2]} : null;
  if (i < 0) { const l = pts[pts.length - 1]; return t - l[0] <= 600000 ? {lat: l[1], lon: l[2]} : null; }
  const a = pts[i - 1], b = pts[i];
  if (b[0] - a[0] > 1200000) { const n = t - a[0] < b[0] - t ? a : b; return Math.abs(n[0] - t) <= 600000 ? {lat: n[1], lon: n[2]} : null; }
  const f = (t - a[0]) / Math.max(b[0] - a[0], 1);
  return {lat: a[1] + (b[1] - a[1]) * f, lon: a[2] + (b[2] - a[2]) * f};
}

// ---------- waypoints & photos ----------
let wpts = [], photos = [];
const saveWpts = () => kv.set('wpts', wpts).catch(() => toast('保存できませんでした'));
const savePhotos = () => kv.set('photos', photos).catch(() => toast('保存できませんでした'));
async function addWaypoint(lat, lon, name) {
  const [gx, gy] = ll2g(lat, lon), r = await depthAt(gx, gy);
  const w = {id: Date.now().toString(36), name: name || `地点${wpts.length + 1}`, lat: +lat.toFixed(6), lon: +lon.toFixed(6), d: r && r.d >= 0 ? +r.d.toFixed(1) : null, t: Date.now()};
  wpts.push(w); await saveWpts(); requestDraw(); window.dispatchEvent(new Event('marks'));
  toast(`「${w.name}」を登録しました${w.d != null ? `（水深 ${w.d} m）` : ''}`);
  return w;
}

// ---------- share waypoints by link (LINE etc.): the points travel inside the URL (#pts=...), no server ----------
// The receiver opens the link in a normal browser; no app needed. The link also carries the data key (see app.js unlock).
const SHARE_BASE = 'https://katoakira1114-png.github.io/yaeyamadepth/';
const b64u = s => { const u = new TextEncoder().encode(s); let b = ''; for (let i = 0; i < u.length; i++) b += String.fromCharCode(u[i]); return btoa(b).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
const unb64u = s => { const b = atob(s.replace(/-/g, '+').replace(/_/g, '/')); return new TextDecoder().decode(Uint8Array.from(b, c => c.charCodeAt(0))); };
function shareURL(list) {
  const a = list.map(w => { const r = [w.name, w.lat, w.lon, w.d != null ? w.d : null]; if (w.note) r.push(w.note.slice(0, 300)); return r; });
  const web = location.protocol === 'https:' && !NATIVE && !/^(localhost|127\.)/.test(location.hostname);
  let k = ''; try { k = localStorage.getItem('k') || ''; } catch (e) {}
  // the key goes along so the receiver needs no passphrase (user's choice, 2026-11-19); anyone the link is forwarded to can see the map
  return (web ? location.origin + location.pathname : SHARE_BASE) + '#pts=' + b64u(JSON.stringify(a)) + (k ? '&k=' + k.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '') : '');
}
function readShared(hash) {
  const m = (hash || '').match(/[#&]pts=([A-Za-z0-9_-]+)/); if (!m) return null;
  try {
    const a = JSON.parse(unb64u(m[1])); if (!Array.isArray(a)) return null;
    return a.slice(0, 300).map((r, i) => Array.isArray(r) ? {id: 's' + i, name: String(r[0] || `地点${i + 1}`).slice(0, 60), lat: +r[1], lon: +r[2], d: r[3] == null || !isFinite(+r[3]) ? null : +r[3], note: String(r[4] || '').slice(0, 300)} : null)
      .filter(w => w && isFinite(w.lat) && isFinite(w.lon) && Math.abs(w.lat) <= 90 && Math.abs(w.lon) <= 180);
  } catch (e) { return null; }
}
const SHARED_NEW = readShared(location.hash); // points that arrived with this page load
let shared = SHARED_NEW || (() => { try { return JSON.parse(localStorage.getItem('shared') || '[]'); } catch (e) { return []; } })();
if (SHARED_NEW) try { localStorage.setItem('shared', JSON.stringify(shared)); } catch (e) {}
const gmap = w => `https://www.google.com/maps/search/?api=1&query=${w.lat},${w.lon}`;

async function sharePoints(list) {
  if (!list.length) { toast('共有する地点がありません'); return; }
  const url = shareURL(list), one = list.length === 1 ? list[0] : null;
  const title = one ? `地点「${one.name}」` : `地点 ${list.length}件`;
  const text = `${title}${one && one.d != null ? `（推定水深 ${one.d} m）` : ''}\n八重山 水深マップで見られます（ブラウザで開けます）`;
  if (NATIVE && NATIVE.shareText) { try { await NATIVE.shareText(title, text, url); return; } catch (e) { if (/cancel/i.test(e.message || '')) return; } }
  else if (navigator.share) { try { await navigator.share({title, text, url}); return; } catch (e) { if (e.name === 'AbortError') return; } }
  // no share sheet (PC browser etc.): show the link with copy / LINE buttons
  $('shtxt').value = text + '\n' + url;
  $('bShLine').href = 'https://line.me/R/share?text=' + encodeURIComponent(text + '\n' + url);
  $('sh').hidden = false;
}
$('bShCopy').onclick = async () => {
  try { await navigator.clipboard.writeText($('shtxt').value); toast('コピーしました。LINEに貼り付けてください'); }
  catch (e) { $('shtxt').select(); document.execCommand && document.execCommand('copy'); toast('コピーしました'); }
};
$('bShClose').onclick = () => { $('sh').hidden = true; };

// shown on the passphrase screen, so a receiver without the passphrase still sees where the points are
function lockExtra() {
  const el = $('lockshared'); if (!el) return;
  if (!SHARED_NEW || !SHARED_NEW.length) { el.hidden = true; return; }
  el.innerHTML = `<p><b>共有された地点が ${SHARED_NEW.length} 件あります。</b>リンクが古くて開けないときは、合言葉を入れると水深図の上に表示します。</p>`
    + SHARED_NEW.map(w => `<div class="li"><div><b>${esc(w.name)}</b><br><small>${w.d != null ? '推定水深 ' + w.d + ' m ・ ' : ''}${w.lat.toFixed(5)}, ${w.lon.toFixed(5)}</small>${w.note ? `<div class="memo">${esc(w.note)}</div>` : ''}</div>
      <div class="ops"><a class="btn" href="${gmap(w)}" target="_blank" rel="noopener">Googleマップ</a></div></div>`).join('');
  el.hidden = false;
}
function sharedAt(pt) { return shared.find(w => { const [gx, gy] = ll2g(w.lat, w.lon); return Math.hypot(gx - pt[0], gy - pt[1]) < 1; }); }
function showSharedOnArrival() {
  if (!SHARED_NEW || !SHARED_NEW.length) return;
  setFollow(false);
  const g = SHARED_NEW.map(w => ll2g(w.lat, w.lon)), xs = g.map(p => p[0]), ys = g.map(p => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  view.cx = (x0 + x1) / 2; view.cy = (y0 + y1) / 2;
  view.s = Math.min(VW / (x1 - x0 + 1500), VH / (y1 - y0 + 1500), 0.3 * dpr);
  if (SHARED_NEW.length === 1) { tapPt = g[0]; showTap(); }
  requestDraw();
  toast(`共有された地点 ${SHARED_NEW.length} 件を表示しています（水色のピン）`);
}
async function saveShared(w) {
  if (wpts.some(x => Math.abs(x.lat - w.lat) < 1e-6 && Math.abs(x.lon - w.lon) < 1e-6)) { toast('すでに自分の地点にあります'); return; }
  const n = await addWaypoint(w.lat, w.lon, w.name);
  if (w.note) { n.note = w.note; await saveWpts(); }
}
function clearShared() {
  if (!confirm('共有された地点を地図から消しますか？（自分の地点は残ります）')) return;
  shared = []; try { localStorage.removeItem('shared'); } catch (e) {}
  if (/[#&]pts=/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search);
  requestDraw(); openWp();
}

async function resizeJPEG(file, max) {
  const bmp = await createImageBitmap(file);
  const k = Math.min(1, max / Math.max(bmp.width, bmp.height)), c = document.createElement('canvas');
  c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
  return new Promise(ok => c.toBlob(ok, 'image/jpeg', 0.85));
}
async function addPhoto(file, pos, t, src) {
  const id = t.toString(36) + Math.random().toString(36).slice(2, 6);
  const [big, th] = [await resizeJPEG(file, 1600), await resizeJPEG(file, 240)];
  await kv.set('ph:' + id, big); await kv.set('th:' + id, th);
  const [gx, gy] = ll2g(pos.lat, pos.lon), r = await depthAt(gx, gy);
  photos.push({id, t, lat: +pos.lat.toFixed(6), lon: +pos.lon.toFixed(6), d: r && r.d >= 0 ? +r.d.toFixed(1) : null, src});
  photos.sort((a, b) => a.t - b.t); await savePhotos(); requestDraw(); window.dispatchEvent(new Event('marks'));
}

// minimal EXIF reader: DateTimeOriginal (+offset) and GPS position from a JPEG
async function readExif(file) {
  try {
    const v = new DataView(await file.slice(0, 256 * 1024).arrayBuffer());
    if (v.getUint16(0) !== 0xFFD8) return {};
    let o = 2;
    while (o < v.byteLength - 4) {
      const m = v.getUint16(o), len = v.getUint16(o + 2);
      if (m === 0xFFE1 && v.getUint32(o + 4) === 0x45786966) {
        const T = o + 10, le = v.getUint16(T) === 0x4949, u16 = p => v.getUint16(T + p, le), u32 = p => v.getUint32(T + p, le);
        const ifd = p => { const n = u16(p), e = {}; for (let i = 0; i < n; i++) { const q = p + 2 + i * 12; e[u16(q)] = {type: u16(q + 2), cnt: u32(q + 4), at: q + 8}; } return e; };
        const str = en => { const p = en.cnt > 4 ? u32(en.at) : en.at; let s = ''; for (let i = 0; i < en.cnt - 1; i++) s += String.fromCharCode(v.getUint8(T + p + i)); return s; };
        const rats = en => { const p = u32(en.at), a = []; for (let i = 0; i < en.cnt; i++) a.push(u32(p + i * 8) / u32(p + i * 8 + 4)); return a; };
        const ref = en => String.fromCharCode(v.getUint8(T + en.at));
        const out = {}, i0 = ifd(u32(4));
        if (i0[0x8769]) {
          const ex = ifd(u32(i0[0x8769].at));
          if (ex[0x9003]) {
            const s = str(ex[0x9003]).match(/(\d+):(\d+):(\d+) (\d+):(\d+):(\d+)/), off = ex[0x9011] ? str(ex[0x9011]) : null;
            if (s) out.t = off ? Date.parse(`${s[1]}-${s[2]}-${s[3]}T${s[4]}:${s[5]}:${s[6]}${off}`) : new Date(+s[1], s[2] - 1, +s[3], +s[4], +s[5], +s[6]).getTime();
          }
        }
        if (i0[0x8825]) {
          const g = ifd(u32(i0[0x8825].at));
          if (g[2] && g[4]) {
            const dms = a => a[0] + a[1] / 60 + a[2] / 3600;
            out.lat = dms(rats(g[2])) * (g[1] && ref(g[1]) === 'S' ? -1 : 1); out.lon = dms(rats(g[4])) * (g[3] && ref(g[3]) === 'W' ? -1 : 1);
          }
        }
        return out;
      }
      if ((m & 0xFF00) !== 0xFF00) break;
      o += 2 + len;
    }
  } catch (e) {}
  return {};
}

$('cam').onchange = async e => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f) return;
  const t = Date.now();
  let pos = here && here.t && t - here.t < 120000 ? {lat: here.lat, lon: here.lon} : await positionAt(t);
  if (!pos) { toast('位置がわからないので、写真の場所を記録できませんでした（位置情報が取れているか確認してください）'); return; }
  toast('写真を保存しています…');
  try { await addPhoto(f, pos, t, 'camera'); toast('写真を撮った場所に記録しました'); } catch (err) { toast('写真を保存できませんでした'); }
};
$('imp').onchange = async e => {
  const files = [...e.target.files]; e.target.value = '';
  let ok = 0, ng = 0;
  toast(`${files.length}枚を読み込んでいます…`);
  for (const f of files) {
    const x = await readExif(f), t = x.t || f.lastModified;
    const pos = x.lat != null ? {lat: x.lat, lon: x.lon} : await positionAt(t);
    if (!pos) { ng++; continue; }
    try { await addPhoto(f, pos, t, 'import'); ok++; } catch (err) { ng++; }
  }
  toast(`${ok}枚に場所を付けました${ng ? `。${ng}枚は撮った時刻の航跡がないため、付けられませんでした` : ''}`);
  if (!$('trk').hidden) openTrack(shownDay);
};

// ---------- 2D overlays ----------
const TRK_COL = Array.from({length: 16}, (_, i) => { const f = i / 15; return `rgb(255,${Math.round(230 - 170 * f)},${Math.round(90 - 60 * f)})`; });
function drawOverlays() {
  const pts = showTrack ? curShown() : [];
  if (pts.length > 1) {
    ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.lineWidth = 3 * dpr; ctx.globalAlpha = .85;
    const n = pts.length, bins = TRK_COL.length;
    for (let b = 0; b < bins; b++) {
      const i0 = Math.floor(b * (n - 1) / bins), i1 = Math.floor((b + 1) * (n - 1) / bins);
      if (i1 <= i0) continue;
      ctx.strokeStyle = TRK_COL[b]; ctx.beginPath();
      const sparse = [];
      for (let i = i0; i <= i1; i++) { const [gx, gy] = ll2g(pts[i][1], pts[i][2]), [sx, sy] = g2s(gx, gy);
        if (i === i0 || trkBreak(pts[i - 1], pts[i])) ctx.moveTo(sx, sy);
        else if (hav(pts[i - 1], pts[i]) > 300) { sparse.push(i); ctx.moveTo(sx, sy); } else ctx.lineTo(sx, sy); }
      ctx.stroke();
      if (sparse.length) { // no fixes in between (app asleep etc.): a thin dashed line, the real way is unknown
        ctx.save(); ctx.setLineDash([6 * dpr, 6 * dpr]); ctx.lineWidth = 1.5 * dpr; ctx.globalAlpha = .6; ctx.beginPath();
        for (const i of sparse) { const a = g2s(...ll2g(pts[i - 1][1], pts[i - 1][2])), b = g2s(...ll2g(pts[i][1], pts[i][2])); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); }
        ctx.stroke(); ctx.restore();
      }
    }
    ctx.globalAlpha = 1;
    const [sx, sy] = g2s(...ll2g(pts[0][1], pts[0][2]));
    ctx.fillStyle = '#ffe066'; ctx.strokeStyle = '#333'; ctx.lineWidth = 1.5 * dpr; ctx.beginPath(); ctx.arc(sx, sy, 5 * dpr, 0, 7); ctx.fill(); ctx.stroke();
  }
  if (typeof wxDrawOverlay === 'function') wxDrawOverlay();
  const label = view.s * META.st >= 1.5;
  ctx.font = `600 ${12 * dpr}px sans-serif`; ctx.textBaseline = 'middle';
  for (const w of wpts) {
    const [sx, sy] = g2s(...ll2g(w.lat, w.lon)), r = 7 * dpr;
    ctx.fillStyle = '#ff4fa3'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2 * dpr;
    ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx - r * .8, sy - r * 1.6); ctx.arc(sx, sy - r * 2, r, Math.PI * .8, Math.PI * .2); ctx.closePath(); ctx.fill(); ctx.stroke();
    if (label) { ctx.lineWidth = 3 * dpr; ctx.strokeStyle = 'rgba(0,0,0,.6)'; ctx.strokeText(w.name, sx + r * 1.4, sy - r * 2); ctx.fillStyle = '#fff'; ctx.fillText(w.name, sx + r * 1.4, sy - r * 2); }
  }
  for (const w of shared) {
    const [sx, sy] = g2s(...ll2g(w.lat, w.lon)), r = 7 * dpr;
    ctx.fillStyle = '#29c5ff'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2 * dpr;
    ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx - r * .8, sy - r * 1.6); ctx.arc(sx, sy - r * 2, r, Math.PI * .8, Math.PI * .2); ctx.closePath(); ctx.fill(); ctx.stroke();
    if (label) { ctx.lineWidth = 3 * dpr; ctx.strokeStyle = 'rgba(0,0,0,.6)'; ctx.strokeText(w.name, sx + r * 1.4, sy - r * 2); ctx.fillStyle = '#fff'; ctx.fillText(w.name, sx + r * 1.4, sy - r * 2); }
  }
  for (const p of photos) {
    if (showTrack === false && shownDays.includes(dayKey(p.t))) continue;
    const [sx, sy] = g2s(...ll2g(p.lat, p.lon)), r = 7 * dpr;
    ctx.fillStyle = '#a259ff'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2 * dpr;
    ctx.beginPath(); ctx.roundRect ? ctx.roundRect(sx - r, sy - r * .75, r * 2, r * 1.5, 3 * dpr) : ctx.rect(sx - r, sy - r * .75, r * 2, r * 1.5); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(sx, sy, r * .38, 0, 7); ctx.fill();
  }
}
function tapHit(sx, sy) {
  const lim = 22 * dpr;
  let best = null, bd = lim;
  for (const p of photos) { const [x, y] = g2s(...ll2g(p.lat, p.lon)), d = Math.hypot(x - sx, y - sy); if (d < bd) { bd = d; best = p; } }
  if (best) { openPhoto(best.id); return true; }
  for (const w of [...wpts, ...shared]) { const [x, y] = g2s(...ll2g(w.lat, w.lon)), d = Math.hypot(x - sx, y - (sy + 14 * dpr)); if (d < lim) { tapPt = ll2g(w.lat, w.lon); requestDraw(); showTap(); return true; } }
  if (typeof wxTrackHit === 'function' && wxTrackHit(sx, sy)) return true;
  return false;
}
function wpAt(pt) { return wpts.find(w => { const [gx, gy] = ll2g(w.lat, w.lon); return Math.hypot(gx - pt[0], gy - pt[1]) < 1; }); }
function tapExtra(pt) {
  const w = wpAt(pt), sw = w ? null : sharedAt(pt);
  if (sw) return `<br><b style="color:#7fdcff">共有された地点「${esc(sw.name)}」</b>${sw.note ? `<div class="memo">${esc(sw.note).replace(/\n/g, '<br>')}</div>` : ''}<br><button id="bTapSaveSh" style="margin-top:6px;padding:5px 12px">自分の地点に保存</button>`;
  return w ? `<br><b style="color:#ff8cc6">登録地点「${esc(w.name)}」</b>（${new Date(w.t).toLocaleString('ja-JP')}）${w.note ? `<div class="memo">${esc(w.note).replace(/\n/g, '<br>')}</div>` : ''}<br><button id="bTapEdit" data-id="${w.id}" style="margin-top:6px;padding:5px 12px">詳細・メモ</button> <button id="bTapShare" data-id="${w.id}" style="margin-top:6px;padding:5px 12px">LINEなどで共有</button>`
    : `<br><button id="bTapReg" style="margin-top:6px;padding:5px 12px">ここを地点登録</button> <button id="bTapWalk" style="margin-top:6px;padding:5px 12px">🚶 ここをVRで歩く</button>`;
}
function tapWire() {
  const b = $('bTapReg');
  if (b) b.onclick = async () => { const [lat, lon] = g2ll(tapPt[0], tapPt[1]); const w = await addWaypoint(lat, lon); showTap(); openWpEdit(w); };
  const e = $('bTapEdit');
  if (e) e.onclick = () => openWpEdit(wpts.find(w => w.id === e.dataset.id));
  const sh = $('bTapShare');
  if (sh) sh.onclick = () => { const w = wpts.find(x => x.id === sh.dataset.id); if (w) sharePoints([w]); };
  const wk = $('bTapWalk');
  if (wk) wk.onclick = () => walkAt(tapPt[0], tapPt[1]);
  const ss = $('bTapSaveSh');
  if (ss) ss.onclick = async () => { const w = sharedAt(tapPt); if (w) { await saveShared(w); showTap(); } };
}

// ---------- sheets ----------
function openWp() {
  const rows = wpts.slice().reverse().map(w => {
    const dist = here ? ' ・ ' + fmtDist(Math.hypot(...[0, 1].map(i => ll2g(w.lat, w.lon)[i] - [here.gx, here.gy][i]))) : '';
    return `<div class="li"><div><b>${esc(w.name)}</b><br><small>${w.d != null ? w.d + ' m' : '—'} ・ ${new Date(w.t).toLocaleString('ja-JP', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'})}${dist}</small>${w.note ? `<div class="memo">${esc(w.note)}</div>` : ''}</div>
      <div class="ops"><button data-go="${w.id}">地図</button><button data-ren="${w.id}">詳細</button><button data-sh="${w.id}">共有</button></div></div>`;
  }).join('') || '<p>まだ登録した地点はありません。</p>';
  const srows = shared.length ? `<h3 style="color:#7fdcff">共有された地点（${shared.length}件）</h3>` + shared.map(w => `<div class="li"><div><b>${esc(w.name)}</b><br><small>${w.d != null ? w.d + ' m' : '—'}</small>${w.note ? `<div class="memo">${esc(w.note)}</div>` : ''}</div>
      <div class="ops"><button data-sgo="${w.id}">地図</button><button data-ssave="${w.id}">保存</button></div></div>`).join('')
    + '<div class="row"><button id="bShClear" style="font-size:13px;padding:6px 12px">共有された地点を消す</button></div>' : '';
  $('wplist').innerHTML = rows + srows;
  $('bWpShareAll').disabled = !wpts.length;
  if ($('bShClear')) $('bShClear').onclick = clearShared;
  $('wp').hidden = false;
}
$('wplist').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  const sid = b.dataset.sgo || b.dataset.ssave, sw = sid && shared.find(x => x.id === sid);
  if (sw && b.dataset.sgo) { $('wp').hidden = true; goTo(sw.lat, sw.lon); tapPt = ll2g(sw.lat, sw.lon); showTap(); return; }
  if (sw && b.dataset.ssave) { await saveShared(sw); openWp(); return; }
  const id = b.dataset.go || b.dataset.ren || b.dataset.del || b.dataset.sh, w = wpts.find(x => x.id === id); if (!w) return;
  if (b.dataset.sh) { sharePoints([w]); return; }
  if (b.dataset.go) { $('wp').hidden = true; goTo(w.lat, w.lon); tapPt = ll2g(w.lat, w.lon); showTap(); }
  if (b.dataset.ren) openWpEdit(w);
};
function goTo(lat, lon) { setFollow(false); const [gx, gy] = ll2g(lat, lon); view.cx = gx; view.cy = gy; if (view.s < 0.1 * dpr) view.s = 0.15 * dpr; requestDraw(); }
$('bWp').onclick = openWp;
$('bWpHere').onclick = async () => { if (!here) { toast('現在地がまだわかりません'); return; } const w = await addWaypoint(here.lat, here.lon); openWp(); openWpEdit(w); };

// edit name and memo of a waypoint; the memo can be dictated
let wpEdit = null;
function openWpEdit(w) {
  if (!w) return;
  wpEdit = w; $('wpename').value = w.name; $('wpenote').value = w.note || '';
  $('wpeinfo').textContent = `${w.d != null ? '推定水深 ' + w.d + ' m ・ ' : ''}${new Date(w.t).toLocaleString('ja-JP')}`;
  $('wpe').hidden = false;
}
$('bWpeSave').onclick = async () => {
  stopDictation();
  wpEdit.name = $('wpename').value.trim() || wpEdit.name; wpEdit.note = $('wpenote').value.trim();
  await saveWpts(); $('wpe').hidden = true; requestDraw(); window.dispatchEvent(new Event('marks'));
  if (!$('wp').hidden) openWp();
  if (tapPt && !$('tap').hidden) showTap();
};
$('bWpeDel').onclick = async () => {
  if (!(await deleteWaypoint(wpEdit))) return;
  stopDictation(); $('wpe').hidden = true;
  if (!$('wp').hidden) openWp();
  if (tapPt && !$('tap').hidden) { tapPt = null; $('tap').hidden = true; }
};
async function deleteWaypoint(w) {
  if (!w || !confirm(`「${w.name}」を削除しますか？（メモも消えます）`)) return false;
  wpts = wpts.filter(x => x !== w); await saveWpts(); requestDraw(); window.dispatchEvent(new Event('marks'));
  toast(`「${w.name}」を削除しました`); return true;
}
$('bWpeCancel').onclick = () => { stopDictation(); $('wpe').hidden = true; };
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
function stopDictation() { if (rec) { try { rec.stop(); } catch (e) {} rec = null; } $('bMic').classList.remove('on'); }
$('bMic').onclick = () => {
  if (rec) { stopDictation(); return; }
  if (NATIVE) {
    const ta = $('wpenote'), base = ta.value ? ta.value.replace(/\s*$/, '') + '\n' : '';
    rec = {stop: NATIVE.stopDictate}; $('bMic').classList.add('on'); toast('話してください（もう一度押すと終了）');
    NATIVE.dictate(txt => { ta.value = base + txt; }, () => { rec = null; $('bMic').classList.remove('on'); })
      .catch(e => { toast(e.message === 'not-allowed' ? 'マイクの使用が許可されていません' : '音声認識が使えません。キーボードのマイクを使ってください'); rec = null; $('bMic').classList.remove('on'); });
    return;
  }
  if (!SR) { toast('この端末ではマイクボタンが使えません。キーボードのマイクで音声入力してください'); return; }
  const ta = $('wpenote'), base = ta.value ? ta.value.replace(/\s*$/, '') + '\n' : '';
  rec = new SR(); rec.lang = 'ja-JP'; rec.interimResults = true; rec.continuous = true;
  rec.onresult = ev => { let txt = ''; for (let i = 0; i < ev.results.length; i++) txt += ev.results[i][0].transcript; ta.value = base + txt; };
  rec.onerror = ev => { toast(ev.error === 'network' ? '音声認識には通信が必要です。圏外ではキーボードのマイクを使ってください' : ev.error === 'not-allowed' ? 'マイクの使用が許可されていません' : '音声認識が止まりました'); stopDictation(); };
  rec.onend = () => stopDictation();
  try { rec.start(); $('bMic').classList.add('on'); toast('話してください（もう一度押すと終了）'); } catch (e) { stopDictation(); }
};
$('bWpGpx').onclick = () => exportGPX('地点', [], wpts, []);
$('bWpShareAll').onclick = () => sharePoints(wpts);
$('bWpClose').onclick = () => { $('wp').hidden = true; };

async function openTrack(day) {
  await saveTrack();
  shownDay = day || shownDay;
  const keys = ((await kv.keys().catch(() => [])) || []).filter(k => typeof k === 'string' && /^trk:\d{4}-\d\d-\d\d$/.test(k)).map(k => k.slice(4));
  if (!keys.includes(trk.day)) keys.push(trk.day);
  shownDays = trkJoin() ? await joinDays(shownDay, keys) : [shownDay];
  if (shownDays.includes(trk.day)) { shownPts = null; joinPrev = await ptsForDays(shownDays.filter(d => d < trk.day)); }
  else { shownPts = await ptsForDays(shownDays); joinPrev = null; }
  keys.sort().reverse();
  $('trkday').innerHTML = keys.map(k => `<option value="${k}"${k === shownDay ? ' selected' : ''}>${k}${k === trk.day ? '（今日）' : ''}${shownDays.length > 1 && shownDays.includes(k) && k !== shownDay ? '（つながり）' : ''}</option>`).join('');
  const pts = curShown(), s = trackStats(pts), md = t => { const d = new Date(t); return `${d.getMonth() + 1}/${d.getDate()} ${hm(t)}`; };
  $('trkstat').innerHTML = pts.length > 1 ? (shownDays.length > 1 ? `<b>${shownDays.length}日つづきの記録</b><br>${md(s.t0)}〜${md(s.t1)}` : `${hm(s.t0)}〜${hm(s.t1)}`) + ` ・ 距離 <b>${fmtDist(s.m)}</b> ・ ${pts.length}点` : 'この日の航跡はまだありません。';
  $('trkjoin').checked = trkJoin();
  const ph = photos.filter(p => shownDays.includes(dayKey(p.t)));
  $('phlist').innerHTML = ph.length ? '' : '<p><small>この日の写真はありません。</small></p>';
  for (const p of ph) {
    const im = document.createElement('img'); im.className = 'th'; im.dataset.id = p.id; im.alt = hm(p.t);
    kv.get('th:' + p.id).then(b => { if (b) im.src = URL.createObjectURL(b); });
    $('phlist').appendChild(im);
  }
  $('trkmode').value = trkMode(shownDay);
  $('trkshow').checked = showTrack; $('wake').checked = wakeOn; $('bgrec').checked = localStorage.getItem('bgrec') !== '0';
  $('trk').hidden = false; requestDraw(); window.dispatchEvent(new Event('trackchange'));
  if (typeof wxSheet === 'function') wxSheet(shownDays);
}
$('bTrk').onclick = () => openTrack();
$('bCam').onclick = () => $('cam').click();
$('trkday').onchange = e => openTrack(e.target.value);
$('trkmode').onchange = async e => {
  try { for (const d of shownDays) localStorage.setItem('trkmode:' + d, e.target.value); } catch (er) {}
  if (shownDays.includes(trk.day)) { await saveTrack(); trk.pts = await loadTrack(trk.day); }
  openTrack(shownDay);
};
$('trkjoin').onchange = e => { try { localStorage.setItem('trkJoin', e.target.checked ? '1' : '0'); } catch (er) {} openTrack(shownDay); };
$('trkshow').onchange = e => { showTrack = e.target.checked; requestDraw(); window.dispatchEvent(new Event('trackchange')); };
$('phlist').onclick = e => { const im = e.target.closest('img'); if (im) openPhoto(im.dataset.id); };
$('bTrkGpx').onclick = () => exportGPX('航跡_' + (shownDays.length > 1 ? shownDays[0] + '〜' + shownDays[shownDays.length - 1] : shownDay), curShown(), [], photos.filter(p => shownDays.includes(dayKey(p.t))));
$('bTrkDel').onclick = async () => {
  if (!confirm(`${shownDay} の航跡を消しますか？（写真と地点は残ります）`)) return;
  if (shownDay === trk.day) { trk.pts = []; trkDirty = false; }
  await kv.del('trk:' + shownDay); await kv.del('trkraw:' + shownDay).catch(() => {}); openTrack(shownDay);
};
$('bTrkClose').onclick = () => { $('trk').hidden = true; };
$('bImp').onclick = () => $('imp').click();

let photoCur = null;
async function openPhoto(id) {
  const p = photos.find(x => x.id === id); if (!p) return;
  photoCur = p;
  const b = await kv.get('ph:' + id);
  $('phimg').src = b ? URL.createObjectURL(b) : '';
  $('phinfo').innerHTML = `${new Date(p.t).toLocaleString('ja-JP')} ・ 水深 ${p.d != null ? p.d + ' m' : '—'}<br>${fmtDM(p.lat, '北緯', '南緯')} ${fmtDM(p.lon, '東経', '西経')}${p.src === 'import' ? '<br><small>写真アプリから読み込み（位置は撮影時刻と航跡から推定）</small>' : ''}`;
  $('ph').hidden = false;
}
$('bPhMap').onclick = () => { $('ph').hidden = true; $('trk').hidden = true; window.dispatchEvent(new Event('leave3d')); goTo(photoCur.lat, photoCur.lon); };
$('bPhDel').onclick = async () => {
  if (!confirm('この写真を削除しますか？')) return;
  photos = photos.filter(x => x !== photoCur); await savePhotos(); await kv.del('ph:' + photoCur.id); await kv.del('th:' + photoCur.id);
  $('ph').hidden = true; requestDraw(); window.dispatchEvent(new Event('marks')); if (!$('trk').hidden) openTrack(shownDay);
};
$('bPhClose').onclick = () => { $('ph').hidden = true; };

// ---------- keep the screen on so the log keeps running ----------
let wakeOn = false, wakeLock = null;
async function requestWake() { try { wakeLock = await navigator.wakeLock.request('screen'); } catch (e) { wakeLock = null; } }
$('wake').onchange = async e => {
  wakeOn = e.target.checked;
  if (wakeOn) { if (!('wakeLock' in navigator)) { toast('この端末では使えません。端末の「自動ロック」を「なし」にしてください'); e.target.checked = wakeOn = false; return; } await requestWake(); }
  else if (wakeLock) { wakeLock.release().catch(() => {}); wakeLock = null; }
};

// ---------- GPX export ----------
async function exportGPX(name, pts, wps, phs) {
  const iso = t => new Date(t).toISOString();
  const wx = [...wps.map(w => ({lat: w.lat, lon: w.lon, t: w.t, n: w.name, d: w.d})), ...phs.map(p => ({lat: p.lat, lon: p.lon, t: p.t, n: '写真 ' + hm(p.t), d: p.d}))]
    .map(w => `<wpt lat="${w.lat}" lon="${w.lon}"><time>${iso(w.t)}</time><name>${esc(w.n)}</name>${w.d != null ? `<desc>推定水深 ${w.d} m</desc>` : ''}</wpt>`).join('\n');
  const tr = pts.length ? `<trk><name>${esc(name)}</name><trkseg>\n${pts.map(p => `<trkpt lat="${p[1]}" lon="${p[2]}"><time>${iso(p[0])}</time></trkpt>`).join('\n')}\n</trkseg></trk>` : '';
  const gpx = `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="八重山 水深マップ" xmlns="http://www.topografix.com/GPX/1/1">\n${wx}\n${tr}\n</gpx>\n`;
  if (NATIVE) { try { await NATIVE.shareFile(name + '.gpx', gpx); } catch (e) { if (!/cancel/i.test(e.message || '')) toast('書き出せませんでした'); } return; }
  const file = new File([gpx], name + '.gpx', {type: 'application/gpx+xml'});
  try { if (navigator.canShare && navigator.canShare({files: [file]})) { await navigator.share({files: [file]}); return; } } catch (e) { if (e.name === 'AbortError') return; }
  const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = file.name; document.body.appendChild(a); a.click(); a.remove();
}

// ---------- 海底の色を2D地図に重ねる（ボタンで 切 → 衛星そのまま → 補正色(推定) → 切）----------
let botMode = 0, botImgs = {};
const BOTF = {1: 'data/v3/bottom_sat.webp', 2: 'data/v3/bottom.webp', 3: 'data/v3/benthic.webp', 4: 'data/v3/wetland.webp'};
$('bBot').onclick = async () => {
  botMode = (botMode + 1) % 5; $('bBot').classList.toggle('on', botMode > 0);
  for (const k of Object.keys(botImgs)) if (+k !== botMode) { try { botImgs[k].close(); } catch (e) {} delete botImgs[k]; } // 5672×4080 ≈ 90 MB each: keep only the one on show
  if (botMode && !botImgs[botMode]) {
    try { botImgs[botMode] = await loadBitmap(await getData(BOTF[botMode])); }
    catch (e) { toast('海底の色データを読み込めませんでした'); botMode = 0; $('bBot').classList.remove('on'); }
  }
  toast(['海底の色: なし', '海底の色: 衛星写真そのまま（浅場。八重山全域）', '海底の色: 補正色（水深10m以内、推定、八重山全域。明るい=砂、暗い=岩・サンゴ・海藻）', '底質（Allen Coral Atlas、八重山全域。赤=サンゴ/藻、茶=岩、黄=砂、橙茶=礫、緑=海草。非商用データ）', '潮間帯・湿地（青=満潮で冠水し干潮で干上がる帯、橙=大潮の最高潮位だけ冠水、濃緑=マングローブ、薄緑=湿地。5m標高×気象庁の潮位基準+衛星の光スペクトル+WorldCover）'][botMode]);
  requestDraw();
};
let benVec = null, benVecLoading = false;
const BEN_RGB = ['rgb(255,95,60)', 'rgb(110,95,90)', 'rgb(248,232,150)', 'rgb(190,150,105)', 'rgb(40,165,75)', 'rgb(130,205,130)'];
async function loadBenVec() {
  if (benVec || benVecLoading) return; benVecLoading = true;
  try {
    const blob = await getData('data/v3/benthic_vec.json.gz');
    const txt = await new Response(blob.stream().pipeThrough(new DecompressionStream('gzip'))).text();
    benVec = JSON.parse(txt).map(([c, rings]) => {
      const R = rings.map(o => { const a = new Float32Array(o.length); let x = o[0], y = o[1]; a[0] = x; a[1] = y; for (let i = 2; i < o.length; i += 2) { x += o[i]; y += o[i + 1]; a[i] = x; a[i + 1] = y; } return a; });
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; const o = R[0];
      for (let i = 0; i < o.length; i += 2) { if (o[i] < x0) x0 = o[i]; if (o[i] > x1) x1 = o[i]; if (o[i + 1] < y0) y0 = o[i + 1]; if (o[i + 1] > y1) y1 = o[i + 1]; }
      return {c, R, bb: [x0, y0, x1, y1]};
    });
    requestDraw();
  } catch (e) { benVec = null; }
}
function drawBenVec() { // polygons in the visible window, at the zoom where the 20 m raster looks blocky
  const [gx0, gy0] = s2g(0, 0), [gx1, gy1] = s2g(VW, VH);
  ctx.save(); ctx.globalAlpha = 0.8;
  for (const p of benVec) {
    const b = p.bb; if (b[2] < gx0 || b[0] > gx1 || b[3] < gy0 || b[1] > gy1) continue;
    ctx.beginPath();
    for (const r of p.R) { for (let i = 0; i < r.length; i += 2) { const [sx, sy] = g2s(r[i], r[i + 1]); i ? ctx.lineTo(sx, sy) : ctx.moveTo(sx, sy); } ctx.closePath(); }
    ctx.fillStyle = BEN_RGB[p.c]; ctx.fill('evenodd');
  }
  ctx.restore();
}
function drawBottom() {
  if (botMode === 3 && view.s > 0.08) { if (benVec) { drawBenVec(); return; } loadBenVec(); }
  const im = botMode && botImgs[botMode]; if (!im) return;
  const full = im.width === 5672, [x, y] = g2s(full ? 0 : 67340, full ? 0 : 5940); ctx.save(); ctx.globalAlpha = botMode === 1 ? 0.9 : botMode === 3 ? 0.8 : botMode === 4 ? 0.9 : 0.72; ctx.imageSmoothingEnabled = true;
  ctx.drawImage(im, x, y, (full ? 5672 : 2048) * 20 * view.s, (full ? 4080 : 2197) * 20 * view.s); ctx.restore();
}


// ---------- 川・池・道路を2D地図に重ねる（OpenStreetMap）----------
let landOn = false, landData = null;
const decL = o => { const p = []; let x = o[0], y = o[1]; p.push([x, y]); for (let i = 2; i < o.length; i += 2) { x += o[i]; y += o[i + 1]; p.push([x, y]); } return p; };
const ROAD_W = ['#f0b040', '#f5d880', '#ececdf', '#d8d8d8', '#b8b8b8'];
$('bLand').onclick = async () => {
  landOn = !landOn; $('bLand').classList.toggle('on', landOn);
  if (landOn && !landData) {
    try { const d = JSON.parse(await (await getData('data/v3/land.json')).text()); landData = {rivers: d.rivers.map(([w, o]) => [w, decL(o)]), water: d.water.map(decL), roads: d.roads.map(([k, o]) => [k, decL(o)])}; }
    catch (e) { toast('川・道路のデータを読み込めませんでした'); landOn = false; $('bLand').classList.remove('on'); return; }
  }
  toast(landOn ? '川・池・道路を表示（石垣島。OpenStreetMap）' : '川・池・道路: なし');
  requestDraw();
};
function drawLand() {
  if (!landOn || !landData) return;
  const path = (pts, close) => { pts.forEach(([x, y], i) => { const [sx, sy] = g2s(x, y); i ? ctx.lineTo(sx, sy) : ctx.moveTo(sx, sy); }); if (close) ctx.closePath(); };
  ctx.save(); ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  ctx.fillStyle = 'rgba(60,140,255,0.55)'; ctx.strokeStyle = '#3c8cff'; ctx.lineWidth = 1;
  for (const w of landData.water) { ctx.beginPath(); path(w, true); ctx.fill(); ctx.stroke(); }
  for (const [k, pts] of landData.roads) { ctx.strokeStyle = ROAD_W[k] || ROAD_W[4]; ctx.lineWidth = Math.max(0.6, (k < 2 ? 5 : 3) * view.s); ctx.beginPath(); path(pts); ctx.stroke(); }
  ctx.strokeStyle = '#2f80ff';
  for (const [w, pts] of landData.rivers) { ctx.lineWidth = Math.max(1.4, w * view.s); ctx.beginPath(); path(pts); ctx.stroke(); }
  ctx.restore();
}

// ---------- 最新版に更新 ----------
// ブラウザ版: アプリ本体のキャッシュを捨てて取り直す。
// Android アプリ: GitHub Pages の files.json と手元の版を比べ、変わったファイルだけ落として 'ota' キャッシュに入れる（sw.js が同梱ファイルより先に使う）。
const OTA_BASE = 'https://katoakira1114-png.github.io/yaeyamadepth/';
const UPD_LABEL = '最新版に更新（オンライン時）';
async function diagText() {
  const out = [];
  try { out.push('SW: ' + (navigator.serviceWorker ? (navigator.serviceWorker.controller ? '動作中' : '未制御') : 'なし') + (window.__swErr ? '(エラー ' + window.__swErr + ')' : '')); } catch (e) { out.push('SW: ?'); }
  try { const c = await caches.open('ota'); out.push('入替ファイル ' + (await c.keys()).length + '個'); } catch (e) { out.push('キャッシュ?'); }
  return out.join(' / ');
}
async function showDiag() { try { $('verNote').textContent = $('verNote').textContent.split(' 診断:')[0] + ' 診断: ' + (window.__otaInfo ? window.__otaInfo + ' / ' : '') + await diagText(); } catch (e) {} }
async function otaBuild() { // [packaged build, ota build]
  const j = async (u) => { try { const r = await fetch(u, {cache: 'no-store'}); return r.ok ? await r.json() : null; } catch (e) { return null; } };
  const pk = await j('files.json?b=1');
  const c = await caches.open('ota'); const m = await c.match(location.origin + '/__manifest');
  return [pk, m ? await m.json() : null, c];
}
async function otaUpdate() {
  const [pk, cur0, c] = await otaBuild();
  let cur = cur0;
  if (cur && pk && cur.build < pk.build) { await caches.delete('ota'); cur = null; } // a newer APK was installed: its files win
  const base = cur || pk || {files: {}};
  const r = await fetch(OTA_BASE + 'files.json?t=' + Date.now(), {cache: 'no-store'}); if (!r.ok) throw new Error('files.json ' + r.status);
  const remote = await r.json();
  const todo = Object.keys(remote.files).filter(p => base.files[p] !== remote.files[p]);
  window.__otaInfo = '公開の版 ' + remote.build + ' / 手元の版 ' + (base.build || '?') + ' / 差分 ' + todo.length + '個';
  if (!todo.length) return 0;
  await caches.delete('ota-stage'); const st = await caches.open('ota-stage');
  let done = 0, i = 0;
  const worker = async () => {
    while (i < todo.length) {
      const p = todo[i++];
      const rr = await fetch(OTA_BASE + p + '?h=' + remote.files[p], {cache: 'no-store'}); if (!rr.ok) throw new Error(p + ' ' + rr.status);
      await st.put(location.origin + '/' + p, rr); done++;
      $('bUpd').textContent = '更新中… ' + done + '/' + todo.length;
    }
  };
  await Promise.all([worker(), worker(), worker(), worker()]);
  const oc = await caches.open('ota'); // all downloaded: switch over
  for (const q of await st.keys()) await oc.put(q, await st.match(q));
  await oc.put(location.origin + '/__manifest', new Response(JSON.stringify(remote), {headers: {'content-type': 'application/json'}}));
  await caches.delete('ota-stage');
  return todo.length;
}
$('verNote').textContent = NATIVE ? 'ボタンを押すと、インターネット上（GitHub）の最新の内容に入れ替えます。画面や3D・データが対象で、新しい APK を入れ直す必要はありません。' : 'ブラウザ版は、オンラインのときに上のボタンで最新版に入れ替えます。';
// which version is running (so a stale install can be told from a missing feature)
(async () => {
  const fmt = b => b ? new Date(b * 1000).toLocaleString('ja-JP', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : 'なし';
  try {
    const j = async u => { try { const r = await fetch(u); return r.ok ? (await r.json()).build : 0; } catch (e) { return 0; } };
    const run = await j('files.json'), pk = NATIVE ? await j('files.json?b=1') : 0;
    $('verNote').textContent += ' 現在の版: ' + fmt(run) + (NATIVE ? '（同梱 ' + fmt(pk) + '）' : ''); setTimeout(showDiag, 1500);
  } catch (e) {}
})();
$('bUpd').onclick = async () => {
  if (!navigator.onLine) { toast('オフラインです。電波のあるところで押してください'); return; }
  $('bUpd').textContent = '更新中…'; $('bUpd').disabled = true;
  try {
    if (NATIVE) {
      const n = await otaUpdate();
      if (!n) { toast('すでに最新です（' + window.__otaInfo + '）'); $('bUpd').textContent = UPD_LABEL; $('bUpd').disabled = false; showDiag(); return; }
      toast(n + ' 個のファイルを更新しました（' + window.__otaInfo + '）。再読み込みします');
    } else {
      for (const k of await caches.keys()) if (k.startsWith('shell-')) await caches.delete(k);
      const r = await navigator.serviceWorker.getRegistration(); if (r) await r.update();
      toast('更新しました。再読み込みします');
    }
    setTimeout(() => location.reload(), 800);
  } catch (e) { $('bUpd').textContent = UPD_LABEL; $('bUpd').disabled = false; toast('更新できませんでした（' + e.message + '）'); }
  showDiag();
};

// ---------- 3D ----------
let v3 = null;
// walk / VR mode straight from the flat map (no 3D view first): starts at the tapped point
async function walkAt(gx, gy) {
  try { const [W, L] = await Promise.all([import('./walkvr.js'), import('./layers3d.js')]); await W.open(API3, L, gx, gy, {from2d: true}); }
  catch (e) { toast('歩くモードを開けませんでした（' + e.message + '）'); }
}
$('b3d').onclick = async () => {
  try { v3 = v3 || await import('./view3d.js'); v3.open(API3); }
  catch (e) { toast('立体表示を開けませんでした（' + e.message + '）'); }
};
// finest loaded sample at a grid point, synchronous (for building meshes)
function sampleSync(gx, gy) {
  const [ci, cj] = chunkOf(gx, gy), id = ci + '_' + cj;
  for (const k of ['h:' + id, 'c:' + id, 'base']) { const t = tiles.get(k); if (t && t.state === 'ok') { const r = sample(t, gx, gy); if (r) return r; } }
  return null;
}
const API3 = {
  get META() { return META; }, get follow() { return follow; }, get here() { return here; }, get view() { return view; }, get CSET() { return CSET; }, get HSET() { return HSET; },
  getData, load, sampleSync, ll2g, g2ll, depthAt, describe, ramp, LUT, LAND, STRUCTURE, fmtDM,
  track: () => showTrack ? curShown() : [], wpts: () => wpts, photos: () => photos, openPhoto, toast,
  pause2d: on => { paused2d = on; if (!on) requestDraw(); },
};

if (NATIVE) {
  ['wakeRow', 'trkNoteWeb', 'bDl'].forEach(id => { $(id).hidden = true; }); ['bgRow', 'trkNoteApp'].forEach(id => { $(id).hidden = false; });
  $('bgrec').onchange = e => { localStorage.setItem('bgrec', e.target.checked ? '1' : '0'); startGPS(); toast(e.target.checked ? '画面を消しても記録します' : 'アプリを開いている間だけ記録します'); };
}

async function extrasInit() {
  [wpts, photos] = [(await kv.get('wpts').catch(() => null)) || [], (await kv.get('photos').catch(() => null)) || []];
  trk.pts = await loadTrack(trk.day);
  trkLoaded = true; const pend = trkPending; trkPending = []; pend.forEach(onFix);
  requestDraw();
  showSharedOnArrival();
  if (typeof wxInit === 'function') wxInit();
}
