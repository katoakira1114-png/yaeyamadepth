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
let fishCat = '', fishFam = '', fishHome = null, fishNav = 'top';
const fishTx = sp => (FISH && FISH.taxa && FISH.taxa[sp]) || ['その他・分類未確定', '分類未確定'];
// a record is shown when it matches the chosen species (or group / family) and kind
const fishPass = (r, ignoreSp) => {
  if (fishKind && r.kind !== fishKind) return false;
  if (ignoreSp) return true;
  if (fishSp) return fishGroup(r.species) === fishSp;
  const t = fishTx(r.species);
  return (!fishCat || t[0] === fishCat) && (!fishFam || t[1] === fishFam);
};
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
function fishSaveHome() {
  if (!fishHome) fishHome = {cx: view.cx, cy: view.cy, s: view.s};
  $('fishhome').hidden = false;
}
function fishGoHome() {
  if (fishHome) { setFollow(false); view.cx = fishHome.cx; view.cy = fishHome.cy; view.s = fishHome.s; }
  fishHome = null; $('fishhome').hidden = true; requestDraw();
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
    // records with a photo but only an area: one big pin meaning "somewhere in this circle"
    const nph = p.recs.filter(x => x.photo).length;
    if (nph) {
      const R = 13 * dpr, hx = sx, hy = sy - 12 * dpr - R * 1.9;
      ctx.fillStyle = p.recs.every(x => x.kind === 'sighting') ? '#9b7bff' : '#ff9d2e'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2.5 * dpr;
      ctx.beginPath(); ctx.moveTo(sx, sy - 10 * dpr);
      ctx.bezierCurveTo(hx - R * 1.3, hy + R * 0.9, hx - R * 1.05, hy - R * 0.4, hx - R, hy);
      ctx.arc(hx, hy, R, Math.PI, 0); ctx.bezierCurveTo(hx + R * 1.05, hy - R * 0.4, hx + R * 1.3, hy + R * 0.9, sx, sy - 10 * dpr);
      ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#fff'; ctx.font = `700 ${12 * dpr}px sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(nph, hx, hy);
      if (r > 70 * dpr) {
        ctx.font = `600 ${11 * dpr}px sans-serif`; const t = 'このエリアのどこか（写真' + nph + '件）';
        ctx.lineWidth = 3 * dpr; ctx.strokeStyle = 'rgba(0,0,0,.6)'; ctx.strokeText(t, hx, hy - R - 9 * dpr); ctx.fillStyle = '#fff'; ctx.fillText(t, hx, hy - R - 9 * dpr);
      }
      p.pin = [hx, hy];
    } else p.pin = null;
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
  if (!best) for (const p of fishPts) if (p.rad) {
    const [x, y] = g2s(p.gx, p.gy);
    if (Math.hypot(x - sx, y - sy) < 20 * dpr || (p.pin && Math.hypot(p.pin[0] - sx, p.pin[1] - sy) < 24 * dpr)) { best = p; break; }
  }
  if (!best) return false;
  fishShowPlace(best); return true;
}

// ---------- sheet ----------
const fishSafe = u => typeof u === 'string' && u.startsWith('https://') ? u : null;
function fishCard(r) {
  const ph = fishSafe(r.photo), u = fishSafe(r.url), g = fishGroup(r.species), t = fishTx(r.species);
  const kind = r.kind === 'sighting' ? `<span class="fb fb-s">${r.date ? '目撃' : '定番'}</span>` : '<span class="fb fb-c">釣果</span>';
  return `<div class="fc"><div class="fc1"><b>${esc(r.species)}</b>${g !== r.species ? ` <small>${esc(g)}</small>` : ''} <small>${esc(t[1])}</small><small class="fd">${r.date ? esc(r.date) : '日付なし'}</small></div>
    <div>${kind}${r.shallow ? '<span class="fb fb-sh">浅場</span>' : ''}${r.size ? ` <span class="fsz">${esc(r.size)}</span>` : ''}</div>
    ${r.note ? `<div class="fn">${esc(r.note)}</div>` : ''}${r.bg ? `<div class="fn fbg">写真の背景：${esc(r.bg)}</div>` : ''}
    <div class="fl">${ph ? `<a href="${esc(ph)}" target="_blank" rel="noopener">写真を見る</a>` : ''}${u ? `<a href="${esc(u)}" target="_blank" rel="noopener">元の投稿を開く</a>` : ''}</div>
    <details class="fsrc"><summary>どうやって取ってきたか</summary>
      <div>出どころ：${esc(r.source)}（${esc(r.src_kind || '')}・${esc(r.hand || '')}情報）</div>
      <div>集め方：${esc(r.via || '')}</div><div>場所の決め方：${esc(r.loc || '')}</div>
      <div>${ph ? '写真あり' : '写真なし'}。場所は元の投稿の写真の背景で確かめてください。</div></details></div>`;
}
function fishChips(recs) {
  const c = {}; recs.forEach(r => { const g = fishGroup(r.species); c[g] = (c[g] || 0) + 1; });
  return Object.entries(c).sort((a, b) => b[1] - a[1]).map(([g, n]) => `<button class="fchip" data-fsp="${esc(g)}">${esc(g)} <small>${n}</small></button>`).join('');
}
function fishShowPlace(p) {
  // photo records first: they are the ones the user can place from the background
  const recs = [...p.recs].sort((a, b) => (!!b.photo - !!a.photo) || (b.date || '0').localeCompare(a.date || '0'));
  const nph = recs.filter(r => r.photo).length;
  $('fishbody').innerHTML = `<h3>${esc(p.name)}（${recs.length}件${nph ? `・写真${nph}件` : ''}）</h3>${p.rad ? '<p><small>この円の中のどこか、としか書かれていない記録です。写真の背景から場所を判断してください。</small></p>' : '<p><small>だいたいの位置です（地名・ポイント名から）。</small></p>'}
    <div class="fchips">${fishChips(recs)}</div>${recs.slice(0, 80).map(fishCard).join('')}${recs.length > 80 ? `<p><small>ほか${recs.length - 80}件</small></p>` : ''}`;
  $('fishback').hidden = false; $('fishlist').hidden = true; $('fishtools').hidden = true;
  $('fish').classList.add('half'); $('fish').hidden = false; $('fishbody').parentNode.scrollTop = 0;
}

// grouped list: 大分類 → 科 → 種. A search shows matching species directly.
function fishStats() {
  const by = {};
  for (const r of FISH.records) {
    if (!fishPass(r, true)) continue;
    const o = r.spot ? FISH.spots[r.spot] : FISH.areas[r.area], [gx, gy] = ll2g(o.lat, o.lng);
    if (!fishInMap(gx, gy)) continue;
    const g = fishGroup(r.species), e = by[g] || (by[g] = {c: 0, s: 0, names: new Set(), last: '', tx: fishTx(g in FISH.taxa ? g : r.species)});
    r.kind === 'catch' ? e.c++ : e.s++; e.names.add(r.species); if (r.date > e.last) e.last = r.date;
  }
  return by;
}
function fishSpRows(rows) {
  rows.sort((a, b) => (b[1].c + b[1].s) - (a[1].c + a[1].s));
  return rows.map(([g, e]) => { const al = [...e.names].filter(n => n !== g);
    return `<button class="frow${g === fishSp ? ' on' : ''}" data-fsp="${esc(g)}"><span>${esc(g)}${al.length ? ` <small>${esc(al.join('・'))}</small>` : ''}</span><small>${e.c}／${e.s}${e.last ? ' ・' + esc(e.last) : ''}</small></button>`; }).join('');
}
function fishGroupRows(groups, attr, cur) {
  return Object.entries(groups).sort((a, b) => b[1].n - a[1].n).map(([k, e]) =>
    `<button class="frow fgrp${k === cur ? ' on' : ''}" data-${attr}="${esc(k)}"><span>${esc(k)} <small>${e.sp.size}種</small></span><small>${e.c}／${e.s} ›</small></button>`).join('');
}
function fishRenderList() {
  const q = $('fishq').value.trim(), by = fishStats();
  let rows = Object.entries(by), html = '';
  const crumb = [`<button class="fcr" data-fnav="top">すべて</button>`];
  if (fishCat) crumb.push(`<button class="fcr" data-fnav="cat">${esc(fishCat)}</button>`);
  if (fishFam) crumb.push(`<span class="fcr">${esc(fishFam)}</span>`);
  if (q) {
    rows = rows.filter(([g, e]) => g.includes(q) || [...e.names].some(n => n.includes(q)));
    html = `<p><small>「${esc(q)}」に合う ${rows.length}種（数字は 釣果／目撃）</small></p>` + fishSpRows(rows);
  } else if (!fishCat) {
    const G = {}; for (const [g, e] of rows) { const k = e.tx[0], o = G[k] || (G[k] = {n: 0, c: 0, s: 0, sp: new Set()}); o.n += e.c + e.s; o.c += e.c; o.s += e.s; o.sp.add(g); }
    html = `<p><small>まず大きなくくりを選んでください（数字は 釣果／目撃）。選ぶと地図もそのくくりだけになります。</small></p>` + fishGroupRows(G, 'fcat', '');
  } else if (!fishFam) {
    const F = {}; for (const [g, e] of rows) { if (e.tx[0] !== fishCat) continue; const k = e.tx[1], o = F[k] || (F[k] = {n: 0, c: 0, s: 0, sp: new Set()}); o.n += e.c + e.s; o.c += e.c; o.s += e.s; o.sp.add(g); }
    html = `<div class="fcrumb">${crumb.join('<i>›</i>')}</div><p><small>科・なかまを選んでください。</small></p>` + fishGroupRows(F, 'ffam', '');
  } else {
    html = `<div class="fcrumb">${crumb.join('<i>›</i>')}</div><p><small>魚・生き物を押すと、その場所だけを地図に出します。</small></p>` + fishSpRows(rows.filter(([, e]) => e.tx[0] === fishCat && e.tx[1] === fishFam));
  }
  if (fishSp) html = `<p>表示中：<b>${esc(fishSp)}</b> <button data-fnav="clearsp">くくりの表示に戻す</button></p>` + html;
  $('fishlist').innerHTML = html;
}
function fishSetGroup(cat, fam) {
  fishCat = cat; fishFam = fam; fishSp = ''; fishOn = true; $('bFish').classList.add('on');
  fishRenderList(); requestDraw();
}
function fishSetSp(g) {
  fishSp = g; fishOn = true; $('bFish').classList.add('on');
  fishRenderList(); requestDraw();
  if (g) {
    const pts = fishPlaces(); $('fish').hidden = true;
    if (pts.length) {
      fishSaveHome();
      const xs = pts.map(p => p.gx), ys = pts.map(p => p.gy), cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      const w = Math.max(...xs) - Math.min(...xs) + 4000, h = Math.max(...ys) - Math.min(...ys) + 4000;
      setFollow(false); view.cx = cx; view.cy = cy; view.s = Math.min(VW / w, VH / h, 0.3 * dpr); requestDraw();
    }
    toast(`${g}：${pts.reduce((n, p) => n + p.recs.length, 0)}件の場所。右上の「全体図に戻る」で元の表示へ`);
  }
}
function fishShowList() {
  $('fish').classList.remove('half'); $('fishback').hidden = true; $('fishlist').hidden = false; $('fishtools').hidden = false;
  $('fishbody').innerHTML = `<p><small>釣り情報サイト・ブログ・SNS・ダイビングログから集めた記録です（${esc(FISH.updated)} 更新、毎週月曜に追加）。場所は地名やポイント名からの目安で、正確な釣り座ではありません。各記録の「どうやって取ってきたか」から元の投稿を開けます。</small></p>`;
  fishRenderList(); $('fish').hidden = false;
}
async function openFish() {
  $('fish').classList.remove('half'); $('fish').hidden = false; $('fishback').hidden = true; $('fishlist').hidden = false;
  if (!(await fishLoad())) { $('fishbody').innerHTML = '<p>魚のデータを読み込めませんでした。電波のある所でもう一度開いてください。</p>'; return; }
  fishShowList();
}
$('bFish').onclick = async () => {
  if (!fishOn) { if (!(await fishLoad())) { toast('魚のデータを読み込めませんでした'); return; } fishOn = true; $('bFish').classList.add('on'); requestDraw(); toast('魚マップを表示しました。もう一度押すと一覧'); return; }
  openFish();
};
$('fishq').addEventListener('input', () => FISH && fishRenderList());
$('fishkind').onchange = () => { fishKind = $('fishkind').value; if (FISH) fishRenderList(); requestDraw(); };
$('fish').addEventListener('click', e => {
  if (e.target === $('fish')) { $('fish').hidden = true; return; }   // tap outside the card (half sheet: the map)
  const b = e.target.closest('[data-fsp],[data-fcat],[data-ffam],[data-fnav]'); if (!b) return;
  if (b.dataset.fsp) fishSetSp(b.dataset.fsp);
  else if (b.dataset.fcat) fishSetGroup(b.dataset.fcat, '');
  else if (b.dataset.ffam) fishSetGroup(fishCat, b.dataset.ffam);
  else if (b.dataset.fnav === 'top') fishSetGroup('', '');
  else if (b.dataset.fnav === 'cat') fishSetGroup(fishCat, '');
  else if (b.dataset.fnav === 'clearsp') { fishSetSp(''); fishGoHome(); }
});
$('fishback').onclick = () => fishShowList();
$('fishhome').onclick = () => fishGoHome();
$('fishoff').onclick = () => { fishOn = false; fishSp = ''; fishCat = ''; fishFam = ''; $('bFish').classList.remove('on'); $('fish').hidden = true; fishGoHome(); };
$('fishclose').onclick = () => { $('fish').hidden = true; };
