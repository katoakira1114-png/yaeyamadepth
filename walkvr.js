// 歩いて見る（VR）: walk through the island and its reef as an avatar, on a phone, a PC or a VR headset (WebXR).
// The measured data is coarse (depth 10–20 m grid, land height in 2.5 m steps), so the ground around the walker is
// rebuilt at 1 m and the missing detail is generated from what is known at each spot:
//   - coastline: OpenStreetMap coast vector (a few metres) → beach / shore profile instead of the grid's staircase
//   - seabed class: Allen Coral Atlas (coral/algae, rock, sand, rubble, seagrass, microalgal mats), and in the shallows
//     a second opinion from the aerial / satellite photo colour (bright = sand, dark green = seagrass, dark mottled = reef)
//   - mangrove: ESA WorldCover mangrove class (data/v3/wetland.webp), land trees: canopy height (data/v3/trees.webp)
// Each class gets its own generated relief (reef rugosity, sand ripples, boulders…) and its own objects (coral colonies,
// seagrass, rocks, mangroves with prop roots). Everything generated is an estimate: it is there to look right, not to be measured.
// Heights in this mode are in metres above chart datum (最低水面): seabed = -depth, land = elevation + Z0.
import * as THREE from './lib/three.module.min.js';

const Z0 = 1.0;            // mean sea level above chart datum, approx. for Ishigaki (m)
const TS = 64, N1 = TS + 1; // near tiles: 64 m, 1 m vertices
const RING = 2, OBJ_RING = 1, GRASS_RING = 1; // tiles kept around the walker (terrain / objects / seagrass)
const MG = 40, WW = TS + 2 * MG; // margin for the per-tile rasters (coast distance, class blur)
const FAR = 1600, FST = 16;     // far terrain: ±1.6 km at 16 m
const RECENTER = 600;           // rebuild around the walker when farther than this from the scene origin
const CLS = ['サンゴ・藻（Allen Coral Atlas）', '岩（Allen Coral Atlas）', '砂（Allen Coral Atlas）', 'がれき（Allen Coral Atlas）', '海草（Allen Coral Atlas）', '微細藻マット（Allen Coral Atlas）', '海底（底質データなし）'];
const BEN_C = [[255, 95, 60], [110, 95, 90], [248, 232, 150], [190, 150, 105], [40, 165, 75], [130, 205, 130]];
// seabed colours per class (sRGB 0..255) and the generated relief
const SEA_COL = [[150, 120, 92], [118, 108, 98], [226, 214, 176], [196, 178, 146], [96, 122, 70], [140, 146, 100], [176, 168, 140]];

let A = null, L = null, root = null, renderer, scene, cam, dolly, avatar, water, sky, sun, hemi;
let ox = 0, oy = 0;        // scene origin in grid metres (scene x = gx - ox, z = gy - oy)
let camDist = 4.5;          // third-person camera distance (pinch / wheel)
let pos = new THREE.Vector3(), yaw = 0, pitch = -0.1, firstPerson = false, kmh = +(localStorage.getItem('wvkmh') || 12), tide = Z0, imgFix = true;
let capInfo = null, capMesh = null, src = 0, intertidal = true, farSurf = [], bldG = null; // src: 0 all, 1 measured only, 2 generated tinted
let tiles = new Map(), queue = [], far = null, extras = null, coast = null, photo = {lo: null, hi: null}, phMat = [];
let running = false, last = 0, walkPhase = 0, joy = {x: 0, y: 0}, keys = new Set(), vert = 0, hudT = 0, busy = false;
const $ = id => document.getElementById(id);
const tmpC = [0, 0, 0, 0];

// ---------- entry ----------
let from2d = false;
export async function open(api, layers, gx, gy, opt = {}) {
  A = api; L = layers; from2d = !!opt.from2d;
  if (!root) setup();
  root.hidden = false; A.pause2d(true);
  onResize();
  await start(gx, gy);
}
function close() {
  if (renderer.xr.isPresenting) renderer.xr.getSession().end();
  running = false; renderer.setAnimationLoop(null);
  clearAll(); root.hidden = true; startGen++;
  if (from2d) A.pause2d(false);
  dispatchEvent(new Event('walkclosed'));
}

// ---------- noise ----------
function hash(i, j) { let h = (i * 374761393 + j * 668265263) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177); return ((h ^ (h >>> 16)) >>> 0) / 4294967296; }
function vnoise(x, y) {
  const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy);
  const a = hash(i, j), b = hash(i + 1, j), c = hash(i, j + 1), d = hash(i + 1, j + 1);
  return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v;
}
function fbm(x, y, oct) { let s = 0, a = 0.5, f = 1, n = 0; for (let o = 0; o < oct; o++) { s += a * (vnoise(x * f + o * 17.3, y * f - o * 9.1) * 2 - 1); n += a; a *= 0.5; f *= 2.03; } return s / n; }
function ridged(x, y, oct) { let s = 0, a = 0.5, f = 1, n = 0; for (let o = 0; o < oct; o++) { s += a * (1 - Math.abs(vnoise(x * f + o * 31.7, y * f + o * 5.3) * 2 - 1)); n += a; a *= 0.5; f *= 2.1; } return s / n; }

// ---------- measured base height (10 m lattice, smoothed, bicubic) ----------
const lat = new Map();
function rawAt(ix, iy) {
  const s = A.sampleSync(ix * 10 + 5, iy * 10 + 5);
  if (!s) return {v: -30, land: false};
  if (s.d === A.STRUCTURE) return {v: Z0 + 1.5, land: true};
  if (s.d === A.LAND) return {v: s.elev + Z0, land: true};
  return {v: -s.d, land: false};
}
function latV(ix, iy) {
  const k = ix * 100003 + iy; let v = lat.get(k);
  if (v !== undefined) return v;
  // land heights come in 2.5 m steps: average the land neighbours so the terraces become slopes
  const c = rawAt(ix, iy); let sum = 0, w = 0;
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) { const r = a || b ? rawAt(ix + a, iy + b) : c; if (r.land !== c.land) continue; const q = a || b ? 1 : 2; sum += r.v * q; w += q; }
  v = sum / w; lat.set(k, v); return v;
}
const cr = (p0, p1, p2, p3, t) => p1 + 0.5 * t * (p2 - p0 + t * (2 * p0 - 5 * p1 + 4 * p2 - p3 + t * (3 * (p1 - p2) + p3 - p0)));
function baseH(gx, gy) {
  const fx = (gx - 5) / 10, fy = (gy - 5) / 10, i = Math.floor(fx), j = Math.floor(fy), tx = fx - i, ty = fy - j, r = [];
  for (let b = -1; b <= 2; b++) r.push(cr(latV(i - 1, j + b), latV(i, j + b), latV(i + 1, j + b), latV(i + 2, j + b), tx));
  return cr(r[0], r[1], r[2], r[3], ty);
}

// ---------- coastline (OSM) ----------
async function loadCoast() {
  if (coast) return coast;
  try {
    const blob = await A.getData('data/v3/coast.json.gz');
    const polys = JSON.parse(await new Response(blob.stream().pipeThrough(new DecompressionStream('gzip'))).text());
    coast = polys.map(rings => {
      const R = rings.map(o => { const a = new Float32Array(o.length); let x = o[0], y = o[1]; a[0] = x; a[1] = y; for (let i = 2; i < o.length; i += 2) { x += o[i]; y += o[i + 1]; a[i] = x; a[i + 1] = y; } return a; });
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; for (const o of R) for (let i = 0; i < o.length; i += 2) { x0 = Math.min(x0, o[i]); x1 = Math.max(x1, o[i]); y0 = Math.min(y0, o[i + 1]); y1 = Math.max(y1, o[i + 1]); }
      return {R, bb: [x0, y0, x1, y1]};
    });
  } catch (e) { coast = []; }
  return coast;
}
const cvs = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
// land mask of the window (1 px = 1 m, x0,y0 = window corner in grid metres) → signed distance, + on land
function coastDist(x0, y0, WW = MG * 2 + TS, sc = 1) {
  const g = ctx2d(WW); g.fillStyle = '#fff'; g.setTransform(1 / sc, 0, 0, 1 / sc, 0, 0);
  let any = false;
  g.beginPath();
  for (const p of coast) {
    const b = p.bb; if (b[2] < x0 || b[0] > x0 + WW * sc || b[3] < y0 || b[1] > y0 + WW * sc) continue; any = true;
    for (const r of p.R) { for (let i = 0; i < r.length; i += 2) { const X = r[i] - x0, Y = r[i + 1] - y0; i ? g.lineTo(X, Y) : g.moveTo(X, Y); } g.closePath(); }
  }
  if (any) g.fill('nonzero');
  const px = g.getImageData(0, 0, WW, WW).data, n = WW * WW, inL = new Uint8Array(n);
  for (let i = 0; i < n; i++) inL[i] = px[i * 4 + 3] > 127 ? 1 : 0;
  if (!any) return null;
  // two chamfer distance maps: to the nearest land pixel and to the nearest sea pixel
  const dist = target => {
    const D = new Float32Array(n).fill(1e4);
    for (let i = 0; i < n; i++) if (inL[i] === target) D[i] = 0;
    for (let y = 0; y < WW; y++) for (let x = 0; x < WW; x++) { const i = y * WW + x; let d = D[i];
      if (x > 0) d = Math.min(d, D[i - 1] + 1); if (y > 0) { d = Math.min(d, D[i - WW] + 1); if (x > 0) d = Math.min(d, D[i - WW - 1] + 1.414); if (x < WW - 1) d = Math.min(d, D[i - WW + 1] + 1.414); } D[i] = d; }
    for (let y = WW - 1; y >= 0; y--) for (let x = WW - 1; x >= 0; x--) { const i = y * WW + x; let d = D[i];
      if (x < WW - 1) d = Math.min(d, D[i + 1] + 1); if (y < WW - 1) { d = Math.min(d, D[i + WW] + 1); if (x < WW - 1) d = Math.min(d, D[i + WW + 1] + 1.414); if (x > 0) d = Math.min(d, D[i + WW - 1] + 1.414); } D[i] = d; }
    return D;
  };
  const toLand = dist(1), toSea = dist(0), sd = new Float32Array(n);
  for (let i = 0; i < n; i++) sd[i] = (inL[i] ? toSea[i] : -toLand[i]) * sc;
  return sd;
}

// beach / shore profile from the coast distance s (m, + land): the grid's blocky shore is replaced by a ramp
function boxBlur(a, w, r) { // in place, separable
  const t = new Float32Array(a.length);
  for (let y = 0; y < w; y++) { let s = 0; for (let x = -r; x < w + r; x++) { if (x + r < w) s += a[y * w + Math.min(w - 1, x + r)]; if (x - r - 1 >= 0) s -= a[y * w + x - r - 1]; if (x >= 0 && x < w) t[y * w + x] = s / (Math.min(w - 1, x + r) - Math.max(0, x - r) + 1); } }
  for (let x = 0; x < w; x++) { let s = 0; for (let y = -r; y < w + r; y++) { if (y + r < w) s += t[Math.min(w - 1, y + r) * w + x]; if (y - r - 1 >= 0) s -= t[(y - r - 1) * w + x]; if (y >= 0 && y < w) a[y * w + x] = s / (Math.min(w - 1, y + r) - Math.max(0, y - r) + 1); } }
}
function shore(b, s, sand) { // sand: 0..1
  if (s > 0) { const Ll = 12 + 23 * sand, t = Math.min(1, s / Ll), sm = t * t * (3 - 2 * t), land = Math.max(b, Z0 + 0.8); return Z0 + 0.5 + (land - Z0 - 0.5) * sm; }
  const t = Math.min(1, -s / 25), sm = t * t * (3 - 2 * t), sea = Math.min(b, Z0 - 0.2); return Z0 + 0.5 + (sea - Z0 - 0.5) * sm;
}
// ---------- seabed classes at 1 m: Allen Coral Atlas + photo colour in the shallows ----------
const NC = 7; // 0..5 ACA classes, 6 = none
const gfx = new Map();
function ctx2d(w) { let g = gfx.get(w); if (!g) { g = cvs(w, w).getContext('2d', {willReadFrequently: true}); gfx.set(w, g); } g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, w); return g; }
// Allen Coral Atlas classes of a square window: w px, sc metres per px
function acaRaster(x0, y0, w = WW, sc = 1) {
  const out = new Uint8Array(w * w).fill(6), V = L && L.raw().benV;
  if (!V) return out;
  const g = ctx2d(w);
  L.paintBenVec(g, V, x0, y0, x0 + w * sc, y0 + w * sc, x0, y0, 1 / sc);
  const px = g.getImageData(0, 0, w, w).data;
  for (let i = 0; i < w * w; i++) {
    if (px[i * 4 + 3] < 100) continue;
    let best = 6, bd = 1e9; for (let c = 0; c < 6; c++) { const C = BEN_C[c], d = (px[i * 4] - C[0]) ** 2 + (px[i * 4 + 1] - C[1]) ** 2 + (px[i * 4 + 2] - C[2]) ** 2; if (d < bd) { bd = d; best = c; } }
    out[i] = best;
  }
  return out;
}
// photo pixels of a window (0.7 m town photo where there is one, else the 2.5 m island photo), RGBA, w px of sc metres
function photoRaster(x0, y0, w = WW, sc = 1) {
  const out = new Uint8ClampedArray(w * w * 4);
  let got = false;
  for (const kind of ['lo', 'hi']) {
    const P = photo[kind]; if (!P || !P.canvas) continue;
    const sx = (x0 - (ox - P.E)) / P.res, sy = (y0 - (oy - P.E)) / P.res, sw = w * sc / P.res;
    if (sx < 0 || sy < 0 || sx + sw > P.canvas.width || sy + sw > P.canvas.height) continue;
    const g = ctx2d(w); g.imageSmoothingEnabled = true;
    g.drawImage(P.canvas, sx, sy, sw, sw, 0, 0, w, w);
    const d = g.getImageData(0, 0, w, w).data;
    for (let i = 0; i < w * w; i++) if (d[i * 4 + 3] > 128) { out.set(d.subarray(i * 4, i * 4 + 4), i * 4); got = true; }
  }
  return got ? out : null;
}
// Photo-based seabed class in the shallows, calibrated on the spot.
// The look of sand / seagrass / reef in a photo changes with depth, water clarity and the photo itself, so fixed
// colour rules fail. Instead the Allen Coral Atlas labels of the surroundings (~400 m) are used as teaching data:
// for each depth band the mean and spread of the photo features (brightness, greenness, blueness, roughness) are
// measured per class, and every 1 m pixel of the tile is then given the class whose look it matches best.
// The result sharpens and corrects the atlas (its polygons are ~10 m and sometimes off) where the photo is clear.
const PCLS = [[0, 1, 3], [2, 5], [4]]; // reef (coral/algae, rock, rubble), sand (+ mats), seagrass
const band = d => d < 2 ? 0 : d < 4 ? 1 : 2;
function feats(ph, w, i, out) {
  const r = ph[i * 4], g = ph[i * 4 + 1], b = ph[i * 4 + 2], Lm = (r + g + b) / 3 + 1;
  let tx = 0, n = 0; for (const o of [-1, 1, -w, w]) { const j = i + o; if (j >= 0 && j < w * w && ph[j * 4 + 3] > 128) { tx += Math.abs((ph[j * 4] + ph[j * 4 + 1] + ph[j * 4 + 2]) / 3 - Lm + 1); n++; } }
  out[0] = Lm; out[1] = (g - r) / Lm * 100; out[2] = (b - g) / Lm * 100; out[3] = n ? tx / n : 0;
}
function photoModel(gx0, gy0) {
  const CW = 192, SC = 2, x0 = gx0 + TS / 2 - CW * SC / 2, y0 = gy0 + TS / 2 - CW * SC / 2;
  const ph = photoRaster(x0, y0, CW, SC); if (!ph) return null;
  const aca = acaRaster(x0, y0, CW, SC), f = [0, 0, 0, 0];
  const S = []; for (let b = 0; b < 3; b++) { S.push([]); for (let c = 0; c < 3; c++) S[b].push({n: 0, s: [0, 0, 0, 0], q: [0, 0, 0, 0]}); }
  const cmap = [0, 0, 1, 0, 2, 1, -1];
  for (let y = 1; y < CW - 1; y++) for (let x = 1; x < CW - 1; x++) {
    const i = y * CW + x, c = cmap[aca[i]]; if (c < 0 || ph[i * 4 + 3] < 128) continue;
    const d = Z0 - baseH(x0 + (x + 0.5) * SC, y0 + (y + 0.5) * SC); if (d < -0.3 || d > 7) continue;
    feats(ph, CW, i, f); const st = S[band(d)][c]; st.n++; for (let k = 0; k < 4; k++) { st.s[k] += f[k]; st.q[k] += f[k] * f[k]; }
  }
  return S.map(B => B.map(st => { if (st.n < 120) return null; const m = st.s.map(v => v / st.n); return {m, v: st.q.map((q, k) => Math.max(q / st.n - m[k] * m[k], [16, 4, 4, 4][k]))}; }));
}
function photoClasses(ph, hgt, model) {
  if (!ph || !model) return null;
  const n = WW * WW, out = new Float32Array(n * 4), f = [0, 0, 0, 0], ll = [0, 0, 0];
  for (let y = 1; y < WW - 1; y++) for (let x = 1; x < WW - 1; x++) {
    const i = y * WW + x, d = Z0 - hgt[i]; if (d < -0.3 || d > 7 || ph[i * 4 + 3] < 128) continue;
    const M = model[band(d)]; let have = 0;
    feats(ph, WW, i, f);
    for (let c = 0; c < 3; c++) { const g = M[c]; if (!g) { ll[c] = -Infinity; continue; } have++; let s = 0; for (let k = 0; k < 4; k++) s -= (f[k] - g.m[k]) ** 2 / (2 * g.v[k]) + 0.5 * Math.log(g.v[k]); ll[c] = s; }
    if (have < 2) continue;
    const mx = Math.max(...ll), e = ll.map(v => Math.exp(v - mx)), es = e[0] + e[1] + e[2];
    const p = e.map(v => v / es), conf = Math.max(0, Math.min(1, (7 - d) / 4)) * 0.65; // trust the photo less with depth
    out[i * 4] = p[1]; out[i * 4 + 1] = p[2]; out[i * 4 + 2] = p[0]; out[i * 4 + 3] = conf;
  }
  return out;
}
// White water in the aerial photo: near-white, unsaturated pixels over the sea. On a shallow reef that is where the
// waves break, i.e. the reef crest / reef flat that dries at low tide. It is only believed where the chart is shallow
// and the Allen Coral Atlas says reef / rock / rubble (or has no data and the chart is very shallow).
// The aerial photo covers the island and the near shore; farther out the 20 m satellite seabed image is used
// (the surf line on the outer reef shows there as a row of white pixels).
function whiteFlags(ph, w, x0, y0, sc) {
  const S = L && L.raw().sat, m = new Float32Array(w * w); let any = 0;
  for (let i = 0; i < w * w; i++) {
    let r, g, b, lim, sp;
    if (ph && ph[i * 4 + 3] > 128) { r = ph[i * 4]; g = ph[i * 4 + 1]; b = ph[i * 4 + 2]; lim = 172; sp = 58; }
    else if (S) { const sx = Math.floor((x0 + (i % w + 0.5) * sc) / 20), sy = Math.floor((y0 + (Math.floor(i / w) + 0.5) * sc) / 20); if (sx < 0 || sy < 0 || sx >= S.w || sy >= S.h) continue; const q = (sy * S.w + sx) * 4; if (S.d[q + 3] < 128) continue; r = S.d[q]; g = S.d[q + 1]; b = S.d[q + 2]; lim = 140; sp = 45; }
    else continue;
    const mn = Math.min(r, g, b); if (mn > lim && Math.max(r, g, b) - mn < sp && r + g + b > lim * 3 + 60) { m[i] = 1; any++; }
  }
  return any ? m : null;
}
// sd: signed distance to the OSM coast at the same pixels (sea < 0), to leave the beach swash out
function surfGate(m, w, hAt, aca, r1, r2, sd) {
  boxBlur(m, w, r1);
  for (let i = 0; i < w * w; i++) {
    const d = Z0 - hAt(i), a = aca[i], reef = a === 0 || a === 1 || a === 3;
    const ok = d > -0.5 && (!sd || !(sd[i] > -15)) && ((reef && d < 5) || (a === 6 && d < 1.5));
    const t = Math.min(1, Math.max(0, (m[i] - 0.06) / 0.19)); m[i] = ok ? t * t * (3 - 2 * t) : 0;
  }
  boxBlur(m, w, r2);
  return m;
}
// height of a drying reef: 0.3–0.6 m above chart datum (dry at spring low tide, awash at mid tide), with a rough top
const surfH = (h, s, gx, gy) => h + (Math.max(h, 0.3 + 0.3 * s + (ridged(gx / 6, gy / 6, 3) - 0.5) * 0.35) - h) * s;
// box blur of the one-hot class weights (radius r) with an integral image per class
function blurClasses(cls, pc, r) {
  const n = WW * WW, W = new Float32Array(n * NC);
  for (let i = 0; i < n; i++) {
    W[i * NC + cls[i]] = 1;
    if (pc && pc[i * 4 + 3] > 0) { // photo opinion: sand → 2, seagrass → 4, reef → keep coral/rock from ACA (0 if ACA says sand/grass)
      const k = pc[i * 4 + 3], reefTo = cls[i] === 1 ? 1 : cls[i] === 3 ? 3 : 0;
      for (let c = 0; c < NC; c++) W[i * NC + c] *= 1 - k;
      W[i * NC + 2] += k * pc[i * 4]; W[i * NC + 4] += k * pc[i * 4 + 1]; W[i * NC + reefTo] += k * pc[i * 4 + 2];
    }
  }
  const out = new Float32Array(n * NC), S = new Float64Array((WW + 1) * (WW + 1));
  for (let c = 0; c < NC; c++) {
    S.fill(0);
    for (let y = 0; y < WW; y++) { let row = 0; for (let x = 0; x < WW; x++) { row += W[(y * WW + x) * NC + c]; S[(y + 1) * (WW + 1) + x + 1] = S[y * (WW + 1) + x + 1] + row; } }
    for (let y = 0; y < WW; y++) for (let x = 0; x < WW; x++) {
      const xa = Math.max(0, x - r), xb = Math.min(WW, x + r + 1), ya = Math.max(0, y - r), yb = Math.min(WW, y + r + 1);
      out[(y * WW + x) * NC + c] = (S[yb * (WW + 1) + xb] - S[ya * (WW + 1) + xb] - S[yb * (WW + 1) + xa] + S[ya * (WW + 1) + xa]) / ((xb - xa) * (yb - ya));
    }
  }
  return out;
}
function wetAt(gx, gy) { // 1 mangrove, 2 other wetland, 0 none (ESA WorldCover via data/v3/wetland.webp, 10 m)
  const R = L && L.raw(), I = R && R.wetI; if (!I) return 0;
  const i = Math.floor((gx - R.GX0) / 10), j = Math.floor((gy - R.GY0) / 10); if (i < 0 || j < 0 || i >= I.w || j >= I.h) return 0;
  const p = (j * I.w + i) * 4, r = I.d[p], g = I.d[p + 1], b = I.d[p + 2]; if (I.d[p + 3] < 100) return 0;
  if (g > 140 && r < 60 && b > 90 && b < 150) return 1; if (r > 130 && g > 190 && b < 120) return 2; return 0;
}
function treeAt(gx, gy) { const R = L && L.raw(), I = R && R.treeImg; if (!I) return 0; const i = Math.floor((gx - R.GX0) / 10), j = Math.floor((gy - R.GY0) / 10); if (i < 0 || j < 0 || i >= I.w || j >= I.h) return 0; return I.d[(j * I.w + i) * 4] / 4; }

// ---------- the generated relief per class (metres) ----------
function detail(c, gx, gy) {
  switch (c) {
    case 0: return (ridged(gx / 7, gy / 7, 3) - 0.55) * 0.9 + fbm(gx / 1.6, gy / 1.6, 2) * 0.15;     // reef: knolls and grooves
    case 1: return (ridged(gx / 4.5, gy / 4.5, 3) - 0.5) * 1.1;                                       // rock
    case 2: return fbm(gx / 18, gy / 18, 2) * 0.18 + fbm(gx / 4, gy / 4, 2) * 0.04;                     // sand (the ripples are drawn in the shader)
    case 3: return fbm(gx / 1.8, gy / 1.8, 3) * 0.18;                                                  // rubble
    case 4: return fbm(gx / 6, gy / 6, 2) * 0.12;                                                      // seagrass bed
    case 5: return fbm(gx / 8, gy / 8, 2) * 0.06;
    default: return fbm(gx / 14, gy / 14, 3) * 0.35;
  }
}

// ---------- roads: OpenStreetMap centrelines (land.json, layers3d); width, paving and markings are assumed per class ----------
// class 0 main road, 1 secondary, 2 tertiary, 3 residential / unclassified, 4 other (service, track…)
const ROAD_HW = [4.5, 3.6, 3.0, 2.4, 1.6]; // half widths (m)
const RCELL = 128;
let roadIdx = null;
function roadIndex() {
  if (roadIdx) return roadIdx;
  const land = L && L.raw && L.raw().land; if (!land || !land.roads) return null;
  roadIdx = new Map(); let id = 0;
  for (const [k, o] of land.roads) {
    const p = [o[0], o[1]]; let x = o[0], y = o[1];
    for (let i = 2; i < o.length; i += 2) { x += o[i]; y += o[i + 1]; const n = p.length; if (Math.abs(x - p[n - 2]) + Math.abs(y - p[n - 1]) > 0.05) p.push(x, y); }
    const n = p.length / 2; if (n < 2) continue;
    const sx = new Float32Array(n - 1), sy = new Float32Array(n - 1), sl = new Float32Array(n - 1), mx = new Float32Array(n), my = new Float32Array(n), cum = new Float32Array(n);
    for (let i = 0; i < n - 1; i++) { const dx = p[2 * i + 2] - p[2 * i], dy = p[2 * i + 3] - p[2 * i + 1], l = Math.hypot(dx, dy); sx[i] = -dy / l; sy[i] = dx / l; sl[i] = l; cum[i + 1] = cum[i] + l; }
    for (let i = 0; i < n; i++) { // mitred left normal at each vertex
      const a = Math.max(0, i - 1), b = Math.min(n - 2, i); let ax = sx[a] + sx[b], ay = sy[a] + sy[b]; const l = Math.hypot(ax, ay) || 1; ax /= l; ay /= l;
      const s = 1 / Math.max(0.5, ax * sx[b] + ay * sy[b]); mx[i] = ax * s; my[i] = ay * s;
    }
    const R = {id: id++, k, hw: ROAD_HW[k] ?? 1.6, p, n, sx, sy, sl, mx, my, cum, len: cum[n - 1]};
    for (let s = 0; s < n - 1; s++) {
      const e = R.hw + 4, x0 = Math.floor((Math.min(p[2 * s], p[2 * s + 2]) - e) / RCELL), x1 = Math.floor((Math.max(p[2 * s], p[2 * s + 2]) + e) / RCELL);
      const y0 = Math.floor((Math.min(p[2 * s + 1], p[2 * s + 3]) - e) / RCELL), y1 = Math.floor((Math.max(p[2 * s + 1], p[2 * s + 3]) + e) / RCELL);
      for (let cy = y0; cy <= y1; cy++) for (let cx = x0; cx <= x1; cx++) { const key = cx + ',' + cy; let c = roadIdx.get(key); if (!c) roadIdx.set(key, c = []); c.push([R, s]); }
    }
  }
  return roadIdx;
}
function roadSegs(gx0, gy0) { // road segments that touch the tile (with a margin)
  const I = roadIndex(); if (!I) return [];
  const out = [], seen = new Set(), m = 8;
  for (let cy = Math.floor((gy0 - m) / RCELL); cy <= Math.floor((gy0 + TS + m) / RCELL); cy++) for (let cx = Math.floor((gx0 - m) / RCELL); cx <= Math.floor((gx0 + TS + m) / RCELL); cx++) {
    for (const rs of I.get(cx + ',' + cy) || []) { const key = rs[0].id * 65536 + rs[1]; if (seen.has(key)) continue; seen.add(key);
      const [R, s] = rs, p = R.p, e = R.hw + m; if (Math.max(p[2 * s], p[2 * s + 2]) < gx0 - e || Math.min(p[2 * s], p[2 * s + 2]) > gx0 + TS + e || Math.max(p[2 * s + 1], p[2 * s + 3]) < gy0 - e || Math.min(p[2 * s + 1], p[2 * s + 3]) > gy0 + TS + e) continue;
      out.push(rs); }
  }
  return out;
}
// clearance to the nearest road edge at each 1 m vertex of the tile (negative = on the road)
function roadDist(segs, gx0, gy0) {
  const RD = new Float32Array(N1 * N1).fill(99);
  for (const [R, s] of segs) {
    const p = R.p, ax = p[2 * s], ay = p[2 * s + 1], dx = p[2 * s + 2] - ax, dy = p[2 * s + 3] - ay, l2 = dx * dx + dy * dy, e = R.hw + 4;
    const i0 = Math.max(0, Math.floor(Math.min(ax, ax + dx) - e - gx0)), i1 = Math.min(TS, Math.ceil(Math.max(ax, ax + dx) + e - gx0));
    const j0 = Math.max(0, Math.floor(Math.min(ay, ay + dy) - e - gy0)), j1 = Math.min(TS, Math.ceil(Math.max(ay, ay + dy) + e - gy0));
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const px = gx0 + i - ax, py = gy0 + j - ay, t = Math.min(1, Math.max(0, (px * dx + py * dy) / l2)), d = Math.hypot(px - t * dx, py - t * dy) - R.hw, v = j * N1 + i;
      if (d < RD[v]) RD[v] = d;
    }
  }
  return RD;
}
// road surface ribbons (left edge, centre, right edge per row, a row every ≤2 m), clipped to the tile so tiles meet exactly
function buildRoads(segs, gx0, gy0, H) {
  const P = [], RU = [], RA = [], idx = [];
  const hAt = (gx, gy) => { const lx = Math.min(TS, Math.max(0, gx - gx0)), lz = Math.min(TS, Math.max(0, gy - gy0)), i = Math.min(TS - 1, Math.floor(lx)), j = Math.min(TS - 1, Math.floor(lz)), fx = lx - i, fz = lz - j;
    return (H[j * N1 + i] * (1 - fx) + H[j * N1 + i + 1] * fx) * (1 - fz) + (H[(j + 1) * N1 + i] * (1 - fx) + H[(j + 1) * N1 + i + 1] * fx) * fz; };
  for (const [R, s] of segs) {
    const p = R.p, ax = p[2 * s], ay = p[2 * s + 1], dx = p[2 * s + 2] - ax, dy = p[2 * s + 3] - ay;
    let t0 = 0, t1 = 1; // Liang–Barsky clip to the tile square
    for (const [q, r] of [[-dx, ax - gx0], [dx, gx0 + TS - ax], [-dy, ay - gy0], [dy, gy0 + TS - ay]]) {
      if (q === 0) { if (r < 0) { t0 = 2; break; } continue; }
      const t = r / q; if (q < 0) { if (t > t0) t0 = t; } else if (t < t1) t1 = t;
    }
    if (t1 - t0 < 1e-4) continue;
    const steps = Math.max(1, Math.ceil(R.sl[s] * (t1 - t0) / 2)), base = P.length / 3; let ok = true;
    for (let q = 0; q <= steps; q++) {
      const t = t0 + (t1 - t0) * q / steps, cx = ax + dx * t, cy = ay + dy * t, nx = R.mx[s] * (1 - t) + R.mx[s + 1] * t, ny = R.my[s] * (1 - t) + R.my[s + 1] * t, a = R.cum[s] + R.sl[s] * t, end = Math.min(a, R.len - a);
      if (hAt(cx, cy) < Z0 + 0.3) ok = false; // bridges and fords: the map's bridge layer draws those
      for (const sd of [-1, 0, 1]) { const x = cx + nx * R.hw * sd, y = cy + ny * R.hw * sd; P.push(x - ox, hAt(x, y) + 0.05, y - oy); RU.push(sd * R.hw, a); RA.push(R.k, R.hw, end); }
    }
    if (!ok) { P.length = base * 3; RU.length = base * 2; RA.length = base * 3; continue; }
    for (let q = 0; q < steps; q++) for (let c = 0; c < 2; c++) { const a = base + q * 3 + c, b = a + 1, cc = a + 3, d = cc + 1; idx.push(a, b, cc, b, d, cc); }
  }
  if (!idx.length) return null;
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); geo.setAttribute('aRU', new THREE.Float32BufferAttribute(RU, 2)); geo.setAttribute('aRA', new THREE.Float32BufferAttribute(RA, 3));
  geo.setIndex(idx); geo.computeVertexNormals();
  if (geo.attributes.normal.getY(0) < 0) { for (let i = 0; i < idx.length; i += 3) { const t = idx[i + 1]; idx[i + 1] = idx[i + 2]; idx[i + 2] = t; } geo.setIndex(idx); geo.computeVertexNormals(); }
  return new THREE.Mesh(geo, roadMat());
}
let rMat = null;
const RU_ = {uRa: {value: null}, uRaA: {value: new THREE.Vector3(1, 1, 1)}, uRc: {value: null}, uRcA: {value: new THREE.Vector3(1, 1, 1)}};
function roadMat() {
  if (rMat) return rMat;
  const m = new THREE.MeshLambertMaterial({color: 0xffffff, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2});
  m.onBeforeCompile = sh => {
    sh.uniforms.uTint = U.uTint; sh.uniforms.uOrg = U.uOrg; Object.assign(sh.uniforms, RU_);
    sh.vertexShader = 'attribute vec2 aRU;\nattribute vec3 aRA;\nvarying vec2 vRU;\nvarying vec3 vRA;\nvarying vec3 vRW;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvRU = aRU; vRA = aRA; vRW = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = `varying vec2 vRU;\nvarying vec3 vRA;\nvarying vec3 vRW;\nuniform float uTint;\nuniform vec2 uOrg;\nuniform sampler2D uRa, uRc;\nuniform vec3 uRaA, uRcA;
float rh(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float rn(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(rh(i), rh(i + vec2(1.0, 0.0)), f.x), mix(rh(i + vec2(0.0, 1.0)), rh(i + vec2(1.0, 1.0)), f.x), f.y); }
float lineAt(float d, float w) { float aa = fwidth(d) + 0.002; return 1.0 - smoothstep(w - aa, w + aa, d); }
` + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
      float k = vRA.x, hw = vRA.y, u = vRU.x, a = vRU.y; vec2 wp = vRW.xz + uOrg;
      float n1 = rn(wp * 0.6), n2 = rn(wp * 2.7 + 3.1), n3 = rn(wp * 13.0);
      // paving: worn asphalt (lighter wheel tracks, darker repair patches) on classes 0–3, pale concrete on the small roads
      vec3 asph = vec3(0.105, 0.105, 0.11) * (0.82 + 0.25 * n1 + 0.12 * n2 + 0.12 * n3);
      asph *= 1.0 + 0.12 * exp(-pow((abs(u) - hw * 0.45) / 0.6, 2.0));
      asph *= mix(1.0, 0.75, step(0.8, rn(wp * 0.12 + 7.0)));
      asph *= texture2D(uRa, wp / 4.0).rgb / uRaA;
      vec3 conc = vec3(0.36, 0.35, 0.31) * (0.86 + 0.18 * n1 + 0.1 * n3) * texture2D(uRc, wp / 4.0).rgb / uRcA;
      vec3 c = k > 3.5 ? conc : asph;
      // markings (Japanese roads): white edge lines on the larger roads, yellow solid centre on main roads, white dashed on 1–2; faded near junctions
      float fade = smoothstep(hw + 1.0, hw + 6.0, vRA.z) * (0.7 + 0.3 * n2);
      float edge = k < 2.5 ? lineAt(abs(abs(u) - (hw - 0.45)), 0.075) : 0.0;
      float cen = k < 2.5 ? lineAt(abs(u), 0.075) * (k < 0.5 ? 1.0 : step(fract(a / 10.0), 0.5)) : 0.0;
      c = mix(c, vec3(0.72, 0.72, 0.7), edge * fade);
      c = mix(c, k < 0.5 ? vec3(0.8, 0.42, 0.03) : vec3(0.72, 0.72, 0.7), cen * fade);
      // dusty, sandy road edges
      c = mix(c, vec3(0.28, 0.23, 0.16), smoothstep(hw - 0.5, hw, abs(u)) * (0.35 + 0.3 * n2));
      diffuseColor.rgb = mix(c, vec3(1.0, 0.55, 0.15), 0.35 * uTint);`);
  };
  return (rMat = m);
}

// ---------- land cover from the aerial photo colour (1 m pixels of the tile window) ----------
// green → grass / vegetation, red-brown → bare field soil (Ishigaki's red マージ soils), grey and unsaturated → paved
// (dark: asphalt, light: concrete), very bright and pale → white coral gravel / sand. Softened with a 5 m box.
// The photo colour itself stays the ground colour; the class only picks the texture tile and how rough the ground is.
function landCover(ph) {
  if (!ph) return null;
  const n = WW * WW, W = new Float32Array(n * 5);
  for (let i = 0; i < n; i++) {
    let c = 0;
    if (ph[i * 4 + 3] > 128) {
      const r = ph[i * 4], g = ph[i * 4 + 1], b = ph[i * 4 + 2], lum = (r + g + b) / 3, sat = Math.max(r, g, b) - Math.min(r, g, b);
      if (lum > 185 && sat < 40) c = 4;
      else if (sat < 16 && lum > 70) c = lum < 115 ? 2 : 3;
      else if (r > g + 6 && r > b + 25) c = 1;
    }
    W[c * n + i] = 1;
  }
  for (let c = 0; c < 5; c++) boxBlur(W.subarray(c * n, c * n + n), WW, 2);
  return W;
}

// ---------- one near tile ----------
function tileKey(ti, tj) { return ti + ',' + tj; }
function buildTile(ti, tj) {
  const gx0 = ti * TS, gy0 = tj * TS, x0 = gx0 - MG, y0 = gy0 - MG;
  const sd = coastDist(x0, y0);
  // measured base, coast-corrected, on the whole window (needed by the photo classifier)
  const hb = new Float32Array(WW * WW), sandy = new Float32Array(WW * WW), ph0 = photoRaster(x0, y0);
  // sand beach or not, per pixel on the land side of the coast (bright and pale in the photo, else the 20 m satellite colour), then smoothed
  if (sd) {
    for (let y = 0; y < WW; y++) for (let x = 0; x < WW; x++) {
      const i = y * WW + x; if (!(sd[i] > -5 && sd[i] < 45)) continue;
      let isSand;
      if (ph0 && ph0[i * 4 + 3] > 128) { const r = ph0[i * 4], g = ph0[i * 4 + 1], bb = ph0[i * 4 + 2], lum = (r + g + bb) / 3; isSand = lum > 150 && Math.max(r, g, bb) - Math.min(r, g, bb) < 60; }
      else { const lc = L && L.landColor(x0 + x + 0.5, y0 + y + 0.5), lum = lc ? (lc[0] + lc[1] + lc[2]) / 3 : 120; isSand = lum > 150; }
      sandy[i] = isSand ? 1 : 0;
    }
    boxBlur(sandy, WW, 6);
  }
  for (let y = 0; y < WW; y++) for (let x = 0; x < WW; x++) {
    const gx = x0 + x + 0.5, gy = y0 + y + 0.5, i = y * WW + x; let b = baseH(gx, gy);
    if (sd) b = shore(b, sd[i], sandy[i]);
    hb[i] = b;
  }
  const aca = acaRaster(x0, y0);
  const pc = imgFix ? photoClasses(ph0, hb, photoModel(gx0, gy0)) : null;
  const W = blurClasses(aca, pc, 3);
  const wf = intertidal && whiteFlags(ph0, WW, x0, y0, 1), surf = wf ? surfGate(wf, WW, i => hb[i], aca, 6, 3, sd) : null;
  const segs = roadSegs(gx0, gy0), RD = roadDist(segs, gx0, gy0), lcw = landCover(ph0);
  const n = N1 * N1, P = new Float32Array(n * 3), C = new Float32Array(n * 3), MW = new Float32Array(n * MS), H = new Float32Array(n), HW = new Float32Array(n), K = new Uint8Array(n), WG = new Float32Array(n * NC);
  for (let j = 0; j < N1; j++) for (let i = 0; i < N1; i++) {
    const v = j * N1 + i, gx = gx0 + i, gy = gy0 + j, x = MG + i, y = MG + j, wi = Math.min(WW - 1, y) * WW + Math.min(WW - 1, x);
    let h = hb[wi], r, g, b;
    const onLand = h > Z0 + 0.2 && (!sd || sd[wi] > 0);
    let wet = wetAt(gx, gy);
    if (wet === 1 && h > Z0 + 2.5) wet = 0; // a mangrove cell on higher ground (10 m raster edge): keep the land height
    if (onLand || wet === 1) {
      // land: soft generated bumps; beach strip: sand; mangrove: low mud flat near the tide
      // roads (and their shoulders) and paved ground are smooth, fields a little rough, the rest gently uneven
      const pv = lcw ? lcw[2 * WW * WW + wi] + lcw[3 * WW * WW + wi] : 0, rf = Math.min(1, Math.max(0, RD[v] / 2.5)) * (1 - 0.9 * pv) * (lcw ? 1 - 0.5 * lcw[WW * WW + wi] : 1);
      h += (fbm(gx / 9, gy / 9, 3) * (0.35 - 0.2 * sandy[wi]) + fbm(gx / 1.3, gy / 1.3, 2) * 0.04) * rf;
      const lc = L && L.landColor(gx, gy) || [150, 140, 100], k = 0.9 + fbm(gx / 3, gy / 3, 2) * 0.12;
      [r, g, b] = lc.map(c => c * k);
      let tb = 0; if (sandy[wi] > 0.05 && sd && sd[wi] < 35) { tb = (1 - sd[wi] / 35) * sandy[wi]; r += (236 - r) * tb; g += (224 - g) * tb; b += (188 - b) * tb; }
      MW[v * MS + 6] = tb;
      if (lcw) { for (let c = 0; c < 5; c++) MW[v * MS + LC_SLOT[c]] = lcw[c * WW * WW + wi] * (1 - tb); } else MW[v * MS + 7] = 1 - tb;
      if (wet === 1) { const t = Math.min(1, Math.max(0, (Z0 + 2.5 - h) / 1.5)); h += (Math.min(Math.max(h, Z0 - 0.4), Z0 + 0.9) - h) * t + fbm(gx / 2, gy / 2, 2) * 0.1; r = 92; g = 80; b = 60; MW.fill(0, v * MS, v * MS + MS); MW[v * MS + 5] = 1; }
      K[v] = wet === 1 ? 8 : RD[v] < 0.3 ? 10 : 7;
    } else {
      let dsum = 0, cr0 = 0, cg0 = 0, cb0 = 0, best = 6, bw = 0;
      for (let c = 0; c < NC; c++) { const w = W[wi * NC + c]; WG[v * NC + c] = w; if (w < 0.02) continue; dsum += w * detail(c, gx, gy); cr0 += w * SEA_COL[c][0]; cg0 += w * SEA_COL[c][1]; cb0 += w * SEA_COL[c][2]; if (w > bw) { bw = w; best = c; } }
      const fade = Math.min(1, Math.max(0.3, 1.2 - Math.max(0, -h - 25) / 30)); // keep relief moderate in deep water
      h += dsum * fade;
      if (h > Z0 + 0.3) h = Z0 + 0.3 - (h - Z0 - 0.3) * 0.2; // reef tops just break the surface at most
      const k = 0.88 + fbm(gx / 2.5, gy / 2.5, 2) * 0.14 + (best === 0 ? (vnoise(gx * 1.3, gy * 1.3) - 0.5) * 0.25 : 0);
      r = cr0 * k; g = cg0 * k; b = cb0 * k; K[v] = best;
      if (surf && surf[wi] > 0.02) { h = surfH(h, surf[wi], gx, gy); if (surf[wi] > 0.3) K[v] = 11; }
      const o = wi * NC; MW[v * MS] = W[o + 2] + W[o + 5] + W[o + 6] * 0.5; MW[v * MS + 1] = W[o]; MW[v * MS + 2] = W[o + 3]; MW[v * MS + 3] = W[o + 1] + W[o + 6] * 0.5; MW[v * MS + 4] = W[o + 4];
    }
    if (capInfo && capInfo.cells.size) { let lo = Infinity; for (let a = -2; a <= 2; a++) for (let b = -2; b <= 2; b++) { const c = capInfo.cells.get((gx + a) + ',' + (gy + b)); if (c !== undefined && c < lo) lo = c; } if (lo < Infinity) { h = Math.min(h, lo - 0.25); K[v] = 9; HW[v] = lo + 0.03; } }
    H[v] = h; if (K[v] !== 9) HW[v] = h; P[v * 3] = gx - ox; P[v * 3 + 1] = h; P[v * 3 + 2] = gy - oy;
    C[v * 3] = srgb(r); C[v * 3 + 1] = srgb(g); C[v * 3 + 2] = srgb(b);
  }
  // mesh + skirt (hides the seam to the far terrain)
  const idx = [];
  for (let j = 0; j < TS; j++) for (let i = 0; i < TS; i++) { const a = j * N1 + i, b2 = a + 1, c = a + N1, d = c + 1; idx.push(a, c, b2, b2, c, d); }
  const edge = []; for (let i = 0; i < N1; i++) edge.push(i); for (let j = 1; j < N1; j++) edge.push(j * N1 + TS); for (let i = TS - 1; i >= 0; i--) edge.push(TS * N1 + i); for (let j = TS - 1; j > 0; j--) edge.push(j * N1);
  const P2 = new Float32Array((n + edge.length) * 3), C2 = new Float32Array((n + edge.length) * 3), M2 = new Float32Array((n + edge.length) * MS); P2.set(P); C2.set(C); M2.set(MW);
  edge.forEach((v, k) => { P2[(n + k) * 3] = P[v * 3]; P2[(n + k) * 3 + 1] = P[v * 3 + 1] - 1.5; P2[(n + k) * 3 + 2] = P[v * 3 + 2]; C2.set(C.subarray(v * 3, v * 3 + 3), (n + k) * 3); M2.set(MW.subarray(v * MS, v * MS + MS), (n + k) * MS); });
  for (let k = 0; k < edge.length; k++) { const a = edge[k], b2 = edge[(k + 1) % edge.length], c = n + k, d = n + (k + 1) % edge.length; idx.push(a, b2, c, b2, d, c); }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(P2, 3)); geo.setAttribute('color', new THREE.BufferAttribute(C2, 3)); const IB = new THREE.InterleavedBuffer(M2, MS); geo.setAttribute('aW0', new THREE.InterleavedBufferAttribute(IB, 4, 0)); geo.setAttribute('aW1', new THREE.InterleavedBufferAttribute(IB, 4, 4)); geo.setAttribute('aW2', new THREE.InterleavedBufferAttribute(IB, 4, 8));
  geo.setIndex(idx); geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, groundMat()); mesh.receiveShadow = true;
  const road = segs.length ? buildRoads(segs, gx0, gy0, H) : null; if (road) road.receiveShadow = true;
  const GW = new Float32Array(n); for (let v = 0; v < n; v++) GW[v] = MW[v * MS + 7];
  const T = {ti, tj, mesh, road, segs, RD, GW, H, HW, K, WG, objs: null, grass: null, ring: 99};
  scene.add(mesh); if (road) scene.add(road);
  return T;
}
const srgb = c => { c = Math.max(0, Math.min(255, c)) / 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };

// ground material: vertex colours, with the aerial photo mixed in where there is one (fading with depth),
// generated texture tiles per seabed class (data/v3/gen/*.png, optional) and the "generated" tint for the near tiles.
// Two materials share the uniforms: near tiles (1 m, generated detail, define GEN) and the far terrain (measured only).
const TEX = ['sand', 'reef', 'rubble', 'rock', 'seagrass', 'mud', 'beach', 'grass', 'field_soil', 'asphalt', 'concrete_road', 'coral_gravel'];
const MS = 12; // per-vertex texture weights (one per TEX entry)
const LC_SLOT = [7, 8, 9, 10, 11]; // land cover → TEX slot: grass, soil, asphalt, concrete, gravel
let gMat = null, fMat = null;
const U = {uOrg: {value: new THREE.Vector2()}, uPhL: {value: null}, uPhH: {value: null}, uEL: {value: 1}, uEH: {value: 1}, uTide: {value: tide}, uMix: {value: 0.75}, uT: {value: 0}, uTint: {value: 0}, uRip: {value: 1}};
TEX.forEach((_, i) => { U['uX' + i] = {value: null}; U['uA' + i] = {value: new THREE.Vector3(1, 1, 1)}; });
function makeGround(gen) {
  const m = new THREE.MeshLambertMaterial({vertexColors: true});
  if (gen) m.defines = {GEN: 1};
  m.userData.U = U;
  m.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = 'attribute vec4 aW0, aW1, aW2;\nvarying vec4 vW0, vW1, vW2;\nvarying vec3 vW;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvW = (modelMatrix * vec4(transformed, 1.0)).xyz; vW0 = aW0; vW1 = aW1; vW2 = aW2;');
    sh.fragmentShader = `varying vec3 vW;\nvarying vec4 vW0, vW1, vW2;\nuniform sampler2D uPhL, uPhH;\nuniform float uEL, uEH, uTide, uMix, uT, uTint, uRip;
uniform vec2 uOrg;
${TEX.map((_, i) => `uniform sampler2D uX${i}; uniform vec3 uA${i};`).join('\n')}
float caus(vec2 p, float t) { vec2 q = p + vec2(sin(p.y * 1.3 + t), cos(p.x * 1.1 - t * 0.8)); float v = sin(q.x * 2.1) + sin(q.y * 2.3) + sin((q.x + q.y) * 1.7 + t); return pow(max(0.0, 1.0 - abs(v) * 0.6), 3.0); }
` + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
      vec2 tl = vec2((vW.x + uEL) / (2.0 * uEL), 1.0 - (vW.z + uEL) / (2.0 * uEL));
      vec2 th = vec2((vW.x + uEH) / (2.0 * uEH), 1.0 - (vW.z + uEH) / (2.0 * uEH));
      vec4 pl = (tl.x > 0.0 && tl.x < 1.0 && tl.y > 0.0 && tl.y < 1.0) ? texture2D(uPhL, tl) : vec4(0.0);
      vec4 ph = (th.x > 0.0 && th.x < 1.0 && th.y > 0.0 && th.y < 1.0) ? texture2D(uPhH, th) : vec4(0.0);
      vec4 p = mix(pl, ph, ph.a);
      float under = clamp((uTide - vW.y) / 5.0, 0.0, 1.0);
      float k = uMix * step(0.5, p.a) * (1.0 - 0.85 * under);
      // the photo of the shallows already contains the water colour: lift it back toward the bottom colour a bit
      vec3 pc = p.rgb * mix(1.0, 1.35, under);
      diffuseColor.rgb = mix(diffuseColor.rgb, pc, k);
#ifdef GEN
      // generated fine detail below the 1 m mesh. Texture tiles (4 m, normalised by their mean colour so the
      // measured colour stays) where they exist, else procedural sand ripples and reef mottling
      // two samplings of each tile (4 m, and 5.3 m turned by 37°) blended by a slow noise, so the repeat is not seen
      vec2 wg = vW.xz + uOrg; // map-anchored, so the pattern does not jump when the scene origin moves
      vec2 tu = wg / 4.0, tu2 = mat2(0.8, -0.6, 0.6, 0.8) * wg / 5.3 + 0.37;
      float bl = smoothstep(0.3, 0.7, 0.5 + 0.5 * sin(wg.x * 0.071 + sin(wg.y * 0.053) * 2.0) * sin(wg.y * 0.083 + sin(wg.x * 0.047) * 2.0) * 1.6);
      vec3 det = vec3(0.0); float ws = 0.0;
      ${TEX.map((_, i) => `{ float w = ${['vW0', 'vW1', 'vW2'][i >> 2]}.${'xyzw'[i % 4]}; if (w > 0.01) { det += w * mix(texture2D(uX${i}, tu).rgb, texture2D(uX${i}, tu2).rgb, bl) / uA${i}; ws += w; } }`).join('\n      ')}
      diffuseColor.rgb *= det + (1.0 - min(ws, 1.0));
      float rp = dot(vW.xz, vec2(0.83, 0.55)) * 7.2 + sin(vW.x * 0.31 + vW.z * 0.17) * 2.0 + sin(vW.z * 0.9 - vW.x * 0.2) * 0.8;
      diffuseColor.rgb *= 1.0 + 0.13 * sin(rp) * vW0.x * uRip;
      float mt = sin(vW.x * 3.1 + sin(vW.z * 2.3)) * sin(vW.z * 2.7 + sin(vW.x * 1.9));
      diffuseColor.rgb *= 1.0 + 0.18 * mt * (vW0.y + vW0.w) * uRip;
      // "show what was generated": the 1 m ground is estimated, tint it
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0, 0.55, 0.15), 0.35 * uTint);
#endif
      float dep = uTide - vW.y;
      if (dep > 0.0) diffuseColor.rgb += vec3(0.55, 0.65, 0.6) * caus(vW.xz * 0.9, uT * 0.9) * 0.35 * exp(-dep / 7.0);`);
  };
  return m;
}
function groundMat() { return gMat || (gMat = makeGround(true)); }
function farMat() { return fMat || (fMat = makeGround(false)); }
// optional generated texture tiles (Antigravity / Nano Banana, data/v3/gen/<name>.png): plain files
let texTried = false;
async function loadTextures() {
  if (texTried) return; texTried = true;
  const white = blankTex(255); let any = false;
  await Promise.all(TEX.map(async (name, i) => {
    U['uX' + i].value = white;
    try {
      const r = await fetch('data/v3/gen/' + name + '.webp'); if (!r.ok) return;
      const bmp = await createImageBitmap(await r.blob()), c = cvs(64, 64), g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(bmp, 0, 0, 64, 64);
      const d = g.getImageData(0, 0, 64, 64).data, a = [0, 0, 0]; for (let k = 0; k < d.length; k += 4) for (let q = 0; q < 3; q++) a[q] += srgb(d[k + q]);
      U['uA' + i].value.set(...a.map(v => Math.max(0.02, v / 4096)));
      const t = new THREE.Texture(bmp); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.needsUpdate = true;
      U['uX' + i].value = t; any = true; if (name === 'sand') U.uRip.value = 0.3;
    } catch (e) { /* not there: procedural detail only */ }
  }));
  for (const [name, t, m] of [['asphalt', 'uRa', 'uRaA'], ['concrete_road', 'uRc', 'uRcA']]) { RU_[t].value = white; const r = await genTex(name); if (r) { RU_[t].value = r.t; RU_[m].value.copy(r.mean); any = true; } }
  window.__wvTex = any;
}
async function genTex(name) { // a generated seamless tile and its mean (linear) colour, or null
  try {
    const r = await fetch('data/v3/gen/' + name + '.webp'); if (!r.ok) return null;
    const bmp = await createImageBitmap(await r.blob()), c = cvs(64, 64), g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(bmp, 0, 0, 64, 64);
    const d = g.getImageData(0, 0, 64, 64).data, a = [0, 0, 0]; for (let k = 0; k < d.length; k += 4) for (let q = 0; q < 3; q++) a[q] += srgb(d[k + q]);
    const t = new THREE.Texture(bmp); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.needsUpdate = true;
    return {t, mean: new THREE.Vector3(...a.map(v => Math.max(0.02, v / 4096)))};
  } catch (e) { return null; }
}
function setPhotoUniforms() {
  U.uOrg.value.set(((ox % 2120) + 2120) % 2120, ((oy % 2120) + 2120) % 2120);
  const blank = blankTex();
  U.uPhL.value = photo.lo ? photo.lo.tex : blank; U.uEL.value = photo.lo ? photo.lo.E : 1;
  U.uPhH.value = photo.hi ? photo.hi.tex : blank; U.uEH.value = photo.hi ? photo.hi.E : 1;
}
const blanks = {}; const blankTex = (v = 0) => blanks[v] || (blanks[v] = Object.assign(new THREE.DataTexture(new Uint8Array([v, v, v, v]), 1, 1), {needsUpdate: true}));

// ---------- objects ----------
const G = {};
function mergeGeos(list) {
  const geos = list.map(g => g.index ? g.toNonIndexed() : g);
  let n = 0; for (const g of geos) n += g.attributes.position.count;
  const P = new Float32Array(n * 3), Nn = new Float32Array(n * 3); let o = 0;
  for (const g of geos) { P.set(g.attributes.position.array, o * 3); Nn.set(g.attributes.normal.array, o * 3); o += g.attributes.position.count; }
  const m = new THREE.BufferGeometry(); m.setAttribute('position', new THREE.BufferAttribute(P, 3)); m.setAttribute('normal', new THREE.BufferAttribute(Nn, 3)); return m;
}
function geos() {
  if (G.ready) return G;
  // branching coral (Acropora-like): a bush of tapering branches
  const br = []; for (let k = 0; k < 7; k++) { const a = k / 7 * Math.PI * 2, t = 0.35 + (k % 3) * 0.2, h = 0.5 + (k % 4) * 0.12;
    const c = new THREE.CylinderGeometry(0.025, 0.06, h, 4, 1, true); c.translate(0, h / 2, 0); c.rotateZ(t); c.rotateY(a); br.push(c);
    const c2 = new THREE.CylinderGeometry(0.02, 0.045, h * 0.6, 4, 1, true); c2.translate(0, h * 0.3, 0); c2.rotateZ(-t * 0.6); c2.translate(Math.sin(t) * h * 0.6, Math.cos(t) * h * 0.8, 0); c2.rotateY(a + 0.4); br.push(c2); }
  G.branch = mergeGeos(br);
  // table coral: a stalk and a wide flat plate
  const st = new THREE.CylinderGeometry(0.08, 0.12, 0.4, 6); st.translate(0, 0.2, 0);
  const pl = new THREE.CylinderGeometry(1, 0.85, 0.08, 14, 1); pl.translate(0, 0.44, 0);
  G.table = mergeGeos([st, pl]);
  // massive coral (Porites-like): a lumpy dome
  const ms = new THREE.IcosahedronGeometry(1, 1), mp = ms.attributes.position;
  for (let i = 0; i < mp.count; i++) { const x = mp.getX(i), y = mp.getY(i), z = mp.getZ(i), f = 1 + (vnoise(x * 3 + 7, z * 3 + y * 2) - 0.5) * 0.35; mp.setXYZ(i, x * f, Math.max(y, -0.2) * f * 0.7, z * f); }
  ms.computeVertexNormals(); G.massive = ms;
  // soft coral / sea fan: a flat fan
  const fan = new THREE.CircleGeometry(0.45, 10, 0, Math.PI); fan.rotateX(0); fan.translate(0, 0.05, 0); G.fan = fan;
  // rock: a jittered dodecahedron
  const rk = new THREE.DodecahedronGeometry(1, 1), rp = rk.attributes.position;
  for (let i = 0; i < rp.count; i++) { const x = rp.getX(i), y = rp.getY(i), z = rp.getZ(i), f = 0.8 + vnoise(x * 2.1 + 3, y * 2.3 + z * 1.7) * 0.4; rp.setXYZ(i, x * f, y * f * 0.6, z * f); }
  rk.computeVertexNormals(); G.rock = rk;
  // seagrass clump: crossed tapering blades
  const bl = []; for (let k = 0; k < 5; k++) { const g = new THREE.PlaneGeometry(0.012, 0.35, 1, 2), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const y = p.getY(i) + 0.175, t = y / 0.35; p.setXYZ(i, p.getX(i) * (1 - t * 0.7) + t * t * 0.06, y, 0); }
    g.rotateY(k / 5 * Math.PI + 0.3); g.translate(Math.cos(k * 2.1) * 0.05, 0, Math.sin(k * 2.1) * 0.05); g.computeVertexNormals(); bl.push(g); }
  G.grass = mergeGeos(bl);
  // land grass tuft: three crossed tapering blades, one segment each (light: 6 triangles)
  const lb = []; for (let k = 0; k < 4; k++) { const g = new THREE.PlaneGeometry(0.035, 0.22, 1, 1), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const y = p.getY(i) + 0.11, t = y / 0.22; p.setXYZ(i, p.getX(i) * (1 - t * 0.9) + t * t * 0.06, y, 0); }
    g.rotateY(k / 4 * Math.PI * 2 + 0.4); g.translate(Math.cos(k * 1.9) * 0.04, 0, Math.sin(k * 1.9) * 0.04); g.computeVertexNormals(); lb.push(g); }
  G.lgrass = mergeGeos(lb);
  // mangrove: prop roots arching from the trunk into the mud, trunk, and a crown of leaf blobs
  const rt = []; for (let k = 0; k < 7; k++) { const a = k / 7 * Math.PI * 2, r = 0.9 + (k % 3) * 0.25;
    const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, 1.4, 0), new THREE.Vector3(Math.cos(a) * r * 0.5, 1.3, Math.sin(a) * r * 0.5), new THREE.Vector3(Math.cos(a) * r, -0.1, Math.sin(a) * r));
    rt.push(new THREE.TubeGeometry(curve, 5, 0.04, 3, false)); }
  const tr = new THREE.CylinderGeometry(0.1, 0.13, 2.6, 6); tr.translate(0, 2.2, 0); rt.push(tr);
  G.mgWood = mergeGeos(rt);
  const lv = []; for (let k = 0; k < 4; k++) { const s = new THREE.IcosahedronGeometry(0.9 - k * 0.08, 0); s.scale(1.2, 0.7, 1.2); s.translate(Math.cos(k * 1.7) * 0.7, 3.4 + (k % 2) * 0.4, Math.sin(k * 1.7) * 0.7); lv.push(s); }
  G.mgLeaf = mergeGeos(lv);
  // land tree
  const tt = new THREE.CylinderGeometry(0.12, 0.18, 1, 6); tt.translate(0, 0.5, 0); G.trunk = tt;
  // crown: a cluster of irregular leaf lobes, darker underneath and inside (vertex colours × instance colour)
  { const lobes = [[0, 0, 0, 0.85], [0.55, 0.05, 0.1, 0.62], [-0.5, 0.1, 0.25, 0.6], [0.1, 0.0, -0.58, 0.6], [-0.2, 0.12, 0.55, 0.55], [0.05, 0.48, 0.05, 0.6], [0.45, 0.38, -0.3, 0.45], [-0.42, 0.35, -0.2, 0.45]];
    const P = [], Nn = [], Cc = [];
    for (const [lx, ly, lz, lr] of lobes) { const ge0 = new THREE.IcosahedronGeometry(lr, 2), ge = ge0.index ? ge0.toNonIndexed() : ge0, p = ge.attributes.position;
      for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), f = 1 + (vnoise(x * 4 + lx * 9, y * 4 + z * 3 + ly * 7) - 0.5) * 0.45; p.setXYZ(i, x * f + lx, y * f * 0.85 + ly, z * f + lz); }
      ge.computeVertexNormals();
      for (let i = 0; i < p.count; i++) { P.push(p.getX(i), p.getY(i), p.getZ(i)); Nn.push(ge.attributes.normal.getX(i), ge.attributes.normal.getY(i), ge.attributes.normal.getZ(i)); const y = p.getY(i), sh = 0.55 + 0.45 * Math.min(1, Math.max(0, (y + 0.7) / 1.4)), sp = 0.9 + vnoise(p.getX(i) * 11, p.getZ(i) * 11 + y * 7) * 0.2; Cc.push(sh * sp, sh * sp * 1.02, sh * sp * 0.9); } }
    const cg = new THREE.BufferGeometry(); cg.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); cg.setAttribute('normal', new THREE.Float32BufferAttribute(Nn, 3)); cg.setAttribute('color', new THREE.Float32BufferAttribute(Cc, 3)); G.crown = cg; }
  // concrete utility pole with a crossarm
  const pc = new THREE.CylinderGeometry(0.12, 0.17, 11, 7); pc.translate(0, 5.5, 0); const pa = new THREE.BoxGeometry(1.7, 0.1, 0.1); pa.translate(0, 10.3, 0);
  const pt = new THREE.CylinderGeometry(0.22, 0.22, 0.8, 8); pt.translate(0.3, 8.6, 0); G.pole = mergeGeos([pc, pa]); G.trans = pt;
  G.mat = {
    coral: new THREE.MeshLambertMaterial({color: 0xffffff, side: THREE.DoubleSide}), rock: new THREE.MeshLambertMaterial({color: 0xffffff}),
    grass: new THREE.MeshLambertMaterial({color: 0xffffff, side: THREE.DoubleSide}), fan: new THREE.MeshLambertMaterial({color: 0xffffff, side: THREE.DoubleSide}),
    wood: new THREE.MeshLambertMaterial({color: 0x6b5236}), pole: new THREE.MeshLambertMaterial({color: 0xffffff}), wire: new THREE.LineBasicMaterial({color: 0x1c1c1c}), bark: new THREE.MeshLambertMaterial({color: 0xffffff}), leaf: new THREE.MeshLambertMaterial({color: 0xffffff}), crown: new THREE.MeshLambertMaterial({color: 0xffffff, vertexColors: true}),
  };
  // seagrass sways a little
  G.mat.grass.onBeforeCompile = sh => { sh.uniforms.uT = G.uT; sh.vertexShader = 'uniform float uT;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nfloat sw = position.y * position.y * 1.2; vec4 wp = instanceMatrix * vec4(0.,0.,0.,1.); transformed.x += sin(uT * 1.3 + wp.x * 0.7 + wp.z * 0.4) * sw * 0.35; transformed.z += cos(uT * 1.1 + wp.z * 0.6) * sw * 0.2;'); };
  G.uT = {value: 0};
  G.ready = true; return G;
}
const CORAL_COL = [0x8a6a4a, 0xc9b48a, 0x9a6aa0, 0x6f8fb8, 0x7d8a58, 0xc58a8a, 0xb89a5a, 0x5f9a8a];
function hgtT(T, lx, lz, walk) { // bilinear height inside a tile (local metres 0..64); walk: the surface to stand on (filmed ground wins)
  const i = Math.min(TS - 1, Math.max(0, Math.floor(lx))), j = Math.min(TS - 1, Math.max(0, Math.floor(lz))), fx = lx - i, fz = lz - j, H = walk ? T.HW : T.H;
  const a = H[j * N1 + i], b = H[j * N1 + i + 1], c = H[(j + 1) * N1 + i], d = H[(j + 1) * N1 + i + 1];
  return (a * (1 - fx) + b * fx) * (1 - fz) + (c * (1 - fx) + d * fx) * fz;
}
function inst(geo, mat, list, col) {
  if (!list.length) return null;
  const m = new THREE.InstancedMesh(geo, mat, list.length), M = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), c = new THREE.Color();
  list.forEach((o, k) => { e.set(o.rx || 0, o.ry || 0, o.rz || 0); q.setFromEuler(e); M.compose(new THREE.Vector3(o.x, o.y, o.z), q, new THREE.Vector3(o.sx, o.sy, o.sz)); m.setMatrixAt(k, M); c.setHex(o.c ?? col ?? 0xffffff); if (o.l) c.offsetHSL(0, 0, o.l); m.setColorAt(k, c); });
  m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true;
  return m;
}
// utility poles and wires along the larger roads (one side, every 35 m): very much part of Ishigaki's roadsides
const POLE_D = 35;
function poleAt(R, m) {
  let s = 0; while (s < R.n - 2 && R.cum[s + 1] < m) s++;
  const t = (m - R.cum[s]) / R.sl[s], o = R.hw + 0.9;
  return {x: R.p[2 * s] + (R.p[2 * s + 2] - R.p[2 * s]) * t + R.sx[s] * o, y: R.p[2 * s + 1] + (R.p[2 * s + 3] - R.p[2 * s + 1]) * t + R.sy[s] * o, nx: R.sx[s], ny: R.sy[s]};
}
function poles(T) {
  if (!T.segs || !T.segs.length) return null;
  const gx0 = T.ti * TS, gy0 = T.tj * TS, list = [], tr = [], W = [], done = new Set();
  for (const [R, s] of T.segs) {
    if (R.k > 3) continue;
    const ph = hash(R.id, 77) * POLE_D;
    for (let m = Math.ceil((R.cum[s] - ph) / POLE_D) * POLE_D + ph; m < R.cum[s + 1]; m += POLE_D) {
      const key = R.id + ':' + Math.round(m); if (m < 0 || done.has(key)) continue; done.add(key);
      const a = poleAt(R, m); if (a.x < gx0 || a.x >= gx0 + TS || a.y < gy0 || a.y >= gy0 + TS) continue;
      const v = Math.round(a.y - gy0) * N1 + Math.round(a.x - gx0); if ((T.K[v] !== 7 && T.K[v] !== 10) || capFoot(a.x, a.y)) continue;
      const by = baseH(a.x, a.y); if (by < Z0 + 0.5) continue;
      const o = {x: a.x - ox, y: by - 0.4, z: a.y - oy, sx: 1, sy: 1, sz: 1, ry: Math.atan2(-a.ny, a.nx), c: 0x9c9a92, l: (hash(R.id, Math.round(m)) - 0.5) * 0.06};
      list.push(o); if (hash(Math.round(m), R.id) < 0.2) tr.push({...o, c: 0x7f8a86});
      if (m + POLE_D > R.len) continue;
      const b = poleAt(R, m + POLE_D), bh = baseH(b.x, b.y); if (bh < Z0 + 0.5) continue;
      for (const f of [-0.75, 0, 0.75]) { // three sagging wires
        const p0 = [a.x + a.nx * f - ox, by + 9.95, a.y + a.ny * f - oy], p1 = [b.x + b.nx * f - ox, bh + 9.95, b.y + b.ny * f - oy];
        let prev = p0;
        for (let q = 1; q <= 8; q++) { const t = q / 8, sg = 0.55 * 4 * t * (1 - t), cur = [p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t - sg, p0[2] + (p1[2] - p0[2]) * t]; W.push(...prev, ...cur); prev = cur; }
      }
    }
  }
  if (!list.length) return null;
  const g = new THREE.Group(); g.add(inst(G.pole, G.mat.pole, list)); if (tr.length) g.add(inst(G.trans, G.mat.pole, tr));
  if (W.length) { const wg = new THREE.BufferGeometry(); wg.setAttribute('position', new THREE.Float32BufferAttribute(W, 3)); g.add(new THREE.LineSegments(wg, G.mat.wire)); }
  T.counts = T.counts || {}; return g;
}
function buildObjects(T, withGrass) {
  geos();
  const gx0 = T.ti * TS, gy0 = T.tj * TS, L1 = {branch: [], table: [], massive: [], fan: [], rock: [], mgW: [], mgL: [], trunk: [], crown: [], grass: [], lgrass: []};
  for (let j = 0; j < TS; j++) for (let i = 0; i < TS; i++) {
    const gx = gx0 + i, gy = gy0 + j, v = j * N1 + i, k = T.K[v], h = T.H[v], r = hash(gx * 3 + 1, gy * 7 + 2), r2 = hash(gx + 91, gy - 37), r3 = hash(gx - 13, gy + 57);
    if (k === 9 || capFoot(gx, gy)) continue;
    const px = i + r2, pz = j + r3, x = gx0 + px - ox, z = gy0 + pz - oy, y = hgtT(T, px, pz), depth = tide - y;
    if (k === 8) { // mangrove
      if (r < 0.04) { const s = 0.7 + r2 * 0.6, ry = r3 * 6.28; L1.mgW.push({x, y: y - 0.1, z, sx: s, sy: s, sz: s, ry}); L1.mgL.push({x, y: y - 0.1, z, sx: s, sy: s, sz: s, ry, c: 0x2f5a2a, l: (r2 - 0.5) * 0.08}); }
      continue;
    }
    if (k === 10) continue;
    if (k === 7) { // land: trees from the canopy-height layer (10 m cells)
      if (i % 5 === 0 && j % 5 === 0 && T.RD[v] > 1.5) { const th = treeAt(gx, gy); if (th > 1.5 && r < 0.55) { const s = Math.min(th, 18); L1.trunk.push({x, y, z, sx: 1 + s / 25, sy: s * 0.5, sz: 1 + s / 25, c: 0x8a7050}); L1.crown.push({x, y: y + s * 0.62, z, sx: s * 0.3 + 1.2, sy: s * 0.26 + 0.9, sz: s * 0.3 + 1.2, ry: r3 * 6, c: [0x4a7f36, 0x5b8f3c, 0x3f7434, 0x6a9442, 0x557a30][Math.floor(r2 * 5)], l: (r2 - 0.5) * 0.12}); } }
      // grass blades on grassy ground near the walker (not on roads and paved ground)
      if (withGrass && T.GW[v] > 0.45 && T.RD[v] > 0.6 && r2 < 0.45 * T.GW[v]) L1.lgrass.push({x, y: y - 0.03, z, sx: 1.3, sy: 0.7 + r3 * 0.8, sz: 1.3, ry: r * 6.28, c: [0x7a9a48, 0x8fa452, 0x6e8c3c, 0x9aa25a][Math.floor(r3 * 4)], l: (r - 0.5) * 0.1});
      continue;
    }
    if (depth < 0.05) continue;
    const W = T.WG.subarray(v * NC, v * NC + NC), df = depth < 1 ? 0.6 : depth < 12 ? 1 : Math.max(0.15, 1 - (depth - 12) / 15);
    // coral/algae class: colonies, the kind chosen by depth (branching / table in the shallows, massive everywhere)
    if (r < W[0] * 0.22 * df) {
      const t = hash(gx + 7, gy + 11), c = CORAL_COL[Math.floor(hash(gx - 5, gy + 3) * CORAL_COL.length)], s = 0.4 + r2 * 0.9, ry = r3 * 6.28;
      const lim = Math.max(0.3, depth - 0.1);
      if (t < (depth < 6 ? 0.42 : 0.2)) L1.branch.push({x, y: y - 0.05, z, sx: s, sy: Math.min(s, lim / 0.8), sz: s, ry, c});
      else if (t < (depth < 6 ? 0.62 : 0.32)) L1.table.push({x, y: y - 0.05, z, sx: s * 1.2, sy: Math.min(s, lim / 0.5), sz: s * 1.2, ry, c});
      else if (t < 0.9) L1.massive.push({x, y: y - 0.1, z, sx: s, sy: Math.min(s * 1.1, lim / 0.7), sz: s * 0.9, ry, c});
      else L1.fan.push({x, y, z, sx: s, sy: s, sz: s, ry, c: [0xb04a6a, 0xd08a3a, 0x8a4ab0][Math.floor(r2 * 3)]});
    }
    if (r3 < W[1] * 0.05 || r3 < W[3] * 0.06) { const s = W[1] > W[3] ? 0.5 + r * 1.4 : 0.15 + r * 0.25; L1.rock.push({x, y: y - s * 0.2, z, sx: s, sy: s, sz: s * (0.7 + r2 * 0.6), ry: r * 6, c: W[1] > W[3] ? 0x7a7068 : 0xc8b89a, l: (r2 - 0.5) * 0.1}); }
    if (withGrass && W[4] > 0.25) { const nG = Math.round(W[4] * 2.4 * (depth < 8 ? 1 : 0.5) + (hash(gx * 5, gy * 3) - 0.5)); for (let q = 0; q < nG; q++) { const a = hash(gx * 13 + q, gy * 5 - q), b = hash(gx - q * 7, gy * 11 + q); const xx = gx0 + i + a - ox, zz = gy0 + j + b - oy; L1.grass.push({x: xx, y: hgtT(T, i + a, j + b) - 0.02, z: zz, sx: 1, sy: 0.6 + a * 0.9, sz: 1, ry: b * 6.28, c: 0x5f8a3a, l: (a - 0.5) * 0.12}); } }
  }
  const g = new THREE.Group(), M = G.mat;
  for (const m of [inst(G.branch, M.coral, L1.branch), inst(G.table, M.coral, L1.table), inst(G.massive, M.coral, L1.massive), inst(G.fan, M.fan, L1.fan), inst(G.rock, M.rock, L1.rock),
    inst(G.mgWood, M.wood, L1.mgW, 0x6b5236), inst(G.mgLeaf, M.leaf, L1.mgL), inst(G.trunk, M.bark, L1.trunk, 0x8a7050), inst(G.crown, M.crown, L1.crown)]) if (m) g.add(m);
  for (const m of g.children) if (m.geometry === G.trunk || m.geometry === G.crown || m.geometry === G.mgWood || m.geometry === G.mgLeaf) m.castShadow = true;
  const pw = poles(T); if (pw) { pw.traverse(m => { if (m.isInstancedMesh) m.castShadow = true; }); g.add(pw); }
  let gr = inst(G.grass, M.grass, L1.grass); const lg = inst(G.lgrass, M.grass, L1.lgrass);
  if (lg) { if (gr) { const gg = new THREE.Group(); gg.add(gr, lg); gr = gg; } else gr = lg; }
  return {g, gr, counts: Object.fromEntries(Object.entries(L1).map(([k, v]) => [k, v.length]))};
}

// ---------- far terrain (measured only), with a hole where near tiles are ----------
function buildFar() {
  if (far) { scene.remove(far); far.geometry.dispose(); }
  const n = 2 * FAR / FST + 1, bx = Math.round(ox / FST) * FST - FAR, by = Math.round(oy / FST) * FST - FAR;
  const P = new Float32Array(n * n * 3), C = new Float32Array(n * n * 3), LUT = A.LUT, sdF = coastDist(bx - FST / 2, by - FST / 2, n, FST);
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const k = j * n + i, gx = bx + i * FST, gy = by + j * FST; let h = baseH(gx, gy), r, g, b;
    if (sdF) { const lc = L && L.landColor(gx, gy); h = shore(h, sdF[k], lc && (lc[0] + lc[1] + lc[2]) / 3 > 150 ? 1 : 0); }
    if (h > Z0) { const c = L && L.landColor(gx, gy) || [190, 180, 140]; [r, g, b] = c; }
    else { const d = Math.max(0, -h), q = Math.min(Math.round(d * 10), 640) * 3; r = LUT[q]; g = LUT[q + 1]; b = LUT[q + 2]; const bc = L && d < 10 && L.bottomColor(gx, gy, 2); if (bc) { r += (bc[0] - r) * bc[3]; g += (bc[1] - g) * bc[3]; b += (bc[2] - b) * bc[3]; } }
    P[k * 3] = gx - ox; P[k * 3 + 1] = h - 0.25; P[k * 3 + 2] = gy - oy; C[k * 3] = srgb(r); C[k * 3 + 1] = srgb(g); C[k * 3 + 2] = srgb(b);
  }
  // drying reefs from white water (photo at 4 m, averaged to the 16 m cells)
  const ph4 = intertidal && photoRaster(bx - FST / 2, by - FST / 2, n * 4, 4), f4 = intertidal && whiteFlags(ph4, n * 4, bx - FST / 2, by - FST / 2, 4);
  if (f4) {
    const mf = new Float32Array(n * n), w4 = n * 4;
    for (let y = 0; y < w4; y++) for (let x = 0; x < w4; x++) if (f4[y * w4 + x]) mf[(y >> 2) * n + (x >> 2)] += 1 / 16;
    const s = surfGate(mf, n, k => P[k * 3 + 1] + 0.25, acaRaster(bx - FST / 2, by - FST / 2, n, FST), 1, 1, sdF);
    farSurf = []; for (let k = 0; k < n * n; k++) if (s[k] > 0.3) farSurf.push([bx + (k % n) * FST, by + Math.floor(k / n) * FST]);
    for (let k = 0; k < n * n; k++) if (s[k] > 0.02) P[k * 3 + 1] = surfH(P[k * 3 + 1] + 0.25, s[k], bx + (k % n) * FST, by + Math.floor(k / n) * FST) - 0.25;
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(P, 3)); geo.setAttribute('color', new THREE.BufferAttribute(C, 3)); const IB = new THREE.InterleavedBuffer(new Float32Array(n * n * MS), MS); geo.setAttribute('aW0', new THREE.InterleavedBufferAttribute(IB, 4, 0)); geo.setAttribute('aW1', new THREE.InterleavedBufferAttribute(IB, 4, 4)); geo.setAttribute('aW2', new THREE.InterleavedBufferAttribute(IB, 4, 8));
  geo.userData = {n, bx, by};
  far = new THREE.Mesh(geo, farMat()); scene.add(far); farHole();
}
function farHole() {
  if (!far) return;
  const {n, bx, by} = far.geometry.userData, idx = [];
  for (let j = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) {
    const cx = bx + (i + 0.5) * FST, cy = by + (j + 0.5) * FST, T = tiles.get(tileKey(Math.floor(cx / TS), Math.floor(cy / TS)));
    if (T && T.mesh && src !== 1) continue;
    const a = j * n + i, b = a + 1, c = a + n, d = c + 1; idx.push(a, c, b, b, c, d);
  }
  far.geometry.setIndex(idx); far.geometry.computeVertexNormals();
}

// ---------- buildings in the local style (footprints and heights from the map layer; the style is generated) ----------
// Ishigaki's houses: reinforced-concrete boxes with flat roofs, a parapet and a water tank on the roof, weathered
// white walls with dark rain streaks; and in the old villages one-storey houses with red-tiled (赤瓦) hip roofs.
// Red-ish roofs in the photo → tiled hip roof, the rest → flat concrete roof.
let BT = null, bStat = null, startGen = 0, farPending = false;
function bldTextures() {
  if (BT) return BT;
  const mk = (w, h, draw) => { const c = cvs(w, h), g = c.getContext('2d'); draw(g); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; return t; };
  // one window bay (3.2 m wide, one storey): aluminium sash window, some with a grille, rain streaks under the sill
  const wall = k => mk(128, 128, g => {
    g.fillStyle = '#e9e6dc'; g.fillRect(0, 0, 128, 128);
    for (let i = 0; i < 900; i++) { const v = 200 + Math.random() * 40 | 0; g.fillStyle = `rgba(${v},${v - 4},${v - 12},0.25)`; g.fillRect(Math.random() * 128, Math.random() * 128, 2, 2); }
    if (k < 3) { g.fillStyle = '#6f7a80'; g.fillRect(30, 34, 68, 50); g.fillStyle = '#a8b8c2'; g.fillRect(33, 37, 30, 44); g.fillStyle = '#8fa2ae'; g.fillRect(65, 37, 30, 44); g.fillStyle = '#c8c8c4'; g.fillRect(63, 34, 2, 50); }
    if (k === 1) { g.strokeStyle = '#ddddda'; g.lineWidth = 2; for (let x = 36; x < 98; x += 8) { g.beginPath(); g.moveTo(x, 32); g.lineTo(x, 86); g.stroke(); } }
    if (k === 2) { g.fillStyle = '#d9d6cc'; g.fillRect(14, 100, 100, 6); } // balcony edge
    g.fillStyle = '#b9b5aa'; g.fillRect(26, 86, 76, 4);
    const gr = g.createLinearGradient(0, 90, 0, 128); gr.addColorStop(0, 'rgba(60,62,58,0.35)'); gr.addColorStop(1, 'rgba(60,62,58,0)');
    g.fillStyle = gr; for (const x of [30, 52, 80, 94]) g.fillRect(x, 90, 3 + Math.random() * 4, 30 + Math.random() * 8);
    g.fillStyle = 'rgba(70,70,66,0.25)'; g.fillRect(0, 0, 128, 3); // slab joint
  });
  const roofTile = mk(128, 128, g => { // 赤瓦: rows of round tiles with white lime mortar ridges
    g.fillStyle = '#b5532f'; g.fillRect(0, 0, 128, 128);
    for (let x = 0; x < 128; x += 16) { const gr = g.createLinearGradient(x, 0, x + 16, 0); gr.addColorStop(0, '#8e3b22'); gr.addColorStop(0.5, '#c8653a'); gr.addColorStop(1, '#8e3b22'); g.fillStyle = gr; g.fillRect(x, 0, 12, 128); g.fillStyle = '#e8e2d6'; g.fillRect(x + 12, 0, 4, 128); }
    for (let y = 0; y < 128; y += 21) { g.fillStyle = 'rgba(70,30,20,0.25)'; g.fillRect(0, y, 128, 2); }
    for (let i = 0; i < 400; i++) { g.fillStyle = `rgba(40,30,25,${Math.random() * 0.12})`; g.fillRect(Math.random() * 128, Math.random() * 128, 3, 3); }
  });
  const roofFlat = mk(64, 64, g => { g.fillStyle = '#b8b5ad'; g.fillRect(0, 0, 64, 64); for (let i = 0; i < 500; i++) { const v = 150 + Math.random() * 60 | 0; g.fillStyle = `rgba(${v},${v},${v - 6},0.3)`; g.fillRect(Math.random() * 64, Math.random() * 64, 3, 3); } g.fillStyle = 'rgba(80,80,76,0.3)'; g.fillRect(0, 31, 64, 1); g.fillRect(31, 0, 1, 64); });
  BT = {walls: [wall(0), wall(1), wall(2), wall(3)], roofTile, roofFlat};
  return BT;
}
function walkBuildings(R) {
  const raw = L && L.raw && L.raw(), bld = raw && raw.bld; if (!bld) return null;
  const T = bldTextures(), GX = raw.GX0, GY = raw.GY0; bStat = {red: 0, flat: 0, redAt: []};
  const S = [0, 1, 2, 3].map(() => ({p: [], u: [], c: []})), RT = {p: [], u: [], c: []}, RF = {p: [], u: [], c: []}, tanks = [];
  const quad = (D, a, b, c, d, ua, ub, uc, ud, col) => { D.p.push(...a, ...b, ...c, ...a, ...c, ...d); D.u.push(...ua, ...ub, ...uc, ...ua, ...uc, ...ud); for (let q = 0; q < 6; q++) D.c.push(...col); };
  for (let n = 0; n < bld.length; n++) {
    const b = bld[n], gx = GX + b[0] / 10, gy = GY + b[1] / 10;
    if (Math.abs(gx - ox) > R || Math.abs(gy - oy) > R) continue;
    const d = b[2], v = [[gx, gy]]; for (let i = 0; i < d.length; i += 2) v.push([gx + d[i] / 10, gy + d[i + 1] / 10]);
    if (v.length < 3) continue;
    let cx = 0, cy = 0; for (const p of v) { cx += p[0]; cy += p[1]; } cx /= v.length; cy /= v.length;
    if (capFoot(cx, cy)) continue; // the filmed 3D is there
    const s = A.sampleSync(cx, cy); if (!s || s.d !== A.LAND) continue; // piers and quays stay with the map layer
    const base = baseH(cx, cy), hgt = Math.max(2.8, b[3] / 10), rgb = b[5], r = rgb >> 16 & 255, g = rgb >> 8 & 255, bl = rgb & 255;
    let minD = Infinity; for (let i = 0; i < v.length; i++) { const j = (i + 1) % v.length; minD = Math.min(minD, Math.hypot(v[j][0] - v[i][0], v[j][1] - v[i][1])); }
    const red = r > g + 25 && r > bl + 35 && hgt < 7, rnd = hash(n, 17), floors = Math.max(1, Math.round((red ? 3 : hgt) / 3.1));
    const y0 = base - 0.6, y1 = base + (red ? 3 : hgt), k = red ? 3 : Math.floor(rnd * 3), D = S[k];
    const tint = 0.86 + hash(n, 3) * 0.14, col = [tint, tint * (0.98 + hash(n, 5) * 0.03), tint * (0.94 + hash(n, 7) * 0.05)];
    // walls (outer ring; footprints are drawn either way round, so the material is double sided)
    for (let i = 0; i < v.length; i++) {
      const j = (i + 1) % v.length, L1 = Math.hypot(v[j][0] - v[i][0], v[j][1] - v[i][1]) / 3.2, top = (y1 - base) / 3.1;
      quad(D, [v[i][0] - ox, y0, v[i][1] - oy], [v[j][0] - ox, y0, v[j][1] - oy], [v[j][0] - ox, y1, v[j][1] - oy], [v[i][0] - ox, y1, v[i][1] - oy], [0, -0.2], [L1, -0.2], [L1, top], [0, top], col);
    }
    bStat[red ? 'red' : 'flat']++; if (red && bStat.redAt.length < 4) bStat.redAt.push(A.g2ll(cx, cy).map(x => +x.toFixed(5)));
    if (red) { // hip roof: eaves ring pushed 0.5 m out, ridge ring drawn toward the centre
      const rise = Math.min(2.2, 0.3 * minD + 0.8), out = v.map(p => { const dx = p[0] - cx, dy = p[1] - cy, l = Math.hypot(dx, dy) || 1; return [p[0] + dx / l * 0.5, p[1] + dy / l * 0.5]; }), inn = v.map(p => [cx + (p[0] - cx) * 0.3, cy + (p[1] - cy) * 0.3]);
      const rc = [0.9 + hash(n, 9) * 0.1, 0.85 + hash(n, 9) * 0.1, 0.85];
      for (let i = 0; i < v.length; i++) { const j = (i + 1) % v.length; quad(RT, [out[i][0] - ox, y1 - 0.15, out[i][1] - oy], [out[j][0] - ox, y1 - 0.15, out[j][1] - oy], [inn[j][0] - ox, y1 + rise, inn[j][1] - oy], [inn[i][0] - ox, y1 + rise, inn[i][1] - oy], [out[i][0] / 2, out[i][1] / 2], [out[j][0] / 2, out[j][1] / 2], [inn[j][0] / 2, inn[j][1] / 2], [inn[i][0] / 2, inn[i][1] / 2], rc); }
      const tri = THREE.ShapeUtils.triangulateShape(inn.map(p => new THREE.Vector2(p[0], p[1])), []);
      for (const t of tri) for (const q of t) { RT.p.push(inn[q][0] - ox, y1 + rise, inn[q][1] - oy); RT.u.push(inn[q][0] / 2, inn[q][1] / 2); RT.c.push(...rc); }
    } else { // flat roof with a 0.8 m parapet, and a water tank on most low buildings
      const tri = THREE.ShapeUtils.triangulateShape(v.map(p => new THREE.Vector2(p[0], p[1])), []);
      for (const t of tri) for (const q of t) { RF.p.push(v[q][0] - ox, y1, v[q][1] - oy); RF.u.push(v[q][0] / 6, v[q][1] / 6); RF.c.push(...col); }
      const inn = v.map(p => { const dx = cx - p[0], dy = cy - p[1], l = Math.hypot(dx, dy) || 1; return [p[0] + dx / l * 0.18, p[1] + dy / l * 0.18]; });
      for (let i = 0; i < v.length; i++) { const j = (i + 1) % v.length;
        quad(D, [v[i][0] - ox, y1, v[i][1] - oy], [v[j][0] - ox, y1, v[j][1] - oy], [v[j][0] - ox, y1 + 0.8, v[j][1] - oy], [v[i][0] - ox, y1 + 0.8, v[i][1] - oy], [0, 0.5], [0.1, 0.5], [0.1, 0.55], [0, 0.55], col);
        quad(D, [inn[i][0] - ox, y1, inn[i][1] - oy], [inn[j][0] - ox, y1, inn[j][1] - oy], [inn[j][0] - ox, y1 + 0.8, inn[j][1] - oy], [inn[i][0] - ox, y1 + 0.8, inn[i][1] - oy], [0, 0.5], [0.1, 0.5], [0.1, 0.55], [0, 0.55], col);
        quad(D, [v[i][0] - ox, y1 + 0.8, v[i][1] - oy], [v[j][0] - ox, y1 + 0.8, v[j][1] - oy], [inn[j][0] - ox, y1 + 0.8, inn[j][1] - oy], [inn[i][0] - ox, y1 + 0.8, inn[i][1] - oy], [0, 0.5], [0.1, 0.5], [0.1, 0.55], [0, 0.55], col); }
      if (floors <= 4 && minD > 4 && rnd < 0.75) tanks.push({x: cx + (hash(n, 11) - 0.5) * minD * 0.4 - ox, y: y1, z: cy + (hash(n, 13) - 0.5) * minD * 0.4 - oy, sx: 1, sy: 1, sz: 1, ry: 0, c: [0xdcdcd6, 0x9fb6c8, 0xd8d0b8][Math.floor(hash(n, 19) * 3)]});
    }
  }
  const g = new THREE.Group();
  const mesh = (D, mat) => { if (!D.p.length) return; const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(D.p, 3)); geo.setAttribute('uv', new THREE.Float32BufferAttribute(D.u, 2)); geo.setAttribute('color', new THREE.Float32BufferAttribute(D.c, 3)); geo.computeVertexNormals(); const m = new THREE.Mesh(geo, mat); m.castShadow = m.receiveShadow = true; g.add(m); };
  S.forEach((D, k) => mesh(D, new THREE.MeshLambertMaterial({map: T.walls[k], vertexColors: true, side: THREE.DoubleSide})));
  mesh(RT, new THREE.MeshLambertMaterial({map: T.roofTile, vertexColors: true, side: THREE.DoubleSide}));
  mesh(RF, new THREE.MeshLambertMaterial({map: T.roofFlat, vertexColors: true, side: THREE.DoubleSide}));
  if (tanks.length) {
    if (!G.tank) { const c = new THREE.CylinderGeometry(0.6, 0.6, 1.3, 12); c.translate(0, 1.35, 0); const st = new THREE.BoxGeometry(1.1, 0.7, 1.1); st.translate(0, 0.35, 0); G.tank = mergeGeos([c, st]); }
    const tk = inst(G.tank, new THREE.MeshLambertMaterial({color: 0xffffff}), tanks); tk.castShadow = true; g.add(tk);
  }
  return g;
}

// ---------- map layers reused at true scale (buildings, piers, bridges) ----------
function buildExtras() {
  if (extras) { scene.remove(extras); extras.traverse(m => { if (m.geometry) m.geometry.dispose(); }); extras = null; }
  if (!L) return;
  extras = new THREE.Group(); extras.position.y = Z0; // those layers use heights above mean sea level
  const hf = (x, z) => { const s = A.sampleSync(ox + x, oy + z); return !s ? 0 : s.d === A.LAND ? s.elev : 0; };
  let own = null; try { own = walkBuildings(1200); } catch (e) { console.warn(e); }
  for (const f of [() => own ? null : L.buildings(ox, oy, 1200, 1), () => L.structures(ox, oy, 1200, 1), () => L.bridges(ox, oy, 1200, 1, hf)]) { try { const m = f(); if (m) extras.add(m); } catch (e) { console.warn(e); } }
  scene.add(extras);
  if (own) { if (bldG) { scene.remove(bldG); bldG.traverse(m => { if (m.geometry) m.geometry.dispose(); }); } bldG = own; scene.add(own); } // heights here are in the walk frame already
}

// ---------- filmed places (walk3d.js: closed solids from the user's own videos) = the measured layer ----------
// They win over everything generated: the 1 m ground is pushed under their ground surface and no generated
// objects are placed on their footprint. Heights of a scene are relative, so its ground (median of ground.glb)
// is set on the map height at its origin.
async function loadCaptured() {
  capInfo = {cells: new Map(), foot: new Set(), scenes: []};
  if (typeof W3 === 'undefined' || !W3.solids) return;
  let list; try { list = await W3.solids(); } catch (e) { return; }
  const M = A.META;
  for (const sc of list) {
    const sx = sc.origin[0] - M.x0, sy = M.y0 - sc.origin[1];
    if (Math.hypot(sx - ox, sy - oy) > FAR) continue;
    const zs = []; for (const p of sc.parts) if (p.name.startsWith('ground') || sc.parts.length === 1) for (const pr of p.prims) for (let i = 2; i < pr.pos.length; i += 21) zs.push(pr.pos[i]);
    zs.sort((a, b) => a - b); const z0 = zs.length ? zs[zs.length >> 1] : 0, base = baseH(sx, sy);
    const info = {sx, sy, z0, base, parts: sc.parts, name: sc.name};
    for (const p of sc.parts) for (const pr of p.prims) for (let i = 0; i < pr.pos.length; i += 3) {
      const gx = sx + pr.pos[i], gy = sy - pr.pos[i + 1], y = base + pr.pos[i + 2] - z0, ci = Math.floor(gx), cj = Math.floor(gy);
      for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) capInfo.foot.add((ci + a) + ',' + (cj + b));
      if (p.name.startsWith('ground')) { const k = ci + ',' + cj, h = capInfo.cells.get(k); if (h === undefined || y < h) capInfo.cells.set(k, y); }
    }
    capInfo.scenes.push(info);
  }
}
function buildCaptured() {
  if (capMesh) { scene.remove(capMesh); capMesh.traverse(m => { if (m.geometry) { m.geometry.dispose(); m.material.dispose(); } }); capMesh = null; }
  if (!capInfo || !capInfo.scenes.length) return;
  const grp = new THREE.Group();
  for (const sc of capInfo.scenes) for (const p of sc.parts) for (const pr of p.prims) {
    const n = pr.pos.length / 3, v = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { v[3 * i] = sc.sx + pr.pos[3 * i] - ox; v[3 * i + 1] = sc.base + pr.pos[3 * i + 2] - sc.z0 + 0.03; v[3 * i + 2] = sc.sy - pr.pos[3 * i + 1] - oy; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(v, 3)); g.setAttribute('color', new THREE.BufferAttribute(pr.col, 3));
    if (pr.idx) g.setIndex(new THREE.BufferAttribute(pr.idx, 1)); g.computeVertexNormals();
    grp.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide})));
  }
  capMesh = grp; scene.add(grp);
}
const capFoot = (gx, gy) => !!capInfo && capInfo.foot.has(Math.floor(gx) + ',' + Math.floor(gy));

// ---------- measured / generated view ----------
function applySrc() {
  U.uTint.value = src === 2 ? 1 : 0;
  if (G.mat) for (const k of ['coral', 'rock', 'grass', 'fan', 'wood', 'bark', 'leaf', 'pole', 'crown']) { G.mat[k].emissive.setHex(src === 2 ? 0x7a3a00 : 0); }
  for (const T of tiles.values()) { if (T.mesh) T.mesh.visible = src !== 1; if (T.road) T.road.visible = src !== 1; if (T.objs) T.objs.visible = src !== 1; if (T.grass) T.grass.visible = src !== 1; }
  farHole();
}

// ---------- water and sky ----------
function makeWater() {
  const c = cvs(256, 256), g = c.getContext('2d'), im = g.createImageData(256, 256);
  for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) { // tiling normal map from periodic noise
    const f = (u, v) => Math.sin(u * 2 * Math.PI / 256 * 3 + Math.sin(v * 2 * Math.PI / 256 * 2) * 1.5) + Math.sin(v * 2 * Math.PI / 256 * 5 + Math.sin(u * 2 * Math.PI / 256 * 4)) * 0.6;
    const dx = f(x + 1, y) - f(x - 1, y), dy = f(x, y + 1) - f(x, y - 1), i = (y * 256 + x) * 4;
    im.data[i] = 128 + dx * 60; im.data[i + 1] = 128 + dy * 60; im.data[i + 2] = 255; im.data[i + 3] = 255;
  }
  g.putImageData(im, 0, 0);
  const nt = new THREE.CanvasTexture(c); nt.wrapS = nt.wrapT = THREE.RepeatWrapping; nt.repeat.set(400, 400);
  const m = new THREE.MeshPhongMaterial({color: 0x2a9fc4, specular: 0xffffff, shininess: 90, normalMap: nt, normalScale: new THREE.Vector2(0.35, 0.35), transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthWrite: false});
  const w = new THREE.Mesh(new THREE.PlaneGeometry(8000, 8000), m); w.rotation.x = -Math.PI / 2; w.renderOrder = 10; w.userData.nt = nt;
  return w;
}
function makeSky() {
  const g = new THREE.SphereGeometry(9000, 24, 12), p = g.attributes.position, C = new Float32Array(p.count * 3);
  for (let i = 0; i < p.count; i++) { const t = Math.max(0, p.getY(i) / 9000); const a = new THREE.Color(0xcfe8f5).lerp(new THREE.Color(0x3a83cf), Math.pow(t, 0.6)); C.set([a.r, a.g, a.b], i * 3); }
  g.setAttribute('color', new THREE.BufferAttribute(C, 3));
  return new THREE.Mesh(g, new THREE.MeshBasicMaterial({vertexColors: true, side: THREE.BackSide, fog: false, depthWrite: false}));
}

// ---------- avatar ----------
function makeAvatar() {
  const g = new THREE.Group(), skin = new THREE.MeshLambertMaterial({color: 0xe0b48a}), suit = new THREE.MeshLambertMaterial({color: 0x1f5f9f}), dark = new THREE.MeshLambertMaterial({color: 0x23323f});
  const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.2, 0.55, 4, 10), suit); body.position.y = 1.15; g.add(body);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.13, 16, 12), skin); head.position.y = 1.67; g.add(head);
  const mask = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.08, 0.06), dark); mask.position.set(0, 1.7, -0.12); g.add(mask);
  const limb = (x, y, len, r, mat) => { const p = new THREE.Group(); p.position.set(x, y, 0); const m = new THREE.Mesh(new THREE.CapsuleGeometry(r, len, 4, 8), mat); m.position.y = -len / 2 - r; p.add(m); g.add(p); return p; };
  g.userData = {legL: limb(-0.1, 0.8, 0.6, 0.08, dark), legR: limb(0.1, 0.8, 0.6, 0.08, dark), armL: limb(-0.28, 1.45, 0.45, 0.06, suit), armR: limb(0.28, 1.45, 0.45, 0.06, suit)};
  return g;
}

// ---------- setup ----------
function setup() {
  const css = document.createElement('style');
  css.textContent = `#wv{position:fixed;inset:0;z-index:7;background:#000}#wv[hidden]{display:none}
#wvc{position:absolute;inset:0;width:100%;height:100%;touch-action:none;display:block}
#wvhud{position:absolute;top:calc(var(--st,0px) + 8px);left:calc(var(--sl,0px) + 8px);right:calc(var(--sr,0px) + 8px);padding:8px 12px;font-size:13px;pointer-events:none}
#wvhud .big{font-size:20px;font-weight:700}
#wvctl{position:absolute;right:calc(var(--sr,0px) + 8px);bottom:calc(var(--sb,0px) + 12px);padding:8px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:flex-end;font-size:13px;max-width:60%}
#wvctl button{padding:7px 10px;font-size:13px}
#wvjoy{position:absolute;left:calc(var(--sl,0px) + 20px);bottom:calc(var(--sb,0px) + 24px);width:120px;height:120px;border-radius:50%;background:rgba(255,255,255,.15);border:2px solid rgba(255,255,255,.4);touch-action:none}
#wvknob{position:absolute;left:40px;top:40px;width:40px;height:40px;border-radius:50%;background:rgba(255,255,255,.7)}
#wvud{position:absolute;left:calc(var(--sl,0px) + 156px);bottom:calc(var(--sb,0px) + 30px);display:flex;flex-direction:column;gap:8px}
#wvud button{width:48px;height:44px;font-size:18px}
#wvbusy{position:absolute;left:50%;top:40%;transform:translateX(-50%);padding:6px 14px;font-size:13px}
#wvbusy[hidden]{display:none}
#wvinfo{position:absolute;left:8px;right:8px;top:calc(var(--st,0px) + 84px);bottom:calc(var(--sb,0px) + 12px);height:max-content;max-height:calc(100% - var(--st,0px) - var(--sb,0px) - 96px);overflow-y:auto;margin:0 auto;max-width:520px;padding:0 14px 12px;font-size:13px;line-height:1.6}
#wvinfo .hd{position:sticky;top:0;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:10px 0 6px;background:inherit}
#wvinfo .hd button{padding:8px 14px;font-size:14px}
#wvinfo[hidden]{display:none}`;
  document.head.appendChild(css);
  root = document.createElement('div'); root.id = 'wv'; root.hidden = true;
  root.innerHTML = `<canvas id="wvc"></canvas>
<div id="wvhud" class="card"><div class="big" id="wvwhere">—</div><div id="wvsub" style="color:var(--mute)"></div></div>
<div id="wvjoy"><div id="wvknob"></div></div>
<div id="wvud"><button id="wvup" class="card">▲</button><button id="wvdn" class="card">▼</button></div>
<div id="wvctl" class="card">
  <button id="wvback">◀ 戻る</button>
  <button id="wvxr" hidden>VRで入る</button>
  <button id="wvview">一人称</button>
  <button id="wvrun">普通</button><input type="range" id="wvsp" min="2" max="80" step="1" style="width:90px"><b id="wvspv"></b>
  <label><input type="checkbox" id="wvimg" checked> 写真で底質補正</label>
  <select id="wvsrc"><option value="0">実測＋補完</option><option value="1">実測だけ</option><option value="2">補完を色付き</option></select>
  <span>潮位 <b id="wvtv"></b></span><input type="range" id="wvtide" min="0" max="2.2" step="0.1" style="width:110px">
  <button id="wvhelp">？</button>
</div>
<div id="wvbusy" class="card">地形を作っています…</div>
<div id="wvinfo" class="card" hidden><div class="hd"><b>歩いて見る（VR）</b><button id="wvok">✕ 閉じて歩く</button></div>
実測は水深10〜20m間隔・陸の高さ2.5m刻みなので、足元1m間隔の細部は次の手がかりから<b>推定で補って生成</b>しています（計測値ではありません）。<br>
・海岸線: OpenStreetMap の海岸線で砂浜・岸の傾斜を作り直し<br>
・海底の種類: Allen Coral Atlas（サンゴ・藻／岩／砂／がれき／海草）。水深6mより浅い所は航空写真の色でも判定（明るく滑らか=砂、暗く緑=海草、暗くまだら=礁）して補正<br>
・サンゴの群体（枝状・テーブル・塊状・ヤギ類）、海草、岩、がれき、マングローブ（ESA WorldCover）、陸の木（樹高データ）を種類ごとに配置<br>
・干潮で出る礁: 航空写真（沖は衛星画像）で白波が立つ所を、海図で浅く Allen Coral Atlas で礁・岩・がれきの所に限って、最低水面から0.3〜0.6mの高さの礁として作っています（潮位を下げると出てきます）<br>
・道路: OpenStreetMap の道路の中心線から、種類ごとに幅・舗装・白線を推定して作り、電柱と電線を35mおきに置いています<br>
・陸の地面: 航空写真の色で草地・赤土の畑・舗装（アスファルト／コンクリート）・白い砂利に分け、種類ごとの模様画像（生成AI、Nano Banana で作成）を貼っています。舗装は平らにしています<br>
・建物: 形と高さは地図データ、見た目は推定です。航空写真で屋根が赤い平屋は赤瓦の寄棟、ほかはコンクリートの陸屋根（手すり壁・給水タンク付き）にしています<br>
・撮影した立体（実測）がある所は、それを優先して表示します。「実測だけ」で補った部分を隠し、「補完を色付き」で補った部分をだいだい色にします。<br>
・高さは最低水面が基準。潮位は石垣の平均水面を約1.0mとした目安です。<br>
操作: PCは W A S D／矢印で移動、ドラッグで向き、ホイールで寄る・引く、Shiftで一時的に速く、「ゆっくり／普通／高速」ボタンとつまみで速さ（時速2〜80km）、Space/C で浮く・沈む。スマホは左の丸で移動、画面ドラッグで向き、2本指でつまんで寄る・引く（三人称のとき）、▲▼で浮く・沈む。VRゴーグルは左スティックで移動、右スティックで向きと上下。</div>`;
  document.body.appendChild(root);

  renderer = new THREE.WebGLRenderer({canvas: $('wvc'), antialias: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  renderer.xr.enabled = true;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0xcfe8f5, 200, 3000);
  hemi = new THREE.HemisphereLight(0xffffff, 0x445566, 1.2); scene.add(hemi);
  // sun with soft shadows in a ±70 m box that follows the walker (trees, buildings, poles and the avatar cast them)
  sun = new THREE.DirectionalLight(0xfff4e0, 1.7); sun.position.set(-150, 300, -100); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, {left: -70, right: 70, top: 70, bottom: -70, near: 10, far: 900}); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.4;
  scene.add(sun); scene.add(sun.target);
  sky = makeSky(); scene.add(sky);
  water = makeWater(); scene.add(water);
  cam = new THREE.PerspectiveCamera(65, 1, 0.1, 12000);
  dolly = new THREE.Group(); dolly.add(cam); scene.add(dolly);
  avatar = makeAvatar(); avatar.traverse(m => { m.castShadow = true; }); scene.add(avatar);

  $('wvback').onclick = close;
  $('wvview').onclick = () => { firstPerson = !firstPerson; $('wvview').textContent = firstPerson ? '三人称' : '一人称'; };
  // speed: three presets (slow 3 km/h, normal 12 km/h, fast 30 km/h) and a slider 2–40 km/h for fine tuning
  const SPD = [['ゆっくり', 3], ['普通', 12], ['高速', 30], ['車なみ', 60]];
  const spIdx = () => kmh < 6 ? 0 : kmh < 18 ? 1 : kmh < 45 ? 2 : 3;
  const showSp = () => { $('wvsp').value = kmh; $('wvspv').textContent = kmh + 'km/h'; $('wvrun').textContent = SPD[spIdx()][0]; localStorage.setItem('wvkmh', kmh); };
  $('wvrun').onclick = () => { kmh = SPD[(spIdx() + 1) % SPD.length][1]; showSp(); };
  $('wvsp').oninput = e => { kmh = +e.target.value; showSp(); };
  showSp();
  $('wvimg').onchange = e => { imgFix = e.target.checked; rebuildAll(); };
  $('wvsrc').onchange = e => { src = +e.target.value; applySrc(); };
  $('wvtide').value = tide; $('wvtv').textContent = tide.toFixed(1) + 'm';
  $('wvtide').oninput = e => { tide = +e.target.value; $('wvtv').textContent = tide.toFixed(1) + 'm'; U.uTide.value = tide; };
  $('wvtide').onchange = () => { rebuildObjects(); };
  $('wvhelp').onclick = () => { $('wvinfo').hidden = false; }; $('wvok').onclick = () => { $('wvinfo').hidden = true; localStorage.setItem('wvinfo', '1'); };
  const hold = (id, v) => { const b = $(id); b.onpointerdown = e => { vert = v; b.setPointerCapture(e.pointerId); }; b.onpointerup = b.onpointercancel = () => { vert = 0; }; };
  hold('wvup', 1); hold('wvdn', -1);
  // joystick
  const J = $('wvjoy'), K = $('wvknob'); let jid = null;
  const jmove = e => { const r = J.getBoundingClientRect(); let x = (e.clientX - r.left - 60) / 50, y = (e.clientY - r.top - 60) / 50; const l = Math.hypot(x, y); if (l > 1) { x /= l; y /= l; } joy.x = x; joy.y = y; K.style.left = 40 + x * 40 + 'px'; K.style.top = 40 + y * 40 + 'px'; };
  J.onpointerdown = e => { jid = e.pointerId; J.setPointerCapture(jid); jmove(e); }; J.onpointermove = e => { if (e.pointerId === jid) jmove(e); };
  J.onpointerup = J.onpointercancel = () => { jid = null; joy.x = joy.y = 0; K.style.left = K.style.top = '40px'; };
  // look by dragging the view
  const C = $('wvc'); let drag = null;
  // one finger / mouse drag turns the view; two fingers pinch (and the wheel) zoom the third-person camera
  const P = new Map(); let pinch0 = 0, dist0 = camDist;
  const pd = () => { const [a, b] = [...P.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  C.onpointerdown = e => { C.setPointerCapture(e.pointerId); P.set(e.pointerId, [e.clientX, e.clientY]); if (P.size === 2) { pinch0 = pd(); dist0 = camDist; drag = null; } else drag = [e.clientX, e.clientY]; };
  C.onpointermove = e => {
    if (!P.has(e.pointerId)) return; P.set(e.pointerId, [e.clientX, e.clientY]);
    if (P.size >= 2) { if (pinch0 > 0) camDist = Math.max(1.5, Math.min(80, dist0 * pinch0 / Math.max(10, pd()))); return; }
    if (!drag) return; yaw -= (e.clientX - drag[0]) * 0.005; pitch = Math.max(-1.3, Math.min(1.2, pitch - (e.clientY - drag[1]) * 0.004)); drag = [e.clientX, e.clientY];
  };
  C.onpointerup = C.onpointercancel = e => { P.delete(e.pointerId); drag = null; pinch0 = 0; };
  C.addEventListener('wheel', e => { e.preventDefault(); camDist = Math.max(1.5, Math.min(80, camDist * Math.exp(e.deltaY * 0.0015))); }, {passive: false});
  addEventListener('keydown', e => { if (!root.hidden) { keys.add(e.code); if (e.code === 'Space') e.preventDefault(); } });
  addEventListener('keyup', e => keys.delete(e.code));
  addEventListener('resize', onResize);
  if (navigator.xr) navigator.xr.isSessionSupported('immersive-vr').then(ok => { if (ok) $('wvxr').hidden = false; }).catch(() => {});
  $('wvxr').onclick = async () => {
    try { const s = await navigator.xr.requestSession('immersive-vr', {optionalFeatures: ['local-floor', 'bounded-floor']}); renderer.xr.setReferenceSpaceType('local-floor'); await renderer.xr.setSession(s); firstPerson = true; }
    catch (e) { A.toast('VRを開始できませんでした（' + e.message + '）'); }
  };
  window.__wv = {get pos() { return pos; }, get tiles() { return tiles; }, set yaw(v) { yaw = v; }, set pitch(v) { pitch = v; }, set fp(v) { firstPerson = v; }, set dist(v) { camDist = v; }, dbg: () => ({bld: bldG ? bldG.children.length : -1, inScene: bldG ? scene.children.includes(bldG) : null, extras: extras ? extras.children.length : -1, far: !!far, stat: bStat, ox, oy}), pits: () => { // height outliers on the 1 m ground: points far below / above their 8 neighbours, and steps between tiles
    const out = [], st = []; for (const T of tiles.values()) for (let j = 1; j < TS; j++) for (let i = 1; i < TS; i++) { const v = j * N1 + i, H = T.H; let s2 = 0; for (const o of [-1, 1, -N1, N1, -N1 - 1, -N1 + 1, N1 - 1, N1 + 1]) s2 += H[v + o]; const d = H[v] - s2 / 8; if (Math.abs(d) > 0.8) out.push([+d.toFixed(2), T.K[v], ...A.g2ll(T.ti * TS + i, T.tj * TS + j).map(x => +x.toFixed(5))]); }
    for (const T of tiles.values()) { const R = tiles.get(tileKey(T.ti + 1, T.tj)); if (R) for (let j = 0; j <= TS; j++) { const d = T.H[j * N1 + TS] - R.H[j * N1]; if (Math.abs(d) > 0.05) st.push([+d.toFixed(2), T.ti, T.tj, j]); } }
    return {n: out.length, worst: out.sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])).slice(0, 8), seams: st.length, seamWorst: st.sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])).slice(0, 4)}; }, move: (dx, dz) => { pos.x += dx; pos.z += dz; pos.y = groundAt(pos.x, pos.z); }, teleport: (gx, gy) => { pos.set(gx - ox, groundAt(gx - ox, gy - oy), gy - oy); }, stats, look: (gx, gy, w, sc) => { // photo and drying-reef mask around a spot, as images
    const x0 = gx - w * sc / 2, y0 = gy - w * sc / 2, ph = photoRaster(x0, y0, w, sc) || new Uint8ClampedArray(w * w * 4); const c = cvs(w * 3, w), g = c.getContext('2d'), im = g.createImageData(w, w); im.data.set(ph); g.putImageData(im, 0, 0);
    const f = whiteFlags(ph, w, x0, y0, sc), hh = new Float32Array(w * w); for (let i = 0; i < w * w; i++) hh[i] = baseH(x0 + (i % w + 0.5) * sc, y0 + (Math.floor(i / w) + 0.5) * sc);
    const sm = f ? surfGate(f, w, i => hh[i], acaRaster(x0, y0, w, sc), Math.max(1, Math.round(6 / sc)), Math.max(1, Math.round(3 / sc))) : new Float32Array(w * w), m2 = g.createImageData(w, w);
    for (let i = 0; i < w * w; i++) { const d = Z0 - hh[i]; m2.data[i * 4] = sm[i] * 255; m2.data[i * 4 + 1] = d < 0 ? 120 : Math.max(0, 200 - d * 30); m2.data[i * 4 + 2] = f && f[i] ? 255 : 0; m2.data[i * 4 + 3] = 255; }
    g.putImageData(m2, w, 0);
    const S = L.raw().sat; if (S) { const m3 = g.createImageData(w, w); for (let i = 0; i < w * w; i++) { const sx = Math.floor((x0 + (i % w) * sc) / 20), sy = Math.floor((y0 + Math.floor(i / w) * sc) / 20); if (sx < 0 || sy < 0 || sx >= S.w || sy >= S.h) continue; const q = (sy * S.w + sx) * 4; m3.data.set([S.d[q], S.d[q + 1], S.d[q + 2], 255], i * 4); } g.putImageData(m3, 2 * w, 0); }
    return c.toDataURL(); }, get busy() { return busy || farPending || queue.length > 0; }}; // for testing
}
function onResize() { if (!root || root.hidden) return; renderer.setSize(innerWidth, innerHeight, false); cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix(); }

// ---------- streaming ----------
async function ensureData(gx, gy, R) {
  // a tile still waiting in the app's queue has no promise yet (load() rejects at once), so ask again until all are in
  const M = A.META, span = M.ch * M.st, keys = ['base'];
  for (let cj = Math.floor((gy - R) / span); cj <= Math.floor((gy + R) / span); cj++) for (let ci = Math.floor((gx - R) / span); ci <= Math.floor((gx + R) / span); ci++) {
    const id = ci + '_' + cj; if (A.CSET.has(id)) keys.push('c:' + id); if (A.HSET.has(id)) keys.push('h:' + id);
  }
  for (let t = 0; t < 40; t++) {
    const r = await Promise.allSettled(keys.map(k => A.load(k)));
    if (r.every(x => x.status === 'fulfilled')) return;
    await new Promise(ok => setTimeout(ok, 150));
  }
}
function clearAll() {
  for (const T of tiles.values()) dropTile(T); tiles.clear(); queue = [];
  if (far) { scene.remove(far); far.geometry.dispose(); far = null; }
  if (extras) { scene.remove(extras); extras.traverse(m => { if (m.geometry) m.geometry.dispose(); }); extras = null; }
  if (bldG) { scene.remove(bldG); bldG.traverse(m => { if (m.geometry) m.geometry.dispose(); }); bldG = null; }
  if (capMesh) { scene.remove(capMesh); capMesh.traverse(m => { if (m.geometry) { m.geometry.dispose(); m.material.dispose(); } }); capMesh = null; }
  lat.clear();
}
function dropObjs(T) { for (const k of ['objs', 'grass']) if (T[k]) { scene.remove(T[k]); T[k].traverse(m => { if (m.isInstancedMesh) m.dispose(); else if (m.isLineSegments) m.geometry.dispose(); }); T[k] = null; } }
function dropTile(T) { if (T.mesh) { scene.remove(T.mesh); T.mesh.geometry.dispose(); } if (T.road) { scene.remove(T.road); T.road.geometry.dispose(); } dropObjs(T); }
async function start(gx, gy) {
  busy = true; $('wvbusy').hidden = false; running = false; renderer.setAnimationLoop(null);
  clearAll();
  ox = Math.round(gx / TS) * TS; oy = Math.round(gy / TS) * TS;
  const gen = ++startGen;
  // only the ground around the walker first; the far terrain, buildings and piers follow in the background
  await Promise.all([ensureData(gx, gy, 2 * TS * RING + 200), loadCoast(), L && L.init(A)]);
  if (gen !== startGen) return;
  for (const k of ['lo', 'hi']) if (photo[k]) photo[k].tex.dispose();
  photo.lo = L && L.photoWindow ? L.photoWindow('lo', ox, oy) : null; photo.hi = L && L.photoWindow ? L.photoWindow('hi', ox, oy) : null;
  await Promise.all([photo.lo && photo.lo.ready, photo.hi && photo.hi.ready]);
  setPhotoUniforms();
  await Promise.all([loadTextures(), loadCaptured()]);
  if (gen !== startGen) return;
  buildCaptured(); geos(); applySrc();
  pos.set(gx - ox, 0, gy - oy);
  // start on land near the shore if the spot is deep water, so the first view is of the island
  pos.y = groundAt(pos.x, pos.z);
  update(true);
  while (queue.some(q => q.r <= 1)) step(); // the 3×3 tiles under the walker now, the outer ring while walking
  pos.y = Math.max(groundAt(pos.x, pos.z), pos.y);
  busy = false; $('wvbusy').hidden = true; farPending = true;
  ensureData(gx, gy, FAR + 400).then(() => { if (gen !== startGen) return; buildFar(); buildExtras(); applySrc(); farPending = false; });
  if (!localStorage.getItem('wvinfo')) $('wvinfo').hidden = false;
  running = true; last = performance.now(); renderer.setAnimationLoop(frame);
}
// Move the scene origin to the walker without stopping: the new photo windows and data are loaded while walking,
// then every world object is shifted at once and the far terrain, buildings and filmed 3D are rebuilt in the background.
let recentering = false;
async function recenter() {
  recentering = true; const gen = startGen;
  const nx = Math.round((pos.x + ox) / TS) * TS, ny = Math.round((pos.z + oy) / TS) * TS;
  try {
    await ensureData(nx, ny, 2 * TS * RING + 200);
    const lo = L && L.photoWindow ? L.photoWindow('lo', nx, ny) : null, hi = L && L.photoWindow ? L.photoWindow('hi', nx, ny) : null;
    await Promise.all([lo && lo.ready, hi && hi.ready]);
    if (gen !== startGen) { for (const p of [lo, hi]) if (p) p.tex.dispose(); return; }
    const dx = nx - ox, dz = ny - oy, sh = o => { if (o) { o.position.x -= dx; o.position.z -= dz; } };
    for (const T of tiles.values()) { sh(T.mesh); sh(T.road); sh(T.objs); sh(T.grass); }
    sh(far); sh(extras); sh(bldG); sh(capMesh);
    ox = nx; oy = ny; pos.x -= dx; pos.z -= dz;
    for (const k of ['lo', 'hi']) if (photo[k]) photo[k].tex.dispose();
    photo.lo = lo; photo.hi = hi; setPhotoUniforms();
    update(true);
    farPending = true;
    ensureData(nx, ny, FAR + 400).then(() => { if (gen !== startGen) return; buildFar(); buildExtras(); buildCaptured(); applySrc(); farPending = false; });
  } finally { recentering = false; }
}
function rebuildAll() { const gx = pos.x + ox, gy = pos.z + oy; start(gx, gy); }
function rebuildObjects() { for (const T of tiles.values()) dropObjs(T); update(true); }
function ring(T, ci, cj) { return Math.max(Math.abs(T.ti - ci), Math.abs(T.tj - cj)); }
// decide which tiles / objects are needed around the walker; the work itself is done a bit per frame (step)
function update(force) {
  const gx = pos.x + ox, gy = pos.z + oy, ci = Math.floor(gx / TS), cj = Math.floor(gy / TS);
  if (!force && update.c === ci + ',' + cj) return; update.c = ci + ',' + cj;
  queue = [];
  let dropped = false;
  for (const [k, T] of tiles) { const r = ring(T, ci, cj); if (r > RING + 1) { dropTile(T); tiles.delete(k); dropped = true; } else if (r > OBJ_RING + 1) dropObjs(T); else if (r > GRASS_RING && T.grass) { scene.remove(T.grass); T.grass.traverse(m => { if (m.isInstancedMesh) m.dispose(); }); T.grass = null; } }
  if (dropped) farHole(); // the far terrain must close the gap the dropped tiles leave
  const want = [];
  for (let dj = -RING; dj <= RING; dj++) for (let di = -RING; di <= RING; di++) want.push([ci + di, cj + dj, Math.max(Math.abs(di), Math.abs(dj))]);
  want.sort((a, b) => a[2] - b[2]);
  for (const [ti, tj, r] of want) {
    const T = tiles.get(tileKey(ti, tj));
    if (!T) queue.push({k: 'tile', ti, tj, r});
    if (r <= OBJ_RING && (!T || !T.objs || (r <= GRASS_RING && !T.grass))) queue.push({k: 'obj', ti, tj, grass: r <= GRASS_RING, r});
  }
}
let holeDirty = false;
function step() {
  const t0 = performance.now();
  while (queue.length && performance.now() - t0 < 10) {
    const q = queue.shift(), key = tileKey(q.ti, q.tj);
    if (q.k === 'tile') { if (!tiles.has(key)) { const T = buildTile(q.ti, q.tj); T.mesh.visible = src !== 1; if (T.road) T.road.visible = src !== 1; tiles.set(key, T); holeDirty = true; } }
    else { const T = tiles.get(key); if (!T) continue; if (!T.objs || (q.grass && !T.grass)) { dropObjs(T); const o = buildObjects(T, q.grass); T.objs = o.g; T.grass = o.gr; T.counts = o.counts; o.g.visible = src !== 1; if (o.gr) o.gr.visible = src !== 1; scene.add(o.g); if (o.gr) scene.add(o.gr); } }
  }
  if (holeDirty && !queue.some(q => q.k === 'tile')) { farHole(); holeDirty = false; }
}
function groundAt(x, z) {
  const gx = x + ox, gy = z + oy, T = tiles.get(tileKey(Math.floor(gx / TS), Math.floor(gy / TS)));
  if (T) return hgtT(T, gx - T.ti * TS, gy - T.tj * TS, true);
  return baseH(gx, gy);
}
function classAt(x, z) {
  const gx = x + ox, gy = z + oy, T = tiles.get(tileKey(Math.floor(gx / TS), Math.floor(gy / TS)));
  if (!T) return null; const i = Math.round(gx - T.ti * TS), j = Math.round(gy - T.tj * TS); return T.K[Math.min(TS, j) * N1 + Math.min(TS, i)];
}
function stats() { const s = {tiles: tiles.size, queue: queue.length, objs: {}, cls: {}}; for (const T of tiles.values()) for (const k of T.K) s.cls[k] = (s.cls[k] || 0) + 1; for (const T of tiles.values()) if (T.counts) for (const [k, v] of Object.entries(T.counts)) s.objs[k] = (s.objs[k] || 0) + v; s.bld = bStat; s.farSurf = farSurf.length; s.surfAt = farSurf.filter((_, i) => i % Math.max(1, Math.floor(farSurf.length / 6)) === 0).map(p => A.g2ll(p[0], p[1]).map(v => +v.toFixed(5))); s.calls = renderer.info.render.calls; s.tris = renderer.info.render.triangles; return s; }

// ---------- per frame ----------
const fwd = new THREE.Vector3(), right = new THREE.Vector3();
function frame(now) {
  const dt = Math.min(0.25, (now - last) / 1000 || 0.016); last = now;
  // input: keyboard, joystick, XR controllers
  let mx = joy.x, mz = joy.y, up = vert, xrYaw = null;
  if (keys.has('KeyW') || keys.has('ArrowUp')) mz -= 1; if (keys.has('KeyS') || keys.has('ArrowDown')) mz += 1;
  if (keys.has('KeyA') || keys.has('ArrowLeft')) mx -= 1; if (keys.has('KeyD') || keys.has('ArrowRight')) mx += 1;
  if (keys.has('Space')) up = 1; if (keys.has('KeyC')) up = -1;
  const boost = keys.has('ShiftLeft') || keys.has('ShiftRight') ? 2.5 : 1;
  const xr = renderer.xr.isPresenting;
  if (xr) {
    const s = renderer.xr.getSession();
    for (const src of s.inputSources) { const gp = src.gamepad; if (!gp || gp.axes.length < 4) continue;
      if (src.handedness === 'left') { mx += gp.axes[2]; mz += gp.axes[3]; }
      else { const ax = gp.axes[2]; if (Math.abs(ax) > 0.7) { if (!frame.snap) { yaw -= Math.sign(ax) * Math.PI / 6; frame.snap = true; } } else frame.snap = false; if (Math.abs(gp.axes[3]) > 0.5) up = -Math.sign(gp.axes[3]); } }
    const xc = renderer.xr.getCamera(); const e = new THREE.Euler().setFromQuaternion(xc.getWorldQuaternion(new THREE.Quaternion()), 'YXZ'); xrYaw = e.y;
  }
  const ml = Math.hypot(mx, mz); if (ml > 1) { mx /= ml; mz /= ml; }
  const heading = xrYaw ?? yaw;
  fwd.set(-Math.sin(heading), 0, -Math.cos(heading)); right.set(Math.cos(heading), 0, -Math.sin(heading));
  const g = groundAt(pos.x, pos.z), inWater = tide - g > 1.2, sp = kmh / 3.6 * boost * (inWater ? 0.6 : 1); // m/s; swimming at 60 %
  pos.addScaledVector(fwd, -mz * sp * dt).addScaledVector(right, mx * sp * dt);
  const g2 = groundAt(pos.x, pos.z);
  if (tide - g2 > 1.2) { // in water: swim, free up and down between the seabed and the surface
    pos.y += up * 1.2 * dt; pos.y = Math.min(Math.max(pos.y, g2), tide - 0.9);
    if (pos.y < g2 + 0.01 && !up) pos.y = g2;
  } else pos.y += (g2 - pos.y) * Math.min(1, dt * 12);
  if (pos.y < g2) pos.y = g2;
  if (Math.hypot(pos.x, pos.z) > RECENTER && !busy && !recentering) recenter();
  update(false); step();
  // avatar & camera
  const moving = ml > 0.05; walkPhase += moving ? dt * Math.min(14, 3 + sp * 1.6) : 0;
  avatar.position.copy(pos); avatar.rotation.y = heading; const AU = avatar.userData, sw = moving ? Math.sin(walkPhase) * 0.6 : 0;
  AU.legL.rotation.x = sw; AU.legR.rotation.x = -sw; AU.armL.rotation.x = -sw * 0.7; AU.armR.rotation.x = sw * 0.7;
  avatar.rotation.x = 0; // always upright, facing the view direction
  avatar.visible = !firstPerson && !xr;
  dolly.position.copy(pos); dolly.rotation.set(0, xr ? yaw : 0, 0);
  if (!xr) {
    if (firstPerson) { cam.position.set(0, 1.6, 0); cam.rotation.set(pitch, yaw, 0, 'YXZ'); }
    else {
      const d = camDist, back = new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch) * d, 1.7 - Math.sin(pitch) * d, Math.cos(yaw) * Math.cos(pitch) * d);
      cam.position.copy(back); const cg = groundAt(pos.x + back.x, pos.z + back.z) - pos.y + 0.4; if (cam.position.y < cg) cam.position.y = cg;
      cam.lookAt(dolly.localToWorld(new THREE.Vector3(0, 1.4, 0)));
    }
  }
  // water, underwater look
  sun.position.set(pos.x - 150, pos.y + 300, pos.z - 100); sun.target.position.copy(pos);
  water.position.set(pos.x, tide, pos.z); water.userData.nt.offset.set(now * 0.00001, now * 0.000007); sky.position.copy(pos);
  const eyeY = xr ? renderer.xr.getCamera().getWorldPosition(new THREE.Vector3()).y : cam.getWorldPosition(new THREE.Vector3()).y, under = eyeY < tide;
  if (under) { scene.fog.color.setHex(0x1f7f9a); scene.fog.near = 0.5; scene.fog.far = 38; sky.visible = false; scene.background = new THREE.Color(0x1f7f9a); hemi.intensity = 1.0; }
  else { scene.fog.color.setHex(0xcfe8f5); scene.fog.near = 300; scene.fog.far = 3200; sky.visible = true; scene.background = null; hemi.intensity = 1.2; }
  if (G.uT) G.uT.value = now / 1000; U.uT.value = now / 1000;
  renderer.render(scene, cam);
  if (now - hudT > 250) { hudT = now; hud(g2, under); }
}
function hud(g, under) {
  const k = classAt(pos.x, pos.z), depth = tide - g;
  let what = k === 9 ? '撮影した立体（実測）' : k === 8 ? 'マングローブ（ESA WorldCover）' : k === 7 ? '陸' : k === 10 ? '道路（OpenStreetMap、幅は推定）' : k === 11 ? '干潮で出る礁（写真の白波・海図・Allen Coral Atlas から推定）' : k == null ? '—' : CLS[k];
  $('wvwhere').textContent = depth > 0.05 ? `水深 ${depth.toFixed(1)} m ・ ${what}` : `${what} ・ 標高 ${Math.max(0, g - Z0).toFixed(1)} m`;
  const [lat0, lon0] = A.g2ll(pos.x + ox, pos.z + oy);
  $('wvsub').textContent = `${A.fmtDM(lat0, '北緯', '南緯')} ${A.fmtDM(lon0, '東経', '西経')}${under ? ' ・ 水中' : ''} ・ 細部は推定で補った形`;
}
