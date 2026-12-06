// 3D view (loaded only when the 立体 button is pressed). Terrain around a centre point:
// 10 m samples within ±1.5 km, 40 m samples out to ±6 km. The boat marker floats at sea level (0 m)
// with a line down to the seabed; track, waypoints and photos are drawn on the sea surface.
import * as THREE from './lib/three.module.min.js';
import {OrbitControls} from './lib/OrbitControls.js';

const R_IN = 1500, ST_IN = 10, R_OUT = 6000, ST_OUT = 40;
let A = null, root, renderer, scene, cam, ctl, ray = new THREE.Raycaster();
let drapes = [], L = null, opt = {drape: true, land: true, bot: 0, bld: true, port: true, lines: true, trees: true, cap: true}, capM = null, bldMesh = null, portMesh = null, lineMesh = null, riverM = null, treeM = null, brgM = null, strM = null, estM = null, furM = null;
let center = null, ve = 5, terrain = [], water, me, meLine, trackLine = null, marks = null, building = false, follow = true, needs = false;
const $ = id => document.getElementById(id);

export function open(api) {
  A = api;
  if (!root) setup();
  root.hidden = false; A.pause2d(true); onResize();
  // centre on the boat when the map is following it, otherwise on the middle of the map
  const h = A.here, M = A.META, inside = h && h.gx >= 0 && h.gy >= 0 && h.gx < M.nx * M.st && h.gy < M.ny * M.st;
  follow = !!(inside && A.follow);
  center = follow ? {gx: h.gx, gy: h.gy} : {gx: A.view.cx, gy: A.view.cy};
  cam.position.set(0, 700, 1500); ctl.target.set(0, -15 * ve, 0); ctl.update();
  rebuild();
}
function close() {
  root.hidden = true; clearTerrain(); dropExtras(); A.pause2d(false);
}

function setup() {
  const css = document.createElement('style');
  css.textContent = `#v3{position:fixed;inset:0;z-index:5;background:#0a1640}#v3[hidden]{display:none}
#v3c{position:absolute;inset:0;width:100%;height:100%;touch-action:none;display:block}
#v3top{position:absolute;top:calc(var(--st) + 8px);left:calc(var(--sl) + 8px);right:calc(var(--sr) + 8px);padding:8px 12px;font-size:13px}
#v3top .big{font-size:26px;font-weight:700}
#v3ctl{position:absolute;left:calc(var(--sl) + 8px);right:calc(var(--sr) + 8px);bottom:calc(var(--sb) + 64px);padding:8px 10px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:13px}
#v3ctl button{padding:7px 11px;font-size:13px}
#v3ctl input[type=range]{flex:1;min-width:90px}
#v3busy{position:absolute;left:50%;top:calc(var(--st) + 120px);transform:translateX(-50%);padding:6px 14px;font-size:13px}
#v3busy[hidden]{display:none}
#warn{z-index:6}`;
  document.head.appendChild(css);
  root = document.createElement('div'); root.id = 'v3'; root.hidden = true;
  root.innerHTML = `<canvas id="v3c"></canvas>
<div id="v3top" class="card"><div><span style="color:var(--mute)">現在地の水深（推定）</span> <span class="big" id="v3d">—</span></div><div id="v3tap" style="color:var(--mute)">1本指でずらすと、その先の地形を読み込みます。2本指で拡大・回転・傾き。海底をタップすると水深。</div></div>
<div id="v3ctl" class="card">
  <button id="v3back">◀ 地図に戻る</button>
  <button id="v3here">現在地を中心に</button>
  <button id="v3walk">🚶 歩いて見る(VR)</button>
  <label><input type="checkbox" id="v3water" checked> 海面</label>
  <label><input type="checkbox" id="v3dr" checked> 衛星写真を貼る(陸＋浅場)</label>
  <label>海底の色 <select id="v3bot"><option value="0">なし</option><option value="2">衛星そのまま(浅場)</option><option value="1">補正色(10m以内・推定)</option><option value="3">底質(Allen Coral Atlas)</option><option value="4">潮間帯・湿地(衛星の光スペクトル+WorldCover)</option></select></label>
  <label><input type="checkbox" id="v3bld" checked> 建物</label>
  <label><input type="checkbox" id="v3port" checked> 港の写真</label>
  <label><input type="checkbox" id="v3ln" checked> 川・池・道路</label>
  <label><input type="checkbox" id="v3tr" checked> 樹木</label>
  <label><input type="checkbox" id="v3cap" checked> 撮影した立体</label>
  <span>高さ×<b id="v3vev">5</b></span><input type="range" id="v3ve" min="1" max="10" step="0.5" value="5">
</div>
<div id="v3busy" class="card">地形を読み込み中…</div>`;
  document.body.appendChild(root);

  renderer = new THREE.WebGLRenderer({canvas: $('v3c'), antialias: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  scene = new THREE.Scene(); scene.background = new THREE.Color(0x0a1640);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x2a3a55, 1.1));
  const sun = new THREE.DirectionalLight(0xffffff, 1.3); sun.position.set(-1, 2, -0.7); scene.add(sun);
  cam = new THREE.PerspectiveCamera(50, 1, 5, 80000);
  ctl = new OrbitControls(cam, $('v3c'));
  ctl.enableDamping = true; ctl.screenSpacePanning = false;
  // map-like: one finger moves, two fingers zoom / turn / tilt
  ctl.touches = {ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE};
  ctl.mouseButtons = {LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE}; ctl.maxPolarAngle = Math.PI * 0.49; ctl.minDistance = 60; ctl.maxDistance = 30000;
  ctl.addEventListener('change', req);
  window.__v3 = {ctl, get center() { return center; }}; // for testing
  // after a drag that moved the view far from the loaded area, load the terrain around the new spot
  ctl.addEventListener('end', () => {
    if (Math.hypot(ctl.target.x, ctl.target.z) > R_IN * 0.6) { follow = false; moveCenter(center.gx + ctl.target.x, center.gy + ctl.target.z); }
  });

  water = new THREE.Mesh(new THREE.PlaneGeometry(2 * R_OUT, 2 * R_OUT), new THREE.MeshBasicMaterial({color: 0x3fa9ff, transparent: true, opacity: 0.1, depthWrite: false, side: THREE.DoubleSide}));
  water.rotation.x = -Math.PI / 2; water.renderOrder = 5; scene.add(water);

  me = new THREE.Group();
  const ball = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), new THREE.MeshBasicMaterial({color: 0x2f7cff}));
  const halo = new THREE.Mesh(new THREE.RingGeometry(1.3, 1.7, 32), new THREE.MeshBasicMaterial({color: 0xffffff, side: THREE.DoubleSide}));
  halo.rotation.x = -Math.PI / 2; me.add(ball, halo); me.userData.base = 1; scene.add(me);
  meLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]), new THREE.LineBasicMaterial({color: 0xffffff}));
  scene.add(meLine);

  $('v3back').onclick = close;
  $('v3here').onclick = () => { const h = A.here; if (!h) { A.toast('現在地がまだわかりません'); return; } follow = true; moveCenter(h.gx, h.gy); };
  // walk / VR mode (walkvr.js): starts at the middle of the 3D view
  $('v3walk').onclick = async () => {
    try { const W = await import('./walkvr.js'); await W.open(A, L, center.gx + ctl.target.x, center.gy + ctl.target.z); }
    catch (e) { A.toast('歩くモードを開けませんでした（' + e.message + '）'); }
  };
  $('v3water').onchange = e => { water.visible = e.target.checked; req(); };
  $('v3bot').onchange = e => { opt.bot = +e.target.value; applyOpt(); };
  for (const [id, k] of [['v3dr', 'drape'], ['v3bld', 'bld'], ['v3port', 'port'], ['v3ln', 'lines'], ['v3tr', 'trees'], ['v3cap', 'cap']]) $(id).onchange = e => { opt[k] = e.target.checked; applyOpt(); };
  $('v3ve').oninput = e => { ve = +e.target.value; $('v3vev').textContent = ve; applyVE(); };
  addEventListener('resize', onResize);
  addEventListener('fix', onFix);
  addEventListener('trackchange', () => { if (!root.hidden) { buildTrack(); req(); } });
  addEventListener('marks', () => { if (!root.hidden) { buildMarks(); req(); } });
  addEventListener('leave3d', () => { if (!root.hidden) close(); });
  let down = null;
  $('v3c').addEventListener('pointerdown', e => { down = [e.clientX, e.clientY, e.isPrimary]; });
  $('v3c').addEventListener('pointerup', e => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 6) onTap(e); down = null; });
}

function onResize() {
  if (!root || root.hidden) return;
  renderer.setSize(innerWidth, innerHeight, false); cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix(); req();
}
function req() { if (!needs) { needs = true; requestAnimationFrame(frame); } }
function frame() {
  needs = false;
  if (root.hidden) return;
  const moving = ctl.update();
  // keep markers a constant size on screen
  const k = d => d * 0.011;
  me.scale.setScalar(k(cam.position.distanceTo(me.position)));
  if (marks) for (const m of marks.children) if (m.userData.sized) m.scale.setScalar(k(cam.position.distanceTo(m.position)));
  renderer.render(scene, cam);
  if (moving) req();
}

// ---------- terrain ----------
function clearTerrain() {
  for (const m of drapes) { scene.remove(m); m.material.dispose(); } drapes = [];
  for (const m of terrain) { scene.remove(m); m.geometry.dispose(); m.material.dispose(); }
  terrain = [];
}
async function ensureTiles() {
  const M = A.META, span = M.ch * M.st, jobs = [A.load('base')];
  const box = (R, set, pre) => {
    for (let cj = Math.floor((center.gy - R) / span); cj <= Math.floor((center.gy + R) / span); cj++)
      for (let ci = Math.floor((center.gx - R) / span); ci <= Math.floor((center.gx + R) / span); ci++)
        if (set.has(ci + '_' + cj)) jobs.push(A.load(pre + ci + '_' + cj));
  };
  box(R_OUT, A.CSET, 'c:'); box(R_IN, A.HSET, 'h:');
  await Promise.allSettled(jobs);
}
function seaNear(gx, gy) {
  // depth of the natural seabed beside a flattened structure cell, so the plateau does not form a ragged shelf
  let sum = 0, c = 0;
  for (let a = 0; a < 16; a++) for (const r of [20, 40]) { const t = A.sampleSync(gx + r * Math.cos(a * Math.PI / 8), gy + r * Math.sin(a * Math.PI / 8)); if (t && t.d !== A.LAND && t.d !== A.STRUCTURE) { sum += t.d; c++; } }
  return c ? Math.max(1.5, sum / c) : 1.5;
}
function grid(R, step, hole) {
  const n = Math.round(2 * R / step) + 1, N = n * n;
  const raw = new Float32Array(N), pos = new Float32Array(N * 3), col = new Float32Array(N * 3), LUT = A.LUT;
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const k = j * n + i, x = -R + i * step, z = -R + j * step, s = A.sampleSync(center.gx + x, center.gy + z);
    let y, r, g, b;
    if (!s) { y = -250; r = g = b = 30; }
    else if (s.d === A.STRUCTURE || (s.d === A.LAND && L && L.nearStructure(center.gx + x, center.gy + z))) { y = -seaNear(center.gx + x, center.gy + z); r = 150; g = 160; b = 150; }
    else if (s.d === A.LAND) { y = s.elev; const t = Math.min(s.elev / 200, 1); r = 228 - 40 * t; g = 216 - 46 * t; b = 180 - 50 * t;
      if (L && opt.land) { const c = L.landColor(center.gx + x, center.gy + z); if (c) { r = c[0]; g = c[1]; b = c[2]; } } }
    else { y = -s.d; const q = Math.min(Math.round(s.d * 10), 640) * 3; r = LUT[q]; g = LUT[q + 1]; b = LUT[q + 2];
      if (L && opt.bot && s.d < 10) { const c = L.bottomColor(center.gx + x, center.gy + z, opt.bot); if (c) { const a = c[3] * (opt.bot === 2 || opt.bot === 3 ? 0.95 : 0.85); r += (c[0] - r) * a; g += (c[1] - g) * a; b += (c[2] - b) * a; } } }
    raw[k] = y; pos[k * 3] = x; pos[k * 3 + 1] = y * ve; pos[k * 3 + 2] = z;
    col[k * 3] = r / 255; col[k * 3 + 1] = g / 255; col[k * 3 + 2] = b / 255;
  }
  const idx = [];
  for (let j = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) {
    if (hole) { const x0 = -R + i * step, z0 = -R + j * step; if (x0 >= -hole && x0 + step <= hole && z0 >= -hole && z0 + step <= hole) continue; }
    const a = j * n + i, b2 = a + 1, c = a + n, d = c + 1; idx.push(a, c, b2, b2, c, d);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.setIndex(idx); geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({vertexColors: true}));
  mesh.userData.raw = raw; return mesh;
}
let pending = false;
async function rebuild() {
  if (building) { pending = true; return; }
  building = true; $('v3busy').hidden = false;
  const t0 = performance.now();
  try {
    if (!L) { try { L = await import('./layers3d.js'); await L.init(A); } catch (e) { L = null; } }
    await ensureTiles();
    clearTerrain();
    terrain.push(grid(R_IN, ST_IN, 0), grid(R_OUT, ST_OUT, R_IN - ST_OUT));
    terrain.forEach(m => scene.add(m));
    addDrapes();
    buildExtras(); buildTrack(); buildMarks(); updateMe();
    window.__v3ms = performance.now() - t0;
  } finally {
    building = false; $('v3busy').hidden = true; req();
    if (pending) { pending = false; rebuild(); }
  }
}
function addDrapes() {
  for (const m of drapes) { scene.remove(m); m.material.dispose(); } drapes = [];
  if (!L) return;
  if (opt.bot === 4) for (const t of terrain) { t.geometry.userData.cx = center.gx; t.geometry.userData.cy = center.gy; const d = L.wetOverlay(t.geometry); if (d) { drapes.push(d); scene.add(d); } }
  if (opt.bot === 3) for (const t of terrain) { const d = L.benthicOverlay(t.geometry, center.gx, center.gy); if (d) { drapes.push(d); scene.add(d); } }
  if (!L.hasDrape() || !opt.drape) return;
  for (const t of terrain) { if (!t.geometry.attributes.uv) L.drapeUV(t.geometry, center.gx, center.gy); const d = L.drapeMesh(t.geometry); if (d) { drapes.push(d); scene.add(d); } }
  for (const t of terrain) for (const d of L.photoOverlays(t.geometry, center.gx, center.gy)) { drapes.push(d); scene.add(d); }
}
function dropExtras() {
  if (capM) { scene.remove(capM); capM.traverse(m => { if (m.geometry) { m.geometry.dispose(); m.material.dispose(); } }); capM = null; }
  for (const m0 of [bldMesh, portMesh, lineMesh, riverM, treeM, brgM, strM, estM, furM]) if (m0) { scene.remove(m0); m0.traverse(m => { if (!m.geometry) return; m.geometry.dispose(); for (const mt of [].concat(m.material)) { if (mt !== undefined && mt.map && m !== bldMesh) mt.map.dispose(); mt.dispose(); } }); }
  bldMesh = portMesh = lineMesh = riverM = treeM = brgM = strM = estM = furM = null;
}
function buildExtras() {
  dropExtras(); buildCap(); if (!L) return;
  if (opt.bld) { bldMesh = L.buildings(center.gx, center.gy, 3500, ve); if (bldMesh) scene.add(bldMesh); }
  if (opt.lines) { lineMesh = L.landLines(center.gx, center.gy, 3500, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d === A.LAND ? s.elev : 0; }); if (lineMesh) scene.add(lineMesh);
    riverM = L.riverMesh(center.gx, center.gy, 3500, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d === A.LAND ? s.elev : 0; }); if (riverM) scene.add(riverM); }
  if (opt.lines) { furM = L.furniture(center.gx, center.gy, 2500, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d === A.LAND ? s.elev : 0; }); if (furM) scene.add(furM); }
  if (opt.lines) { estM = L.estuary(center.gx, center.gy, 3500, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d === A.LAND ? s.elev : 0; }); if (estM) scene.add(estM); }
  if (opt.lines) { brgM = L.bridges(center.gx, center.gy, 3500, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d === A.LAND ? s.elev : 0; }); if (brgM) scene.add(brgM); try { strM = L.structures(center.gx, center.gy, 3500, ve); } catch (e) { strM = null; console.warn('structures', e); } if (strM) scene.add(strM); }
  if (opt.trees) { treeM = L.trees(center.gx, center.gy, 3000, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s || s.d !== A.LAND ? -1 : s.elev; }); if (treeM) scene.add(treeM); }
  if (opt.port) { portMesh = L.portPatch(center.gx, center.gy, R_OUT, ve, (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d === A.LAND ? (L.nearStructure(center.gx + x, center.gy + z) ? -1.5 : s.elev) : s.d === A.STRUCTURE ? -1.5 : 0; }); if (portMesh) scene.add(portMesh); }
}
// ---------- the places filmed with the phone (walk3d.js): closed solids + ground, set on the land height ----------
let capSeq = 0, capKey = '', capH = new Map();
// the filmed ground wins over the map's land: terrain points under a filmed place are pushed below its lowest ground surface
function sinkTerrain() {
  if (!capH.size) return;
  const C = 2, R = 4; // search ±8 m: the terrain points are 10 m apart
  for (const m of terrain) {
    const p = m.geometry.attributes.position.array; let changed = false;
    for (let k = 0; k < p.length; k += 3) {
      const i0 = Math.floor((center.gx + p[k]) / C), j0 = Math.floor((center.gy + p[k + 2]) / C); let lo = Infinity;
      for (let a = -R; a <= R; a++) for (let b = -R; b <= R; b++) { const h = capH.get((i0 + a) + ',' + (j0 + b)); if (h !== undefined && h < lo) lo = h; }
      if (lo < Infinity && p[k + 1] > lo - 0.8) { p[k + 1] = lo - 0.8; changed = true; }
    }
    if (changed) { m.geometry.attributes.position.needsUpdate = true; m.geometry.computeVertexNormals(); m.geometry.computeBoundingSphere(); }
  }
}
async function buildCap() {
  const seq = ++capSeq;
  if (!opt.cap || typeof W3 === 'undefined' || !W3.solids) return;
  let list; try { list = await W3.solids(); } catch (e) { return; }
  if (seq !== capSeq || root.hidden) return;
  // footprint of every filmed place (2 m cells, grid metres): the map's own buildings and trees there are left out
  const M = A.META, cells = new Set(), C = 2;
  for (const s of list) { const ox = s.origin[0] - M.x0, oy = M.y0 - s.origin[1];
    for (const p of s.parts) for (const pr of p.prims) for (let i = 0; i < pr.pos.length; i += 3) cells.add(Math.floor((ox + pr.pos[i]) / C) + ',' + Math.floor((oy - pr.pos[i + 1]) / C)); }
  const key = list.map(s => s.id).join('|') + ':' + cells.size;
  if (L && L.setExclude && key !== capKey) {
    capKey = key;
    L.setExclude((gx, gy) => { const i = Math.floor(gx / C), j = Math.floor(gy / C); for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) if (cells.has((i + a) + ',' + (j + b))) return true; return false; });
    buildExtras(); return; // rebuild the map layers without the covered buildings; this runs again and draws the solids
  }
  const grp = new THREE.Group(), bs = 1; capH = new Map(); // true shape: the filmed places are small, stretching them distorts more than it helps
  for (const s of list) {
    const ox = s.origin[0] - M.x0 - center.gx, oz = M.y0 - s.origin[1] - center.gy; // scene (0,0) in view coordinates
    if (Math.hypot(ox, oz) > R_OUT) continue;
    // the scene's own heights are relative: put its ground (median height of ground.glb, else lowest 10 %) on the land height there
    const zs = []; for (const p of s.parts) if (p.name.startsWith('ground') || s.parts.length === 1) for (const pr of p.prims) for (let i = 2; i < pr.pos.length; i += 3 * 7) zs.push(pr.pos[i]);
    if (!zs.length) for (const p of s.parts) for (const pr of p.prims) for (let i = 2; i < pr.pos.length; i += 3 * 7) zs.push(pr.pos[i]);
    zs.sort((a, b) => a - b); const z0 = s.parts.some(p => p.name.startsWith('ground')) ? zs[zs.length >> 1] : zs[Math.floor(zs.length * 0.1)] || 0;
    const sm = A.sampleSync(center.gx + ox, center.gy + oz), base = sm && sm.d === A.LAND ? sm.elev : 0;
    for (const p of s.parts) for (const pr of p.prims) {
      const n = pr.pos.length / 3, v = new Float32Array(n * 3), gnd = p.name.startsWith('ground');
      for (let i = 0; i < n; i++) { v[3 * i] = ox + pr.pos[3 * i]; v[3 * i + 1] = base * ve + (pr.pos[3 * i + 2] - z0) * bs + 0.3; v[3 * i + 2] = oz - pr.pos[3 * i + 1];
        if (gnd) { const k = Math.floor((center.gx + v[3 * i]) / C) + ',' + Math.floor((center.gy + v[3 * i + 2]) / C), h = capH.get(k); if (h === undefined || v[3 * i + 1] < h) capH.set(k, v[3 * i + 1]); } }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(v, 3)); g.setAttribute('color', new THREE.BufferAttribute(pr.col, 3));
      if (pr.idx) g.setIndex(new THREE.BufferAttribute(pr.idx, 1)); g.computeVertexNormals();
      grp.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide})));
    }
  }
  if (seq !== capSeq) { grp.traverse(m => { if (m.geometry) { m.geometry.dispose(); m.material.dispose(); } }); return; }
  if (capM) { scene.remove(capM); capM.traverse(m => { if (m.geometry) { m.geometry.dispose(); m.material.dispose(); } }); }
  capM = grp.children.length ? grp : null; if (capM) scene.add(capM); sinkTerrain(); req();
}
function recolor() {
  // vertex colours depend on the options; recompute them without rebuilding the geometry
  const LUT = A.LUT;
  for (const m of terrain) {
    const pos = m.geometry.attributes.position, col = m.geometry.attributes.color;
    for (let k = 0; k < pos.count; k++) {
      const x = pos.getX(k), z = pos.getZ(k), s = A.sampleSync(center.gx + x, center.gy + z);
      if (!s || s.d === A.STRUCTURE) continue;
      let r, g, b;
      if (s.d === A.LAND) { const t = Math.min(s.elev / 200, 1); r = 228 - 40 * t; g = 216 - 46 * t; b = 180 - 50 * t;
        if (L && opt.land) { const c = L.landColor(center.gx + x, center.gy + z); if (c) { r = c[0]; g = c[1]; b = c[2]; } } }
      else { const q = Math.min(Math.round(s.d * 10), 640) * 3; r = LUT[q]; g = LUT[q + 1]; b = LUT[q + 2];
        if (L && opt.bot && s.d < 10) { const c = L.bottomColor(center.gx + x, center.gy + z, opt.bot); if (c) { const a = c[3] * (opt.bot === 2 || opt.bot === 3 ? 0.95 : 0.85); r += (c[0] - r) * a; g += (c[1] - g) * a; b += (c[2] - b) * a; } } }
      col.setXYZ(k, r / 255, g / 255, b / 255);
    }
    col.needsUpdate = true;
  }
}
function applyOpt() { recolor(); addDrapes(); buildExtras(); req(); }
function moveCenter(gx, gy) {
  // keep the camera's angle and distance, aim at the new centre
  const off = cam.position.clone().sub(ctl.target);
  center = {gx, gy}; ctl.target.set(0, ctl.target.y, 0); cam.position.copy(ctl.target).add(off); ctl.update();
  rebuild();
}
function applyVE() {
  for (const m of terrain) { const p = m.geometry.attributes.position.array, raw = m.userData.raw; for (let i = 0; i < raw.length; i++) p[i * 3 + 1] = raw[i] * ve; m.geometry.attributes.position.needsUpdate = true; m.geometry.computeVertexNormals(); }
  buildExtras();
  buildMarks(); updateMe(); req();
}
const local = (lat, lon) => { const [gx, gy] = A.ll2g(lat, lon); return [gx - center.gx, gy - center.gy]; };
const seabed = (x, z) => { const s = A.sampleSync(center.gx + x, center.gy + z); return !s ? 0 : s.d >= 0 ? -s.d : s.d === A.LAND ? s.elev : 3; };

// ---------- boat, track, marks ----------
async function updateMe() {
  const h = A.here;
  me.visible = meLine.visible = !!h;
  if (!h) { $('v3d').textContent = '—'; return; }
  const x = h.gx - center.gx, z = h.gy - center.gy, yb = seabed(x, z) * ve;
  me.position.set(x, 0, z);
  meLine.geometry.setFromPoints([new THREE.Vector3(x, 0, z), new THREE.Vector3(x, Math.min(yb, 0), z)]);
  const r = await A.depthAt(h.gx, h.gy), ds = A.describe(r);
  $('v3d').textContent = ds.big + (ds.unit ? ' ' + ds.unit : '');
  req();
}
function onFix() {
  if (!root || root.hidden || !center) return;
  updateMe();
  const h = A.here;
  if (follow && h && !building && Math.hypot(h.gx - center.gx, h.gy - center.gy) > R_IN * 0.6) moveCenter(h.gx, h.gy);
}
function buildTrack() {
  if (trackLine) { scene.remove(trackLine); trackLine.geometry.dispose(); trackLine = null; }
  const pts = A.track(); if (pts.length < 2) return;
  const P = [], C = [];
  pts.forEach((p, i) => { const [x, z] = local(p[1], p[2]), f = i / (pts.length - 1); P.push(x, 2, z); C.push(1, (230 - 170 * f) / 255, (90 - 60 * f) / 255); });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
  trackLine = new THREE.Line(g, new THREE.LineBasicMaterial({vertexColors: true})); trackLine.renderOrder = 6; scene.add(trackLine);
}
function buildMarks() {
  if (marks) { scene.remove(marks); marks.traverse(o => { if (o.geometry) o.geometry.dispose(); }); }
  marks = new THREE.Group(); scene.add(marks);
  const pin = new THREE.ConeGeometry(0.7, 2, 12); pin.rotateX(Math.PI); pin.translate(0, 1, 0);
  const box = new THREE.BoxGeometry(1.8, 1.3, 1.8); box.translate(0, 0.65, 0);
  const add = (lat, lon, geo, color, data) => {
    const [x, z] = local(lat, lon);
    if (Math.abs(x) > R_OUT || Math.abs(z) > R_OUT) return;
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({color})); m.position.set(x, 0, z); m.userData = {sized: true, ...data}; marks.add(m);
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(x, 0, z), new THREE.Vector3(x, Math.min(seabed(x, z) * ve, 0), z)]), new THREE.LineBasicMaterial({color, transparent: true, opacity: 0.7}));
    marks.add(l);
  };
  for (const w of A.wpts()) add(w.lat, w.lon, pin, 0xff4fa3, {wp: w});
  for (const p of A.photos()) add(p.lat, p.lon, box, 0xa259ff, {photo: p});
}

// ---------- tap: markers first, then the seabed ----------
async function onTap(e) {
  const r = $('v3c').getBoundingClientRect();
  ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1), cam);
  const hitM = marks ? ray.intersectObjects(marks.children.filter(m => m.userData.sized)) : [];
  if (hitM.length) {
    const u = hitM[0].object.userData;
    if (u.photo) { A.openPhoto(u.photo.id); return; }
    if (u.wp) { const w = u.wp; $('v3tap').innerHTML = `<b style="color:#ff8cc6">${esc(w.name)}</b>${w.d != null ? ' ・ ' + w.d + ' m' : ''}${w.note ? `<div class="memo">${esc(w.note)}</div>` : ''}`; return; }
  }
  const hit = ray.intersectObjects(terrain);
  if (!hit.length) return;
  const p = hit[0].point, gx = p.x + center.gx, gy = p.z + center.gy, res = await A.depthAt(gx, gy), ds = A.describe(res), [lat, lon] = A.g2ll(gx, gy);
  $('v3tap').innerHTML = `<b>タップした地点:</b> ${ds.big}${ds.unit ? ' ' + ds.unit : ''} ・ ${A.fmtDM(lat, '北緯', '南緯')} ${A.fmtDM(lon, '東経', '西経')}`;
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
