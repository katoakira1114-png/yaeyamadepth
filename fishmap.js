'use strict';
// 魚マップ: where fish were caught (fishing reports) or seen (dive / snorkel logs), from data/fish.json.
// The data is built from public reports by the 八重山魚マップ project and refreshed weekly.
// Shares app.js / extras.js top-level bindings (META, view, ll2g, g2s, requestDraw, esc, toast, goTo, ...).
// app.js calls drawFish() while drawing and fishHit() on a tap.

const FISH_REMOTE = /github\.io$/.test(location.hostname) ? '' : 'https://katoakira1114-png.github.io/yaeyamadepth/';
const FISH_ALIAS = {"タマン":"ハマフエフキ","ハマフエフキダイ":"ハマフエフキ","ガーラ":"ロウニンアジ類","GT":"ロウニンアジ","アカジン":"スジアラ","クルバニーアカジン":"コクハンアラ","アーラミーバイ":"ヤイトハタ","ムネアカ":"ムネアカクチビ","マクブ":"シロクラベラ","クブシミ":"コブシメ","カーエー":"ゴマアイゴ","グルクン":"タカサゴ","アカナー":"バラフエダイ","オーマチ":"アオチビキ","ミミジャー":"ヒメフエダイ","イナクー":"ナミフエダイ","マングローブジャック":"ゴマフエダイ","カメ":"ウミガメ","アオウミガメ":"ウミガメ","ホワイトチップシャーク":"ネムリブカ","トカキン":"イソマグロ","ナポレオンフィッシュ":"メガネモチノウオ","ナポレオン":"メガネモチノウオ","ビタロー":"ヨスジフエダイ","ガーデンイール":"チンアナゴ"};
const fishGroup = sp => FISH_ALIAS[sp] || sp;
let FISH = null, fishOn = false, fishSp = '', fishKind = '', fishPts = [];

async function fishLoad() {
  if (FISH) return FISH;
  const tries = [];
  if (FISH_REMOTE && navigator.onLine !== false) tries.push(() => fetch(FISH_REMOTE + 'data/fish.json', {cache: 'no-cache'}));
  tries.push(() => fetch('data/fish.json', {cache: 'no-cache'}), () => fetch('data/fish.json'));
  for (const t of tries) {
    try { const r = await t(); if (r.ok) { FISH = await r.json(); if (FISH_REMOTE) try { (await caches.open(DATA_CACHE)).put('data/fish.json', new Response(JSON.stringify(FISH))); } catch (e) {} break; } } catch (e) {}
  }
  if (!FISH) try { const r = await caches.match('data/fish.json', {ignoreSearch: true}); if (r) FISH = await r.json(); } catch (e) {}
  return FISH;
}
const fishPass = (r, ignoreSp) => (ignoreSp || !fishSp || fishGroup(r.species) === fishSp) && (!fishKind || r.kind === fishKind);
function fishInMap(gx, gy) { return gx > -2000 && gy > -2000 && gx < META.nx * META.st + 2000 && gy < META.ny * META.st + 2000; }

// places on the map: one point per spot (pin) or per area (dashed circle) with the records there
function fishPlaces() {
  const by = new Map();
  for (const r of FISH.records) {
    if (!fishPass(r)) continue;
    const k = r.spot ? 's:' + r.spot : 'a:' + r.area;
    if (!by.has(k)) {
      const o = r.spot ? FISH.spots[r.spot] : FISH.areas[r.area], [gx, gy] = ll2g(o.lat, o.lng);
      if (!fishInMap(gx, gy)) { by.set(k, null); continue; }
      by.set(k, {k, name: o.name, gx, gy, rad: r.spot ? 0 : o.radius_km * 1000, recs: []});
    }
    const p = by.get(k); if (p) p.recs.push(r);
  }
  return [...by.values()].filter(Boolean);
}
function drawFish() {
  if (!fishOn || !FISH) return;
  fishPts = fishPlaces();
  ctx.save();
  for (const p of fishPts) if (p.rad) {
    const [sx, sy] = g2s(p.gx, p.gy), r = p.rad * view.s;
    ctx.setLineDash([6 * dpr, 6 * dpr]); ctx.strokeStyle = 'rgba(255,200,120,.75)'; ctx.fillStyle = 'rgba(255,200,120,.07)'; ctx.lineWidth = 1.5 * dpr;
    ctx.beginPath(); ctx.arc(sx, sy, r, 0, 7); ctx.fill(); ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = `700 ${13 * dpr}px sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.lineWidth = 3 * dpr; ctx.strokeStyle = 'rgba(0,0,0,.6)'; ctx.strokeText(p.recs.length, sx, sy); ctx.fillStyle = '#ffd59a'; ctx.fillText(p.recs.length, sx, sy);
  }
  for (const p of fishPts) if (!p.rad) {
    const [sx, sy] = g2s(p.gx, p.gy), dive = p.recs.every(r => r.kind === 'sighting'), r = Math.min(5 + Math.sqrt(p.recs.length) * 1.8, 13) * dpr;
    ctx.fillStyle = dive ? '#9b7bff' : '#ff9d2e'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2 * dpr;
    ctx.beginPath(); ctx.arc(sx, sy, r, 0, 7); ctx.fill(); ctx.stroke();
    if (view.s * META.st >= 1.2) {
      ctx.font = `600 ${11 * dpr}px sans-serif`; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
      const t = p.name.replace(/（.*$/, '');
      ctx.lineWidth = 3 * dpr; ctx.strokeStyle = 'rgba(0,0,0,.6)'; ctx.strokeText(t, sx + r + 4 * dpr, sy); ctx.fillStyle = '#fff'; ctx.fillText(t, sx + r + 4 * dpr, sy);
    }
  }
  ctx.restore();
}
function fishHit(sx, sy) {
  if (!fishOn || !FISH) return false;
  let best = null, bd = 22 * dpr;
  for (const p of fishPts) if (!p.rad) { const [x, y] = g2s(p.gx, p.gy), d = Math.hypot(x - sx, y - sy); if (d < bd) { bd = d; best = p; } }
  if (!best) for (const p of fishPts) if (p.rad) { const [x, y] = g2s(p.gx, p.gy), d = Math.hypot(x - sx, y - sy); if (d < 18 * dpr) { best = p; break; } }
  if (!best) return false;
  fishShowPlace(best); return true;
}

// ---------- sheet ----------
const fishSafe = u => typeof u === 'string' && u.startsWith('https://') ? u : null;
function fishCard(r) {
  const ph = fishSafe(r.photo), u = fishSafe(r.url), g = fishGroup(r.species);
  const kind = r.kind === 'sighting' ? `<span class="fb fb-s">${r.date ? '目撃' : '定番'}</span>` : '<span class="fb fb-c">釣果</span>';
  return `<div class="fc"><div class="fc1"><b>${esc(r.species)}</b>${g !== r.species ? ` <small>${esc(g)}</small>` : ''}<small class="fd">${r.date ? esc(r.date) : '日付なし'}</small></div>
    <div>${kind}${r.shallow ? '<span class="fb fb-sh">浅場</span>' : ''}${r.size ? ` <span class="fsz">${esc(r.size)}</span>` : ''}</div>
    ${r.note ? `<div class="fn">${esc(r.note)}</div>` : ''}${r.bg ? `<div class="fn fbg">写真の背景：${esc(r.bg)}</div>` : ''}
    <div class="fl">${ph ? `<a href="${esc(ph)}" target="_blank" rel="noopener">写真</a>` : ''}${u ? `<a href="${esc(u)}" target="_blank" rel="noopener">出典：${esc(r.source)}</a>` : esc(r.source)}</div></div>`;
}
function fishChips(recs) {
  const c = {}; recs.forEach(r => { const g = fishGroup(r.species); c[g] = (c[g] || 0) + 1; });
  return Object.entries(c).sort((a, b) => b[1] - a[1]).map(([g, n]) => `<button class="fchip" data-fsp="${esc(g)}">${esc(g)} <small>${n}</small></button>`).join('');
}
function fishShowPlace(p) {
  const recs = [...p.recs].sort((a, b) => (b.date || '0').localeCompare(a.date || '0'));
  $('fishbody').innerHTML = `<h3>${esc(p.name)}（${recs.length}件）</h3>${p.rad ? '<p><small>場所が細かくわからない記録をまとめた円です。</small></p>' : '<p><small>だいたいの位置です（地名・ポイント名から）。</small></p>'}
    <div class="fchips">${fishChips(recs)}</div>${recs.slice(0, 80).map(fishCard).join('')}${recs.length > 80 ? `<p><small>ほか${recs.length - 80}件</small></p>` : ''}`;
  $('fishback').hidden = false; $('fishlist').hidden = true; $('fish').hidden = false; $('fishbody').scrollTop = 0;
}
function fishRenderList() {
  const q = $('fishq').value.trim(), by = {};
  for (const r of FISH.records) {
    if (!fishPass(r, true)) continue;
    const o = r.spot ? FISH.spots[r.spot] : FISH.areas[r.area], [gx, gy] = ll2g(o.lat, o.lng);
    if (!fishInMap(gx, gy)) continue;
    const g = fishGroup(r.species), e = by[g] || (by[g] = {c: 0, s: 0, names: new Set(), last: ''});
    r.kind === 'catch' ? e.c++ : e.s++; e.names.add(r.species); if (r.date > e.last) e.last = r.date;
  }
  let rows = Object.entries(by);
  if (q) rows = rows.filter(([g, e]) => g.includes(q) || [...e.names].some(n => n.includes(q)));
  rows.sort((a, b) => (b[1].c + b[1].s) - (a[1].c + a[1].s));
  $('fishlist').innerHTML = (fishSp ? `<p>表示中：<b>${esc(fishSp)}</b> <button id="fishall">すべての魚に戻す</button></p>` : '') +
    `<p><small>${rows.length}種（数字は 釣果／目撃）。名前を押すと、その魚の場所だけを地図に出します。</small></p>` +
    rows.map(([g, e]) => `<button class="frow${g === fishSp ? ' on' : ''}" data-fsp="${esc(g)}"><span>${esc(g)}${[...e.names].filter(n => n !== g).length ? ` <small>${esc([...e.names].filter(n => n !== g).join('・'))}</small>` : ''}</span><small>${e.c}／${e.s}${e.last ? ' ・' + esc(e.last) : ''}</small></button>`).join('');
  const all = $('fishall'); if (all) all.onclick = () => fishSetSp('');
}
function fishSetSp(g) {
  fishSp = g; fishOn = true; $('bFish').classList.add('on');
  fishRenderList(); requestDraw();
  if (g) {
    const pts = fishPlaces(); $('fish').hidden = true;
    if (pts.length) {
      const xs = pts.map(p => p.gx), ys = pts.map(p => p.gy), cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      const w = Math.max(...xs) - Math.min(...xs) + 4000, h = Math.max(...ys) - Math.min(...ys) + 4000;
      setFollow(false); view.cx = cx; view.cy = cy; view.s = Math.min(VW / w, VH / h, 0.3 * dpr); requestDraw();
    }
    toast(`${g}：${pts.reduce((n, p) => n + p.recs.length, 0)}件の場所を表示しています`);
  }
}
async function openFish() {
  $('fish').hidden = false; $('fishback').hidden = true; $('fishlist').hidden = false;
  if (!(await fishLoad())) { $('fishbody').innerHTML = '<p>魚のデータを読み込めませんでした。電波のある所でもう一度開いてください。</p>'; return; }
  $('fishbody').innerHTML = `<p><small>釣り情報サイト・ブログ・SNS・ダイビングログから集めた記録です（${esc(FISH.updated)} 更新、毎週月曜に追加）。場所は地名やポイント名からの目安で、正確な釣り座ではありません。</small></p>`;
  fishRenderList();
}
$('bFish').onclick = async () => {
  if (!fishOn) { if (!(await fishLoad())) { toast('魚のデータを読み込めませんでした'); return; } fishOn = true; $('bFish').classList.add('on'); requestDraw(); toast('魚マップを表示しました。もう一度押すと一覧'); return; }
  openFish();
};
$('fishq').addEventListener('input', () => FISH && fishRenderList());
$('fishkind').onchange = () => { fishKind = $('fishkind').value; if (FISH) fishRenderList(); requestDraw(); };
$('fish').addEventListener('click', e => {
  const b = e.target.closest('[data-fsp]'); if (b) { fishSetSp(b.dataset.fsp); return; }
});
$('fishback').onclick = () => { $('fishback').hidden = true; $('fishlist').hidden = false; openFish(); };
$('fishoff').onclick = () => { fishOn = false; fishSp = ''; $('bFish').classList.remove('on'); $('fish').hidden = true; requestDraw(); };
$('fishclose').onclick = () => { $('fish').hidden = true; };
