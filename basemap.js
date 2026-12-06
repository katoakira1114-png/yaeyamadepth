'use strict';
// 背景の地図: 国土地理院の地理院タイル（航空写真 / 標準地図）を水深の色の下に敷く。
// タイルはWebメルカトルなので、1枚ずつ四隅をアプリの格子（UTM 51N）に写し、そのアフィン変換で描く
// （1枚 ≤ 数百m なので、ゆがみは1画素未満）。見たタイルは端末に保存し、圏外では保存分と同梱の陸の写真（2.5m / 0.7m）を使う。
// 地理院タイルは申請不要・出典明示で使える（出典: 国土地理院）。

const BGL = {
  1: {name: '航空写真', url: 'https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg', maxZ: 18, minZ: 2, kb: 18},
  2: {name: '地図', url: 'https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png', maxZ: 18, minZ: 5, kb: 14},
};
const BG_AUTO = 'gsi-tiles', BG_SAVED = 'gsi-saved', BG_AUTO_MAX = 3000; // tiles seen while online / tiles the user saved for offline
const bgMem = new Map(); // key -> {state, bmp, used, fail}
let bgInflight = 0, bgSeen = 0;
const bgStat = {ok: 0, fail: 0, err: ''}; // shown in the sheet, to tell what went wrong on a phone
const bgQueue = [];

// ---------- Web Mercator ----------
const mlon2x = (lon, z) => (lon + 180) / 360 * 2 ** z;
const mlat2y = (lat, z) => { const p = lat * Math.PI / 180; return (1 - Math.log(Math.tan(p) + 1 / Math.cos(p)) / Math.PI) / 2 * 2 ** z; };
const mx2lon = (x, z) => x / 2 ** z * 360 - 180;
const my2lat = (y, z) => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / 2 ** z))) * 180 / Math.PI;
const bgURL = (L, z, x, y) => L.url.replace('{z}', z).replace('{x}', x).replace('{y}', y);

function bgZoom(L) { // tile pixel no larger than ~1.5 device pixels
  const [lat] = g2ll(view.cx, view.cy), mpp = 156543.034 * Math.cos(lat * Math.PI / 180);
  return Math.max(L.minZ, Math.min(L.maxZ, Math.ceil(Math.log2(mpp * view.s / Math.max(1, dpr / 1.5)))));
}
function bgRange(z, gx0, gy0, gx1, gy1) { // tile index range covering a grid rectangle
  const ll = [[gx0, gy0], [gx1, gy0], [gx0, gy1], [gx1, gy1]].map(([x, y]) => g2ll(x, y));
  const lats = ll.map(p => p[0]), lons = ll.map(p => p[1]);
  return [Math.floor(mlon2x(Math.min(...lons), z)), Math.floor(mlat2y(Math.max(...lats), z)), Math.floor(mlon2x(Math.max(...lons), z)), Math.floor(mlat2y(Math.min(...lats), z))];
}

// ---------- loading (memory -> saved -> network) ----------
async function bgFetchBlob(url) {
  if ('caches' in window) try { const hit = await caches.match(url, {cacheName: BG_SAVED}) || await caches.match(url, {cacheName: BG_AUTO}); if (hit) return hit.blob(); } catch (e) { /* no cache: go to the network */ }
  const r = await fetch(url, {mode: 'cors'});
  if (r.status === 404) { const e = new Error('404'); e.missing = true; throw e; }
  if (!r.ok) throw new Error(r.status);
  const blob = await r.blob();
  if ('caches' in window) try { const c = await caches.open(BG_AUTO); await c.put(url, new Response(blob, {headers: {'Content-Type': blob.type}})); if (++bgSeen % 200 === 0) bgTrim(c); } catch (e) {}
  return blob;
}
async function bgTrim(c) { const k = await c.keys(); for (const r of k.slice(0, Math.max(0, k.length - BG_AUTO_MAX))) await c.delete(r); }
function bgWant(key, url, prio) {
  let t = bgMem.get(key);
  if (!t) { t = {state: 'new'}; bgMem.set(key, t); }
  t.used = performance.now();
  if (t.state === 'new' || (t.state === 'fail' && performance.now() - t.fail > 20000)) { t.state = 'queued'; bgQueue.push([prio, key, url]); bgPump(); }
  return t;
}
function bgPump() {
  bgQueue.sort((a, b) => a[0] - b[0]);
  while (bgInflight < 6 && bgQueue.length) {
    const [, key, url] = bgQueue.shift(), t = bgMem.get(key);
    if (!t || t.state !== 'queued') continue;
    bgInflight++; t.state = 'loading';
    bgFetchBlob(url).then(b => createImageBitmap(b)).catch(e => { if (e && e.missing) throw e; bgStat.err = String(e && e.message || e).slice(0, 80); return bgImg(url); })
      .then(bmp => { t.bmp = bmp; t.state = 'ok'; bgStat.ok++; requestDraw(); })
      .catch(e => { if (e && e.missing) t.state = 'none'; else { t.state = 'fail'; t.fail = performance.now(); bgStat.fail++; } })
      .finally(() => { bgInflight--; bgPump(); bgEvict(); });
  }
}
function bgImg(url) { // fallback when fetch / the cache is refused (e.g. inside the Android app): a plain image, not saved
  return new Promise((ok, ng) => { const im = new Image(); im.crossOrigin = 'anonymous'; im.onload = () => ok(im); im.onerror = () => ng(new Error('img')); im.src = url; });
}
function bgEvict() {
  const ok = [...bgMem.entries()].filter(([, t]) => t.state === 'ok');
  if (ok.length <= 260) return;
  ok.sort((a, b) => a[1].used - b[1].used);
  for (const [k, t] of ok.slice(0, ok.length - 260)) { try { t.bmp.close(); } catch (e) {} bgMem.delete(k); }
}
function bgDropQueue() { for (const [, key] of bgQueue) { const t = bgMem.get(key); if (t && t.state === 'queued') t.state = 'new'; } bgQueue.length = 0; }

// ---------- offline land photo shipped with the app (GSI photo already re-projected to the app grid: 2.5 m/px + 0.7 m/px in towns) ----------
const OPH = {GX0: 67340, GY0: 5940, lo: {res: 2.5}, hi: {res: 0.7}};
let ophIdx = null, ophLoading = false;
const ophBmp = new Map();
async function ophLoad() {
  if (ophIdx || ophLoading) return; ophLoading = true;
  try {
    ophIdx = JSON.parse(await (await getData('data/v3/photo/idx.json')).text());
    try { const n = JSON.parse(await (await getData('data/v3/n/photo_idx.json')).text()); ophIdx.lo = [...ophIdx.lo, ...n.lo]; } catch (e) { /* no north strip */ }
    requestDraw();
  } catch (e) { ophIdx = {lo: [], hi: []}; }
}
function ophEvict() { // 1024² photos are ~4 MB each in memory: keep the 24 used last
  const ok = [...ophBmp.entries()].filter(([, e]) => e.bmp);
  if (ok.length <= 24) return;
  ok.sort((a, b) => a[1].used - b[1].used);
  for (const [k, e] of ok.slice(0, ok.length - 24)) { try { e.bmp.close(); } catch (er) {} ophBmp.delete(k); }
}
function ophDraw(gx0, gy0, gx1, gy1) {
  if (!ophIdx) { ophLoad(); return; }
  if ((gx1 - gx0) > 30000) return; // island-wide view: the GSI tiles are enough, skip the heavy offline photos
  ophEvict();
  for (const kind of view.s * 0.7 > 0.35 ? ['lo', 'hi'] : ['lo']) {
    const span = 1024 * OPH[kind].res;
    for (const [i, j] of ophIdx[kind] || []) {
      const tx = OPH.GX0 + i * span, ty = OPH.GY0 + j * span;
      if (tx > gx1 || tx + span < gx0 || ty > gy1 || ty + span < gy0) continue;
      const k = kind + '_' + i + '_' + j;
      let e = ophBmp.get(k);
      if (!e) {
        e = {bmp: null}; ophBmp.set(k, e);
        getData('data/v3/' + (j < 0 ? 'n/' : '') + 'photo/' + k + '.webp').then(b => createImageBitmap(b)).then(b => { e.bmp = b; requestDraw(); }).catch(() => {});
      }
      e.used = performance.now();
      if (!e.bmp) continue;
      const [x, y] = g2s(tx, ty); ctx.imageSmoothingEnabled = true;
      ctx.drawImage(e.bmp, x, y, span * view.s, span * view.s);
    }
  }
}

// ---------- drawing ----------
function bgTileXform(z, x, y) { // screen positions of the tile's NW, NE, SW corners
  const n = my2lat(y, z), s = my2lat(y + 1, z), w = mx2lon(x, z), e = mx2lon(x + 1, z);
  return [g2s(...ll2g(n, w)), g2s(...ll2g(n, e)), g2s(...ll2g(s, w))];
}
function drawBasemap(gx0, gy0, gx1, gy1) {
  const L = BGL[BGM.mode]; if (!L) return;
  if (BGM.mode === 1) ophDraw(gx0, gy0, gx1, gy1);
  let z = bgZoom(L), r = bgRange(z, gx0, gy0, gx1, gy1);
  while (z > L.minZ && (r[2] - r[0] + 1) * (r[3] - r[1] + 1) > 120) { z--; r = bgRange(z, gx0, gy0, gx1, gy1); }
  const [cx, cy] = [(r[0] + r[2] + 1) / 2, (r[1] + r[3] + 1) / 2], keep = new Set();
  bgDropQueue();
  ctx.save(); ctx.imageSmoothingEnabled = true;
  for (let y = r[1]; y <= r[3]; y++) for (let x = r[0]; x <= r[2]; x++) {
    const key = BGM.mode + '/' + z + '/' + x + '/' + y; keep.add(key);
    const t = bgWant(key, bgURL(L, z, x, y), Math.hypot(x + .5 - cx, y + .5 - cy));
    let src = t.state === 'ok' ? [t.bmp, 0, 0, 256] : null;
    for (let k = 1; !src && k <= 5 && z - k >= L.minZ; k++) { // a coarser tile we already have, until this one arrives
      const p = bgMem.get(BGM.mode + '/' + (z - k) + '/' + (x >> k) + '/' + (y >> k));
      if (p && p.state === 'ok') { const sub = 256 / 2 ** k; src = [p.bmp, (x - ((x >> k) << k)) * sub, (y - ((y >> k) << k)) * sub, sub]; p.used = performance.now(); }
    }
    if (!src) continue;
    const [P0, P1, P2] = bgTileXform(z, x, y), [b, sx, sy, sw] = src, f = 1 / 256;
    ctx.setTransform((P1[0] - P0[0]) * f, (P1[1] - P0[1]) * f, (P2[0] - P0[0]) * f, (P2[1] - P0[1]) * f, P0[0], P0[1]);
    ctx.drawImage(b, sx, sy, sw, sw, -0.6, -0.6, 257.2, 257.2); // a little overlap hides the seams
  }
  ctx.restore();
}

// ---------- saving the visible area for offline use ----------
function bgPlan() { // tiles for the visible area, from the current zoom up to the finest zoom that keeps it under ~2500 tiles
  const L = BGL[BGM.mode]; if (!L || !META) return null;
  const [gx0, gy0] = s2g(0, 0), [gx1, gy1] = s2g(VW, VH), z0 = Math.max(L.minZ, bgZoom(L) - 1), list = [];
  let zTop = z0;
  for (let z = z0; z <= L.maxZ; z++) {
    const r = bgRange(z, gx0, gy0, gx1, gy1), n = (r[2] - r[0] + 1) * (r[3] - r[1] + 1);
    if (list.length + n > 2500 && z > z0) break;
    for (let y = r[1]; y <= r[3]; y++) for (let x = r[0]; x <= r[2]; x++) list.push(bgURL(L, z, x, y));
    zTop = z;
  }
  return {list, zTop, full: zTop >= L.maxZ, mb: list.length * L.kb / 1024};
}
let bgSaving = false;
async function bgSaveArea() {
  if (bgSaving) return; const P = bgPlan(); if (!P) return;
  bgSaving = true; const c = await caches.open(BG_SAVED), work = P.list.slice(); let done = 0, failed = 0;
  const msg = () => { $('bgmsg').textContent = `保存中 ${done} / ${P.list.length} 枚` + (failed ? `（失敗 ${failed}）` : ''); };
  async function worker() {
    while (work.length) {
      const u = work.shift();
      try {
        if (!(await c.match(u))) {
          const a = await caches.match(u, {cacheName: BG_AUTO});
          const r = a || await fetch(u, {mode: 'cors'});
          if (r.ok) await c.put(u, r); else if (r.status !== 404) failed++;
        }
      } catch (e) { failed++; }
      done++; if (done % 10 === 0 || !work.length) msg();
    }
  }
  msg(); await Promise.all([1, 2, 3, 4, 5, 6].map(worker));
  bgSaving = false;
  $('bgmsg').textContent = failed ? `${failed} 枚を保存できませんでした。電波の良い所でもう一度押してください。` : `保存しました（${P.list.length} 枚）。この範囲は圏外でも見られます。`;
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  bgSheetStat();
}
async function bgSheetStat() {
  const P = bgPlan();
  $('bgplan').textContent = P ? `表示中の範囲: 約${P.list.length}枚・約${Math.max(1, Math.round(P.mb))}MB` + (P.full ? '（いちばん細かい所まで）' : '（もう少し拡大すると、細かい所まで保存できます）') : '背景を選ぶと、表示中の範囲を保存できます。';
  $('bBgSave').disabled = !P || bgSaving;
  let n = 0; try { n = (await (await caches.open(BG_SAVED)).keys()).length; } catch (e) {}
  $('bgsaved').textContent = (n ? `保存済み ${n} 枚。` : '') + `読み込み 成功${bgStat.ok}・失敗${bgStat.fail}` + (bgStat.err ? `（${bgStat.err}）` : '');
}

// ---------- UI ----------
function bgApply(mode) {
  const was = BGM.mode; BGM.mode = mode;
  if ((was > 0) !== (mode > 0)) repaintTiles(); else requestDraw();
  if (mode === 2 && was !== 2) BGM.op = 1; // map: the sea keeps its depth colours, the land shows the map
  if (mode === 1 && was !== 1) BGM.op = 0.55;
  $('bgop').value = Math.round(BGM.op * 100); $('bgopv').textContent = $('bgop').value + '%';
  $('bBg').classList.toggle('on', mode > 0);
  $('bgattr').hidden = !mode;
  document.querySelectorAll('input[name=bgm]').forEach(i => { i.checked = +i.value === mode; });
  localStorage.setItem('bgm', JSON.stringify(BGM));
  bgSheetStat();
  if (mode && was !== mode && typeof toast === 'function') { // say on screen whether the tiles arrive (to find out what blocks them on a phone)
    const s0 = {...bgStat};
    setTimeout(() => { if (BGM.mode !== mode) return; const ok = bgStat.ok - s0.ok, ng = bgStat.fail - s0.fail;
      toast(`${BGL[mode].name}: 読み込み 成功${ok}・失敗${ng}` + (bgStat.err ? `（${bgStat.err}）` : '') + (ok ? '' : '。画面を少し動かしても出なければ、この表示をスクショで送ってください')); }, 6000);
  }
}
$('bBg').onclick = () => { $('bgs').hidden = false; bgSheetStat(); };
$('bBgClose').onclick = () => { $('bgs').hidden = true; };
document.querySelectorAll('input[name=bgm]').forEach(i => { i.onchange = () => { try { bgApply(+i.value); } catch (e) { if (typeof toast === 'function') toast('背景の切り替えでエラー: ' + (e && e.message || e)); } }; });
$('bgop').oninput = () => { BGM.op = $('bgop').value / 100; $('bgopv').textContent = $('bgop').value + '%'; localStorage.setItem('bgm', JSON.stringify(BGM)); requestDraw(); };
$('bBgSave').onclick = bgSaveArea;
$('bBgDel').onclick = async () => { await caches.delete(BG_SAVED); await caches.delete(BG_AUTO); $('bgmsg').textContent = '保存した背景を消しました。'; bgSheetStat(); };
bgApply(BGM.mode);
