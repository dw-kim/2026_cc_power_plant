import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { OutlinePass } from 'three/addons/postprocessing/OutlinePass.js';
import {
  EVENTS, PHASES, STEPS, PRESETS, FLOW_STYLES, LEGEND, INFO, STATUS, VALUES, CALLOUTS,
  STEP_FOCUS, TOTAL_SEC, FPS, MAX_OUTPUT, EFF_GT, EFF_CC, fmt,
} from './config.js';

const TOTAL_FRAMES = TOTAL_SEC * FPS;
const $ = (id) => document.getElementById(id);
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };

// ============================================================ renderer ====
const host = $('viewport');
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.78;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
host.appendChild(renderer.domElement);

const labelRenderer = new CSS2DRenderer();
labelRenderer.setSize(innerWidth, innerHeight);
Object.assign(labelRenderer.domElement.style, { position: 'fixed', inset: '0', pointerEvents: 'none' });
host.appendChild(labelRenderer.domElement);

const scene = new THREE.Scene();
scene.background = (() => {
  const c = document.createElement('canvas'); c.width = 4; c.height = 256;
  const g = c.getContext('2d'); const gr = g.createLinearGradient(0, 0, 0, 256);
  gr.addColorStop(0, '#8ea6bf'); gr.addColorStop(0.5, '#c9d3da'); gr.addColorStop(1, '#ebe5d8');
  g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
})();
scene.fog = new THREE.Fog('#dcd8cf', 700, 2600);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;

scene.add(new THREE.HemisphereLight('#dfe9f5', '#a89f88', 0.55));
const sun = new THREE.DirectionalLight('#fff1dc', 2.1);
sun.position.set(110, 220, 170);
sun.target.position.set(-40, 0, 0);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
Object.assign(sun.shadow.camera, { left: -230, right: 200, top: 200, bottom: -200, near: 10, far: 700 });
sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.4;
scene.add(sun, sun.target);

const camera = new THREE.PerspectiveCamera(42, innerWidth / innerHeight, 0.3, 4000);
camera.position.fromArray(STEPS[0].cam[0]);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.fromArray(STEPS[0].cam[1]);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.495;
controls.minDistance = 4; controls.maxDistance = 900;

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
// ambient occlusion (contact shadows in corners, under pipes and platforms).
// glass, water, see-through shells and flow particles are left out of the AO pass.
const gtao = new GTAOPass(scene, camera, innerWidth, innerHeight);
gtao.updateGtaoMaterial({ radius: 2.2, distanceExponent: 1.6, thickness: 1.5, scale: 1.0, samples: 16 });
gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 5, rings: 2, samples: 16 });
gtao.blendIntensity = 0.85;
const _ov = gtao._overrideVisibility.bind(gtao);
gtao._overrideVisibility = function () {
  _ov();
  this.scene.traverse((o) => {
    if (o.visible && (o.isInstancedMesh || o.isPoints || (o.isMesh && o.material && o.material.transparent))) {
      o.visible = false; this._visibilityCache.push(o);
    }
  });
};
composer.addPass(gtao);
// scenario target highlight: glowing outline on the equipment the current step is about
const outline = new OutlinePass(new THREE.Vector2(innerWidth, innerHeight), scene, camera);
outline.visibleEdgeColor.set('#00e5ff'); outline.hiddenEdgeColor.set('#0a9cc4');
outline.edgeThickness = 2.0; outline.edgeGlow = 0.15;   // crisp line, little glow: a wide glow washes out what it surrounds
composer.addPass(outline);
// threshold above sun-lit white surfaces: only self-lit things (flames, hot banks, particles) bloom
composer.addPass(new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.35, 0.4, 1.25));
composer.addPass(new OutputPass());

// ============================================================== state =====
// ======================================================== layer filter ==
const LAYERS = [
  ['equip', '설비', 'Equipment'], ['struct', '구조', 'Structural'], ['arch', '건축', 'Architectural'],
  ['elec', '전기', 'Electrical'], ['inst', '계장', 'Instrumentation'], ['pipe', '배관', 'Piping'], ['valve', '밸브', 'Valves'],
];
const SITE_ALWAYS = /^(LAND|ROADS|SEA|SEABED|SEAWALL|SITE_DETAIL|LNG_YARD|INTAKE_WATER|OUTFALL_WATER|WARM_PLUME)$/;
function layerOf(name, role) {
  if (SITE_ALWAYS.test(name)) return null;                                     // ground / water: always shown
  if (/^CALLOUT_/.test(name)) return 'inst';
  if (/VALVE/.test(name)) return 'valve';
  if (/^(TR\d|BUS\d|LINE\d|TOWER\d)$/.test(name)) return 'elec';
  if (role === 'pipe') return 'pipe';
  if (role === 'glass' || /^BUILDING/.test(name)) return 'arch';
  if (/FRAME|DETAIL|RACK|CRANE|_STRUCT$|RAILS|PEDESTAL|^STB_(DECK|PIT_FLOOR|BASEMENT_WALL)$/.test(name)) return 'struct';
  return 'equip';
}
const PIPE_MAT = /^CC_(Pipe|Insulation)/;
// is an object actually on screen (itself and every parent visible)?
function shown(o) { for (; o; o = o.parent) if (!o.visible) return false; return true; }

const state = {
  p: 0, playing: true, speed: 0.5, loop: false, time: 0,   // speed 0.5: ~2 min run, ~7 s per step
  tour: true, cut: true, ground: false, flows: true, labels: true,
  layers: Object.fromEntries(LAYERS.map(([k]) => [k, true])),
};
const ev = (name) => { const w = EVENTS[name]; return w ? smooth((state.p - w[0]) / (w[1] - w[0])) : 0; };

// live HUD values (+ ±0.2 % noise during steady operation)
function noise(k) {
  const t = state.time;
  return Math.sin(t * 1.7 + k * 1.3) * 0.5 + Math.sin(t * 3.1 + k * 2.7) * 0.3 + Math.sin(t * 5.3 + k) * 0.2;
}
function values() {
  const v = {}, steady = ev('steady');
  let k = 0;
  for (const [key, d] of Object.entries(VALUES)) {
    const x = d.ev ? d.from + (d.to - d.from) * ev(d.ev) : d.from;
    v[key] = x * (1 + 0.002 * steady * noise(k++));
  }
  v.total = v.gtMW + v.stMW;
  v.eff = (EFF_GT * ev('elec_gt') + (EFF_CC - EFF_GT) * ev('elec_st')) * (1 + 0.002 * steady * noise(20));
  v.dT = v.swOut - v.swIn;
  return v;
}

// ============================================================= polyline ===
class Path {
  constructor(pts) {
    this.p = pts.map((a) => new THREE.Vector3(...a));
    this.cum = [0];
    for (let i = 1; i < this.p.length; i++) this.cum.push(this.cum[i - 1] + this.p[i].distanceTo(this.p[i - 1]));
    this.len = this.cum[this.cum.length - 1] || 1e-6;
  }
  at(s, out) {
    s = Math.min(this.len, Math.max(0, s));
    let lo = 0, hi = this.cum.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (this.cum[m] <= s) lo = m; else hi = m; }
    const seg = this.cum[hi] - this.cum[lo] || 1e-6;
    return out.lerpVectors(this.p[lo], this.p[hi], (s - this.cum[lo]) / seg);
  }
}
function gradient(stops) {
  const cs = stops.map(([t, h]) => [t, new THREE.Color(h)]);
  return (t, out) => {
    if (t <= cs[0][0]) return out.copy(cs[0][1]);
    for (let i = 1; i < cs.length; i++) {
      if (t <= cs[i][0]) return out.lerpColors(cs[i - 1][1], cs[i][1], (t - cs[i - 1][0]) / (cs[i][0] - cs[i - 1][0]));
    }
    return out.copy(cs[cs.length - 1][1]);
  };
}

// ================================================================ flows ===
const particleGeo = new THREE.IcosahedronGeometry(1, 1);
const _v = new THREE.Vector3(), _c = new THREE.Color(), _m = new THREE.Matrix4(), _q = new THREE.Quaternion();
const _s = new THREE.Vector3(), _c2 = new THREE.Color();

class Flow {
  constructor(name, def) {
    const st = FLOW_STYLES[def.type];
    this.name = name; this.event = def.event; this.style = st;
    this.path = new Path(def.points);
    this.n = Math.max(3, Math.min(700, Math.floor(this.path.len / st.spacing)));
    this.grad = gradient(st.colors);
    this.cold = st.cold ? new THREE.Color(st.cold) : null;
    const mat = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.6, 1.6, 1.6), toneMapped: false });
    this.mesh = new THREE.InstancedMesh(particleGeo, mat, this.n);
    this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.mesh.frustumCulled = false;
    for (let i = 0; i < this.n; i++) this.mesh.setColorAt(i, this.grad(i / this.n, _c));
    this.t = Math.random();
  }
  update(dt) {
    const reveal = ev(this.event);
    this.mesh.visible = state.flows && reveal > 0.001;
    if (!this.mesh.visible) return;
    const st = this.style, L = this.path.len;
    const heat = st.heat ? ev(st.heat) : 1;
    this.t = (this.t + (dt * st.speed) / L) % 1;
    for (let i = 0; i < this.n; i++) {
      const u = (i / this.n + this.t) % 1;
      let sc = st.size;
      if (u > reveal) sc = 0;
      else {
        if (st.fadeEnd && u > 1 - st.fadeEnd) sc *= (1 - u) / st.fadeEnd;
        if (u < 0.02) sc *= u / 0.02;
      }
      this.path.at(u * L, _v);
      if (st.clipY && _v.y > st.clipY) sc = 0;                // e.g. exhaust ends at the stack lip (smoke takes over)
      _m.compose(_v, _q, _s.setScalar(Math.max(sc, 1e-4)));
      this.mesh.setMatrixAt(i, _m);
      this.grad(u, _c);
      if (this.cold && heat < 1) _c.lerpColors(this.cold, _c2.copy(_c), heat);
      this.mesh.setColorAt(i, _c);
    }
    this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.instanceColor.needsUpdate = true;
  }
}

// ============================================ condenser steam / droplets ===
class Condensation {
  constructor(cd, hotwell) {
    this.cd = cd; this.hotwell = hotwell;
    this.N = 600;
    const mat = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.05, 1.05, 1.05), toneMapped: false,
      transparent: true, opacity: 0.6, depthWrite: false });
    this.mesh = new THREE.InstancedMesh(particleGeo, mat, this.N);
    this.mesh.frustumCulled = false;
    this.ps = Array.from({ length: this.N }, () => this.spawn({}, true));
    this.white = new THREE.Color('#e8f4ff'); this.drop = new THREE.Color('#6fd3ff');
  }
  spawn(o, random) {
    const h = this.cd.hood, c = this.cd, L = THREE.MathUtils.lerp;
    o.x = L(h.min[0], h.max[0], Math.random());
    o.z = L(h.min[2], h.max[2], Math.random());
    o.y = random ? L(c.min[1] + 1, h.max[1], Math.random()) : h.max[1] + Math.random() * 2;
    o.tx = L(c.min[0] + 1.2, c.max[0] - 1.2, Math.random());
    o.tz = L(c.min[2] + 1.2, c.max[2] - 1.2, Math.random());
    o.vy = 2.5 + Math.random() * 2; o.drop = false; o.r = 0.22 + Math.random() * 0.14;
    return o;
  }
  update(dt) {
    const k = ev('condense');
    this.mesh.visible = state.flows && k > 0.001;
    if (!this.mesh.visible) return;
    const active = Math.floor(this.N * k);
    const surf = this.hotwell ? this.hotwell.position.y + 1.4 * this.hotwell.scale.y : this.cd.hotwellTop;
    for (let i = 0; i < this.N; i++) {
      const o = this.ps[i];
      if (i >= active) { _m.makeScale(0, 0, 0); this.mesh.setMatrixAt(i, _m); continue; }
      if (!o.drop) {
        o.y -= o.vy * dt;
        const f = Math.min(1, dt * 0.9);
        o.x += (o.tx - o.x) * f; o.z += (o.tz - o.z) * f;
        if (o.y < this.cd.tubeTop - Math.random() * 7) { o.drop = true; o.vy = 4 + Math.random() * 3; }
      } else {
        o.vy += 9 * dt; o.y -= o.vy * dt;
        if (o.y < surf) this.spawn(o, false);
      }
      _m.compose(_v.set(o.x, o.y, o.z), _q, _s.setScalar(o.drop ? 0.1 : o.r));
      this.mesh.setMatrixAt(i, _m);
      this.mesh.setColorAt(i, o.drop ? this.drop : this.white);
    }
    this.mesh.instanceMatrix.needsUpdate = true;
    if (this.mesh.instanceColor) this.mesh.instanceColor.needsUpdate = true;
  }
}

// ================================================= steam turbine steam FX ==
// soft billboard puffs: (a) steam swirling through the HP/IP + LP blade path (seen in the
// cut-away), (b) LP exhaust falling into the condenser neck, (c) gland-seal / valve-stem wisps.
const steamTex = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d');
  for (let i = 0; i < 9; i++) {                       // lumpy cloud = several soft blobs
    const x = 64 + (Math.random() - 0.5) * 34, y = 64 + (Math.random() - 0.5) * 34, r = 26 + Math.random() * 22;
    const gr = g.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, 'rgba(255,255,255,0.55)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  }
  return new THREE.CanvasTexture(c);
})();
const steamUniforms = { map: { value: steamTex }, uScale: { value: 1 }, uColor: { value: new THREE.Color(1.5, 1.55, 1.6) } };
function updateSteamScale() {
  steamUniforms.uScale.value = (innerHeight * renderer.getPixelRatio()) / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2));
}

class SteamFX {
  constructor(sd) {
    this.sd = sd;
    this.NS = 900; this.NP = 260; const N = this.NS + this.NP;
    const geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(N * 3); this.size = new Float32Array(N); this.alpha = new Float32Array(N); this.rot = new Float32Array(N);
    geo.setAttribute('position', new THREE.BufferAttribute(this.pos, 3));
    geo.setAttribute('aSize', new THREE.BufferAttribute(this.size, 1));
    geo.setAttribute('aAlpha', new THREE.BufferAttribute(this.alpha, 1));
    geo.setAttribute('aRot', new THREE.BufferAttribute(this.rot, 1));
    const mat = new THREE.ShaderMaterial({
      uniforms: steamUniforms, transparent: true, depthWrite: false,
      vertexShader: `attribute float aSize; attribute float aAlpha; attribute float aRot;
        uniform float uScale; varying float vA; varying float vR;
        void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); vA = aAlpha; vR = aRot;
          gl_PointSize = aSize * uScale / -mv.z; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform sampler2D map; uniform vec3 uColor; varying float vA; varying float vR;
        void main(){ vec2 p = gl_PointCoord - 0.5; float c = cos(vR), s = sin(vR);
          vec2 uv = vec2(c*p.x - s*p.y, s*p.x + c*p.y) + 0.5;
          float a = texture2D(map, uv).a * vA; if (a < 0.004) discard;
          gl_FragColor = vec4(uColor, a); }`,
    });
    this.mesh = new THREE.Points(geo, mat);
    this.mesh.frustumCulled = false; this.mesh.renderOrder = 4;
    this.sw = Array.from({ length: this.NS }, (_, i) => this.spawnSwirl({}, i, true));
    this.pf = Array.from({ length: this.NP }, (_, i) => this.spawnPuff({}, i, true));
  }
  spawnSwirl(o, i, random) {
    o.seg = i % 3;                                   // 0 HP/IP, 1 LP left flow, 2 LP right flow
    o.u = random ? Math.random() * (o.seg ? 1.35 : 1) : 0;
    o.th = Math.random() * Math.PI * 2; o.rf = 0.15 + Math.random() * 0.8;
    o.zz = Math.random() * 2 - 1; o.sp = 0.8 + Math.random() * 0.4; o.rot = Math.random() * 6.28;
    return o;
  }
  spawnPuff(o, i, random) {
    const em = [...this.sd.glands, ...this.sd.vents];
    o.e = i % em.length; o.gland = o.e < this.sd.glands.length;
    const p = em[o.e];
    o.x = p[0] + (Math.random() - 0.5) * 0.3; o.y = p[1] + (Math.random() - 0.5) * 0.3; o.z = p[2] + (Math.random() - 0.5) * 0.3;
    const side = Math.random() < 0.5 ? -1 : 1;
    o.vx = (Math.random() - 0.5) * 0.4; o.vy = (o.gland ? 0.9 : 1.6) + Math.random() * 0.6;
    o.vz = o.gland ? side * (0.6 + Math.random() * 0.6) : (Math.random() - 0.5) * 0.4;
    o.life = 2 + Math.random() * 1.8; o.age = random ? Math.random() * o.life : 0;
    o.rot = Math.random() * 6.28; o.vr = (Math.random() - 0.5) * 0.8;
    return o;
  }
  prof(list, u) {                                    // interpolate [x|offset, hub, tip] profile
    const f = clamp01(u) * (list.length - 1), i = Math.min(list.length - 2, Math.floor(f)), t = f - i;
    const a = list[i], b = list[i + 1];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  }
  update(dt, w) {
    const k = ev('steam_st'), kg = ev('st_spin');
    this.mesh.visible = k > 0.002;
    if (!this.mesh.visible) return;
    const sd = this.sd, P = this.pos;
    for (let i = 0; i < this.NS; i++) {
      const o = this.sw[i];
      o.u += dt * (o.seg ? 0.22 : 0.3) * o.sp * (0.35 + 0.65 * k);
      o.th += dt * (0.8 + Math.min(w, 9) * 0.55); o.rot += dt * 0.6;
      if (o.u > (o.seg ? 1.35 : 1)) this.spawnSwirl(o, i, false);
      let x, y, z, size, env;
      if (o.seg === 0) {
        const [px, hub, tip] = this.prof(sd.hp, o.u), r = hub + (tip - hub) * o.rf;
        x = px; y = sd.axisY + r * Math.sin(o.th); z = sd.axisZ - r * Math.cos(o.th);
        size = 0.7 + 0.6 * o.u; env = Math.min(1, o.u * 6, (1 - o.u) * 6);
      } else {
        const s = o.seg === 1 ? -1 : 1;
        if (o.u <= 1) {
          const [off, hub, tip] = this.prof(sd.lp, o.u), r = hub + (tip - hub) * o.rf;
          x = sd.lpX + s * off; y = sd.axisY + r * Math.sin(o.th); z = sd.axisZ - r * Math.cos(o.th);
          size = 1.0 + 1.6 * o.u; env = Math.min(1, o.u * 5);
        } else {                                     // exhaust: falls down into the condenser neck
          const t = (o.u - 1) / 0.35;
          x = sd.lpX + s * (6.3 - 4.5 * t * o.rf); y = sd.axisY - 3.0 - t * (sd.axisY - 3.0 - sd.exhaustY);
          z = sd.axisZ + o.zz * (3.0 + 1.5 * t);
          size = 2.6 + 1.6 * t; env = 1 - t;
        }
      }
      P[i * 3] = x; P[i * 3 + 1] = y; P[i * 3 + 2] = z;
      this.size[i] = size; this.alpha[i] = 0.3 * k * env; this.rot[i] = o.rot;
    }
    for (let j = 0; j < this.NP; j++) {
      const o = this.pf[j], i = this.NS + j;
      o.age += dt;
      if (o.age > o.life) this.spawnPuff(o, j, false);
      o.x += o.vx * dt; o.y += o.vy * dt; o.z += o.vz * dt; o.rot += o.vr * dt;
      o.vy += 0.25 * dt; o.vx *= 0.99; o.vz *= 0.985;
      const a = o.age / o.life;
      P[i * 3] = o.x; P[i * 3 + 1] = o.y; P[i * 3 + 2] = o.z;
      this.size[i] = 0.4 + a * (o.gland ? 2.6 : 3.4);
      this.alpha[i] = (o.gland ? 0.4 : 0.5) * kg * Math.min(1, a * 5) * (1 - a);
      this.rot[i] = o.rot;
    }
    const g = this.mesh.geometry;
    g.attributes.position.needsUpdate = true; g.attributes.aSize.needsUpdate = true;
    g.attributes.aAlpha.needsUpdate = true; g.attributes.aRot.needsUpdate = true;
  }
}

// ===================================================== rotor speed / blur ==
// spin-up curve: a slow, clearly visible turning-gear roll first, then a steep (cubic) run-up
// to a very fast spin. Past the frame-rate limit the blades would strobe, so radial-streak
// motion-blur discs fade in over each blade row as the speed climbs.
const SPIN = { gt: { ev: 'gt_spin', slow: 0.45, max: 62 }, st: { ev: 'st_spin', slow: 0.35, max: 55 } };
function spinTarget(kind) {
  const c = SPIN[kind], s = ev(c.ev);
  return s <= 0.0005 ? 0 : c.slow + (c.max - c.slow) * s * s * s;
}
const blurTex = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 512;
  const g = c.getContext('2d'); g.translate(256, 256); g.lineCap = 'round';
  for (let i = 0; i < 1400; i++) {                 // concentric streaks of random length / brightness
    const r = 30 + Math.random() * 226, a0 = Math.random() * Math.PI * 2, len = 0.4 + Math.random() * 2.2;
    g.strokeStyle = `rgba(255,255,255,${0.05 + Math.random() * 0.22})`;
    g.lineWidth = 0.6 + Math.random() * 1.8;
    g.beginPath(); g.arc(0, 0, r, a0, a0 + len); g.stroke();
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
})();
const BLUR_TINT = { c: '#e9eef3', h: '#e2b878' };
function makeBlur(name, def) {
  const grp = new THREE.Group();
  for (const [x, hub, tip, kind] of def.rows) {
    const geo = new THREE.RingGeometry(hub, tip, 64, 1);
    // planar UVs scaled so the texture centre sits on the axis (texture radius 256px = tip)
    const uv = geo.attributes.uv, p = geo.attributes.position;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, 0.5 + p.getX(i) / (2 * tip), 0.5 + p.getY(i) / (2 * tip));
    const m = new THREE.MeshBasicMaterial({ map: blurTex, color: BLUR_TINT[kind], transparent: true, opacity: 0,
      depthWrite: false, side: THREE.DoubleSide });
    const d = new THREE.Mesh(geo, m);
    d.rotation.y = Math.PI / 2;
    d.position.set(x, def.center[0], def.center[1]);
    d.renderOrder = 2;
    grp.add(d);
  }
  grp.userData.rotor = name;
  return grp;
}

// ================================================== combustor flame FX ==
// 3D simplex-ish value noise + fbm shared by the flame shaders
const NOISE_GLSL = `
  vec3 h3(vec3 p){ p = vec3(dot(p,vec3(127.1,311.7,74.7)), dot(p,vec3(269.5,183.3,246.1)), dot(p,vec3(113.5,271.9,124.6)));
    return -1.0 + 2.0*fract(sin(p)*43758.5453123); }
  float gn(vec3 p){ vec3 i = floor(p), f = fract(p), u = f*f*(3.0-2.0*f);
    return mix(mix(mix(dot(h3(i),f), dot(h3(i+vec3(1,0,0)),f-vec3(1,0,0)),u.x),
                   mix(dot(h3(i+vec3(0,1,0)),f-vec3(0,1,0)), dot(h3(i+vec3(1,1,0)),f-vec3(1,1,0)),u.x),u.y),
               mix(mix(dot(h3(i+vec3(0,0,1)),f-vec3(0,0,1)), dot(h3(i+vec3(1,0,1)),f-vec3(1,0,1)),u.x),
                   mix(dot(h3(i+vec3(0,1,1)),f-vec3(0,1,1)), dot(h3(i+vec3(1,1,1)),f-vec3(1,1,1)),u.x),u.y),u.z); }
  float fbm(vec3 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 4; i++){ s += a*gn(p); p = p*2.03 + 17.1; a *= 0.5; } return s*0.5+0.5; }
  // black-body-ish ramp: 0 dark red -> orange -> yellow -> white
  vec3 fireRamp(float k){ k = clamp(k, 0.0, 1.0);
    vec3 c = mix(vec3(0.35,0.02,0.0), vec3(1.0,0.28,0.02), smoothstep(0.0,0.35,k));
    c = mix(c, vec3(1.0,0.62,0.12), smoothstep(0.3,0.65,k));
    return mix(c, vec3(1.0,0.93,0.75), smoothstep(0.65,1.0,k)); }`;

class FlameFX {
  // meshes: GT*_FLAME (12 tapered liner tubes each, inlet at min x, exit at max x)
  constructor(meshes) {
    this.u = { uTime: { value: 0 }, uFl: { value: 0 }, uScale: steamUniforms.uScale };
    this.group = new THREE.Group();
    this.gts = [];
    const tongues = [];
    for (const m of meshes) {
      m.updateWorldMatrix(true, false);
      const box = new THREE.Box3().setFromObject(m), c = box.getCenter(new THREE.Vector3());
      const x0 = box.min.x + 0.35, x1 = box.max.x - 0.25;
      this.gts.push({ cy: c.y, cz: c.z, x0, x1 });
      // liner: per-vertex axial coordinate (0 inlet .. 1 exit)
      const g = m.geometry, p = g.attributes.position, t = new Float32Array(p.count), v = new THREE.Vector3();
      for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld); t[i] = clamp01((v.x - x0) / (x1 - x0)); }
      g.setAttribute('aT', new THREE.BufferAttribute(t, 1));
      m.material = this.linerMat();
      m.renderOrder = 3; m.castShadow = false;
      // flame tongues: lathe profile along each can, from the fuel nozzles towards the transition piece
      for (let i = 0; i < 12; i++) {
        const a = 2 * Math.PI * (i + 0.5) / 12;
        const p0 = new THREE.Vector3(x0, c.y + 2.65 * Math.sin(a), c.z - 2.65 * Math.cos(a));
        const p1 = new THREE.Vector3(x1, c.y + 1.9 * Math.sin(a), c.z - 1.9 * Math.cos(a));
        const d = p1.clone().sub(p0), len = d.length(); d.normalize();
        const prof = [];
        for (let k = 0; k <= 16; k++) {
          const s = k / 16;   // nozzle jet: narrow at the tip, flares out, then a short licking taper
          const r = (0.05 + 0.21 * Math.pow(Math.sin(Math.PI / 2 * Math.min(1, s / 0.42)), 0.8)) * (1 - 0.96 * s * s * s);
          prof.push(new THREE.Vector2(r + 0.003, s * len * 0.78));
        }
        const lg = new THREE.LatheGeometry(prof, 20);
        lg.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d));
        lg.translate(p0.x + d.x * 0.05, p0.y + d.y * 0.05, p0.z + d.z * 0.05);
        const n = lg.attributes.position.count;
        lg.setAttribute('aSeed', new THREE.BufferAttribute(new Float32Array(n).fill(i * 7.31 + tongues.length * 0.17), 1));
        lg.setAttribute('aDir', new THREE.BufferAttribute(new Float32Array(n * 3).map((_, j) => d.getComponent(j % 3)), 3));
        tongues.push(lg);
      }
    }
    if (tongues.length) {
      this.tongue = new THREE.Mesh(mergeGeometries(tongues), this.tongueMat());
      this.tongue.renderOrder = 4; this.tongue.frustumCulled = false;
      this.group.add(this.tongue);
    }
    this.initHotGas();
    this.initEmbers();
    this.lights = this.gts.map((gt) => {
      const l = new THREE.PointLight('#ff2a10', 0, 20, 1.8);
      l.position.set((gt.x0 + gt.x1) / 2, gt.cy, gt.cz);
      l.userData.base = l.position.clone();
      this.group.add(l);
      return l;
    });
    this.flick = this.lights.map(() => 1);
  }
  linerMat() {
    return new THREE.ShaderMaterial({
      uniforms: this.u, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.NormalBlending,   // normal: paints red over the light scene instead of washing to pink
      vertexShader: `attribute float aT; varying float vT; varying vec3 vW, vN, vV;
        void main(){ vT = aT; vec4 w = modelMatrix * vec4(position,1.0); vW = w.xyz;
          vN = normalize(mat3(modelMatrix) * normal); vV = normalize(cameraPosition - w.xyz);
          gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: `uniform float uTime, uFl; varying float vT; varying vec3 vW, vN, vV; ${NOISE_GLSL}
        void main(){
          float ndv = abs(dot(normalize(vN), normalize(vV)));
          vec3 q = vW * vec3(1.4, 3.0, 3.0) - vec3(uTime * 3.0, 0.0, 0.0);
          float n = fbm(q);
          float streak = smoothstep(0.4, 0.8, n);
          // amber inner-wall glow lit by the jets, deepening to red towards the transition piece
          vec3 col = mix(vec3(0.85, 0.04, 0.06), vec3(0.4, 0.01, 0.03), smoothstep(0.3, 1.0, vT));
          float rim = pow(1.0 - ndv, 2.0);                                         // hot liner wall seen edge-on
          float a = (0.05 + 0.16 * streak) * (0.5 + 0.5 * ndv) + rim * 0.22;
          a *= smoothstep(0.0, 0.08, vT);                                           // no disc on the inlet cap
          a *= 1.0 - 0.75 * smoothstep(25.0, 80.0, length(cameraPosition - vW));   // seen from afar the stacked layers read as fog
          gl_FragColor = vec4(col * (0.8 + 0.4 * streak), min(1.0, a * 1.8) * uFl);
        }`,
    });
  }
  tongueMat() {
    return new THREE.ShaderMaterial({
      uniforms: this.u, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
      vertexShader: `uniform float uTime, uFl; attribute float aSeed; attribute vec3 aDir;
        varying float vT, vS; varying vec3 vW, vN, vV; ${NOISE_GLSL}
        void main(){ vT = uv.y; vS = aSeed;
          vec3 p = position;
          float w = gn(vec3(uv.y * 3.0 - uTime * 4.0, aSeed, uTime * 1.3));
          vec3 side = normalize(cross(aDir, vec3(0.0, 1.0, 0.001)));
          vec3 up = cross(side, aDir);
          p += (side * w + up * gn(vec3(uv.y * 2.5 - uTime * 3.3, aSeed + 9.0, uTime))) * 0.18 * uv.y * uv.y;
          p += normal * gn(p * 4.0 - aDir * uTime * 6.0) * 0.05;                    // surface boil
          p -= aDir * (1.0 - uFl) * uv.y * 1.6;                                     // tongue grows with firing
          vec4 wp = modelMatrix * vec4(p, 1.0); vW = wp.xyz;
          vN = normalize(mat3(modelMatrix) * normal); vV = normalize(cameraPosition - wp.xyz);
          gl_Position = projectionMatrix * viewMatrix * wp; }`,
      fragmentShader: `uniform float uTime, uFl; varying float vT, vS; varying vec3 vW, vN, vV; ${NOISE_GLSL}
        void main(){
          float ndv = abs(dot(normalize(vN), normalize(vV)));
          float n = fbm(vW * vec3(2.2, 4.5, 4.5) - vec3(uTime * 7.0, 0.0, 0.0) + vS);
          float tipCut = smoothstep(1.0, 0.5, vT + (n - 0.5) * 0.6);             // ragged, licking tip
          float body = pow(ndv, 1.2);                                              // thick in the middle, wispy edges
          // white-hot jet core straight out of the nozzle, saturated orange sheath, dark red fringe
          float core = pow(ndv, 3.0) * smoothstep(0.8, 0.0, vT + (n - 0.5) * 0.3);
          vec3 sheath = mix(vec3(0.9, 0.14, 0.02), vec3(1.0, 0.42, 0.06), clamp(ndv * 1.3 - vT * 0.5, 0.0, 1.0));
          vec3 col = mix(sheath, vec3(1.0, 0.9, 0.68), core);
          float lick = smoothstep(0.3, 0.72, n);                                    // contrasty turbulent licks
          float a = body * tipCut * smoothstep(0.0, 0.04, vT) * (0.35 + 0.9 * lick) + core * 0.6;
          a *= 1.0 - 0.6 * smoothstep(25.0, 80.0, length(cameraPosition - vW));     // less bloom halo when far away
          if (a < 0.003) discard;
          gl_FragColor = vec4(col * (1.15 + 1.5 * core) * uFl, min(1.0, a) * uFl);
        }`,
    });
  }
  // crimson hot combustion gas billowing from the can exits through the turbine and exhaust diffuser
  initHotGas() {
    const geos = [];
    for (const gt of this.gts) {
      const xs = gt.x1 - 0.3, xe = xs + 16, prof = [];
      for (let k = 0; k <= 40; k++) {
        const x = xs + (xe - xs) * k / 40;
        const r = x < -68 ? 2.12 + 0.1 * Math.max(0, x + 75.6)                     // just inside the turbine casing, over the blade shrouds
                          : 2.85 + 0.7 * clamp01((x + 68) / 10);                // exhaust diffuser
        prof.push(new THREE.Vector2(r, x - xs));
      }
      const g = new THREE.LatheGeometry(prof, 48);
      g.rotateZ(-Math.PI / 2);                                                  // lathe axis Y -> +X
      g.translate(xs, gt.cy, gt.cz);
      geos.push(g);
    }
    const mat = new THREE.ShaderMaterial({
      uniforms: this.u, transparent: true, depthWrite: false, side: THREE.DoubleSide,
      vertexShader: `varying float vT; varying vec3 vW, vN, vV;
        void main(){ vT = uv.y; vec4 w = modelMatrix * vec4(position,1.0); vW = w.xyz;
          vN = normalize(mat3(modelMatrix) * normal); vV = normalize(cameraPosition - w.xyz);
          gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: `uniform float uTime, uFl; varying float vT; varying vec3 vW, vN, vV; ${NOISE_GLSL}
        void main(){
          float ndv = abs(dot(normalize(vN), normalize(vV)));
          vec3 q = vW * vec3(0.7, 1.5, 1.5) - vec3(uTime * 4.5, 0.0, 0.0);
          float n = fbm(q + fbm(q * 0.6 + uTime * 0.3) * 1.8);                    // domain-warped billows
          float puff = smoothstep(0.32, 0.75, n);
          vec3 col = mix(vec3(0.3, 0.0, 0.03), vec3(0.85, 0.03, 0.07), puff);
          col = mix(col, vec3(1.0, 0.2, 0.08), smoothstep(0.18, 0.0, vT) * puff);   // a touch hotter at the cans
          float a = 0.45 + 0.45 * puff;
          a *= smoothstep(0.0, 0.05, vT) * smoothstep(1.0, 0.6, vT) * smoothstep(0.0, 0.6, uFl);
          if (a < 0.004) discard;
          gl_FragColor = vec4(col * 1.15, min(1.0, a * 1.15));
        }`,
    });
    this.gas = new THREE.Mesh(mergeGeometries(geos), mat);
    this.gas.renderOrder = 3; this.gas.frustumCulled = false;
    this.group.add(this.gas);
  }
  initEmbers() {
    const N = this.gts.length * 110;
    this.N = N;
    const geo = new THREE.BufferGeometry();
    this.ePos = new Float32Array(N * 3); this.eA = new Float32Array(N); this.eSz = new Float32Array(N); this.eK = new Float32Array(N);
    geo.setAttribute('position', new THREE.BufferAttribute(this.ePos, 3));
    geo.setAttribute('aAlpha', new THREE.BufferAttribute(this.eA, 1));
    geo.setAttribute('aSize', new THREE.BufferAttribute(this.eSz, 1));
    geo.setAttribute('aHeat', new THREE.BufferAttribute(this.eK, 1));
    const mat = new THREE.ShaderMaterial({
      uniforms: this.u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `attribute float aAlpha, aSize, aHeat; uniform float uScale; varying float vA, vK;
        void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vA = aAlpha; vK = aHeat;
          gl_PointSize = max(1.5, aSize * uScale / -mv.z); gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `varying float vA, vK; ${NOISE_GLSL}
        void main(){ float r = length(gl_PointCoord - 0.5) * 2.0; if (r > 1.0) discard;
          float a = (smoothstep(1.0, 0.0, r) * 0.6 + smoothstep(0.35, 0.0, r)) * vA;
          gl_FragColor = vec4(fireRamp(vK) * 2.2, a); }`,
    });
    this.embers = new THREE.Points(geo, mat);
    this.embers.frustumCulled = false; this.embers.renderOrder = 5;
    this.group.add(this.embers);
    this.ep = Array.from({ length: N }, (_, i) => this.spawnEmber({}, i, true));
  }
  spawnEmber(o, i, random) {
    o.g = i % this.gts.length;
    o.th = 2 * Math.PI * (Math.floor(Math.random() * 12) + 0.5) / 12 + (Math.random() - 0.5) * 0.25;
    o.r = 1.75 + Math.random() * 0.35;
    o.u = random ? Math.random() : 0;
    o.sp = 0.9 + Math.random() * 0.9;
    o.sw = 1.2 + Math.random() * 1.6;           // swirl rate (rad / unit travel)
    o.sz = 0.05 + Math.random() * 0.09;
    o.ph = Math.random() * 6.28;
    return o;
  }
  update(dt, time, fl) {
    const on = fl > 0.002;
    this.group.visible = on;
    if (!on) return;
    this.u.uTime.value = time; this.u.uFl.value = Math.sqrt(fl);   // flame catches fast after ignition
    // light: smoothed random flicker instead of a sine
    this.lights.forEach((l, i) => {
      this.flick[i] += ((0.75 + Math.random() * 0.5) - this.flick[i]) * Math.min(1, dt * 18);
      l.intensity = fl * 240 * this.flick[i];
      l.position.copy(l.userData.base).x += Math.sin(time * 13 + i) * 0.25;
    });
    // embers: shed from the can exits, swirled through the turbine stages
    const P = this.ePos;
    for (let i = 0; i < this.N; i++) {
      const o = this.ep[i], gt = this.gts[o.g];
      o.u += dt * o.sp * 0.9;
      if (o.u > 1) this.spawnEmber(o, i, false);
      const u = o.u, th = o.th + u * o.sw, r = o.r - 0.35 * u + 0.05 * Math.sin(time * 9 + o.ph);
      P[i * 3] = gt.x1 - 0.6 + u * 7.0;
      P[i * 3 + 1] = gt.cy + r * Math.sin(th);
      P[i * 3 + 2] = gt.cz - r * Math.cos(th);
      this.eA[i] = fl * Math.min(1, u * 8) * (1 - u) * (0.6 + 0.4 * Math.sin(time * 30 + o.ph));
      this.eK[i] = 0.95 - u * 0.75;
      this.eSz[i] = o.sz * (1 - 0.4 * u);
    }
    const a = this.embers.geometry.attributes;
    a.position.needsUpdate = a.aAlpha.needsUpdate = a.aHeat.needsUpdate = a.aSize.needsUpdate = true;
  }
}

// ================================================== stack exhaust smoke ==
// soft puffs billowing from each stack lip: rise fast, slow down, swell, drift downwind and fade
class StackSmoke {
  constructor(tops) {
    this.tops = tops; this.PER = 660; const N = this.N = tops.length * this.PER;   // 3x the old 220: same density over a 3x longer plume
    const geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(N * 3); this.size = new Float32Array(N); this.alpha = new Float32Array(N);
    this.rot = new Float32Array(N); this.shade = new Float32Array(N);
    geo.setAttribute('position', new THREE.BufferAttribute(this.pos, 3));
    geo.setAttribute('aSize', new THREE.BufferAttribute(this.size, 1));
    geo.setAttribute('aAlpha', new THREE.BufferAttribute(this.alpha, 1));
    geo.setAttribute('aRot', new THREE.BufferAttribute(this.rot, 1));
    geo.setAttribute('aShade', new THREE.BufferAttribute(this.shade, 1));
    const mat = new THREE.ShaderMaterial({
      uniforms: { map: steamUniforms.map, uScale: steamUniforms.uScale }, transparent: true, depthWrite: false,
      vertexShader: `attribute float aSize, aAlpha, aRot, aShade; uniform float uScale; varying float vA, vR, vS;
        void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vA = aAlpha; vR = aRot; vS = aShade;
          gl_PointSize = aSize * uScale / -mv.z; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform sampler2D map; varying float vA, vR, vS;
        void main(){ vec2 p = gl_PointCoord - 0.5; float c = cos(vR), s = sin(vR);
          vec2 uv = vec2(c*p.x - s*p.y, s*p.x + c*p.y) + 0.5;
          float t = texture2D(map, uv).a; float a = t * vA; if (a < 0.004) discard;
          // fake self-shadowing: denser middle a bit darker, lit top-left rim brighter
          vec3 col = vec3(vS) * (0.82 + 0.35 * (0.5 - p.y) + 0.12 * (0.5 - p.x)) * (1.0 - 0.18 * t);
          gl_FragColor = vec4(col, a); }`,
    });
    this.mesh = new THREE.Points(geo, mat);
    this.mesh.frustumCulled = false; this.mesh.renderOrder = 6;
    this.wind = new THREE.Vector3(2.2, 0, 0.9);
    this.ps = Array.from({ length: N }, (_, i) => this.spawn({}, i, true));
    this.order = Array.from({ length: N }, (_, i) => i);
  }
  spawn(o, i, random) {
    const top = this.tops[Math.floor(i / this.PER)], a = Math.random() * Math.PI * 2, r = Math.sqrt(Math.random()) * 1.4;
    o.x = top.x + Math.cos(a) * r; o.y = top.y + 2.2; o.z = top.z + Math.sin(a) * r;
    o.vx = Math.cos(a) * 0.5; o.vy = 6 + Math.random() * 3; o.vz = Math.sin(a) * 0.5;
    o.life = 18 + Math.random() * 12; o.age = 0;                                  // 3x the old 6-10 s: plume travels ~3x farther
    o.s0 = 6.5 + Math.random() * 2.5; o.grow = 1.0 + Math.random() * 0.8;
    o.rot = Math.random() * 6.28; o.vr = (Math.random() - 0.5) * 0.5;
    o.shade = 0.62 + Math.random() * 0.22;
    if (random) { const t = Math.random() * o.life; for (let k = 0; k < 30; k++) this.step(o, t / 30); }
    return o;
  }
  step(o, dt) {
    o.age += dt;
    o.vy *= Math.exp(-0.45 * dt); o.vx *= Math.exp(-0.6 * dt); o.vz *= Math.exp(-0.6 * dt);   // buoyant jet slows down
    const w = Math.min(1, o.age / 2.5);                                                       // wind takes over as it rises
    o.x += (o.vx + this.wind.x * w) * dt; o.y += (o.vy + 0.6) * dt; o.z += (o.vz + this.wind.z * w) * dt;
    o.rot += o.vr * dt;
  }
  update(dt, k) {
    this.mesh.visible = k > 0.002;
    if (!this.mesh.visible) return;
    const cam = camera.position;
    for (let i = 0; i < this.N; i++) {
      const o = this.ps[i];
      this.step(o, dt);
      if (o.age > o.life) this.spawn(o, i, false);
      const u = o.age / o.life;
      o.d = (o.x - cam.x) ** 2 + (o.y - cam.y) ** 2 + (o.z - cam.z) ** 2;
      o.sz = o.s0 + o.grow * o.age * (1 + o.age * 0.015);                           // gentler spread over the longer life
      o.a = k * 0.85 * Math.min(1, o.age / 0.2) * Math.pow(1 - u, 1.6);
    }
    this.order.sort((a, b) => this.ps[b].d - this.ps[a].d);                                  // back to front
    for (let j = 0; j < this.N; j++) {
      const o = this.ps[this.order[j]];
      this.pos[j * 3] = o.x; this.pos[j * 3 + 1] = o.y; this.pos[j * 3 + 2] = o.z;
      this.size[j] = o.sz; this.alpha[j] = o.a; this.rot[j] = o.rot; this.shade[j] = o.shade;
    }
    const at = this.mesh.geometry.attributes;
    at.position.needsUpdate = at.aSize.needsUpdate = at.aAlpha.needsUpdate = at.aRot.needsUpdate = at.aShade.needsUpdate = true;
  }
}

// ===================================================== buried pipe X-ray ==
// Buried CW lines are hidden by the ground / road. Draw their below-grade part a second time with an
// inverted depth test (only where covered) as a dashed hidden-line outline, so buried pipes read clearly
// different from solid above-ground equipment, and plant marker posts along the route like a real site.
const BURIED = {
  pipes: { CW_DISCHARGE: '#b06cff', CW_SUPPLY: '#4f9bff', CW_SUPPLY_A: '#4f9bff', CW_SUPPLY_B: '#4f9bff' },
  posts: [  // three.js x,z polylines on open ground + post colour
    { pts: [[-10, 21], [25, 21], [25, 48]], col: '#8a3fd0' },
    { pts: [[-100, 48], [-100, 42], [-62, 42], [-62, 38]], col: '#1a6bff' },
  ],
};
function xrayMaterial(color) {
  return new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(color) }, uTime: xrayTime, uOn: { value: 1 } },
    transparent: true, depthWrite: false, depthFunc: THREE.GreaterDepth,
    vertexShader: `varying vec3 vN, vV, vW;
      void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz;
        vN = normalize(mat3(modelMatrix) * normal); vV = normalize(cameraPosition - w.xyz);
        gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uTime, uOn; varying vec3 vN, vV, vW;
      void main(){
        if (vW.y > -0.05) discard;                                                // only the part below grade
        float rim = 1.0 - abs(dot(normalize(vN), normalize(vV)));
        float edge = smoothstep(0.25, 0.6, rim);                                  // outline only: shape, no fill
        float dash = step(0.3, fract((vW.x + vW.z) * 0.35));                         // hidden-line dashes (drawing convention)
        float a = (0.14 + 0.8 * edge * dash) * uOn;
        if (a < 0.01) discard;
        gl_FragColor = vec4(mix(uColor * 0.9, uColor * 1.3 + 0.1, edge), a);
      }`,
  });
}
const xrayTime = { value: 0 };
class BuriedXRay {
  constructor(model) {
    this.group = new THREE.Group();
    this.mats = [];
    for (const [name, col] of Object.entries(BURIED.pipes)) {
      const o = model.getObjectByName(name);
      if (!o) continue;
      const meshes = []; o.traverse((m) => { if (m.isMesh) meshes.push(m); });
      meshes.forEach((m) => {
        const mat = xrayMaterial(col);
        const g = new THREE.Mesh(m.geometry, mat);
        g.renderOrder = 7; g.raycast = () => {};
        m.add(g); this.mats.push(mat);
      });
    }
    // marker posts every ~12 m beside the route (kept off the roads)
    const postGeo = new THREE.CylinderGeometry(0.09, 0.09, 1.1, 8).translate(0, 0.55, 0);
    const capGeo = new THREE.CylinderGeometry(0.16, 0.16, 0.28, 10).translate(0, 1.1, 0);
    for (const d of BURIED.posts) {
      const spots = [];
      for (let i = 0; i < d.pts.length - 1; i++) {
        const a = new THREE.Vector2(...d.pts[i]), b = new THREE.Vector2(...d.pts[i + 1]);
        const dir = b.clone().sub(a), L = dir.length(); dir.normalize();
        for (let t = 6; t < L - 1; t += 12) {
          const p = a.clone().addScaledVector(dir, t).addScaledVector(new THREE.Vector2(-dir.y, dir.x), 2.0);
          if (Math.abs(p.x - 14) < 4.5) continue;                               // N-S road
          spots.push(p);
        }
      }
      const pm = new THREE.InstancedMesh(postGeo, new THREE.MeshStandardMaterial({ color: '#f2f2ee', roughness: 0.6 }), spots.length);
      const cm = new THREE.InstancedMesh(capGeo, new THREE.MeshStandardMaterial({ color: d.col, roughness: 0.5, emissive: d.col, emissiveIntensity: 0.3 }), spots.length);
      spots.forEach((p, i) => { _m.makeTranslation(p.x, 0, p.y); pm.setMatrixAt(i, _m); cm.setMatrixAt(i, _m); });
      pm.castShadow = cm.castShadow = true;
      this.group.add(pm, cm);
    }
  }
  update(time) {
    xrayTime.value = time;
    const on = state.ground ? 0 : 1;                        // see-through ground already shows the real pipe
    this.mats.forEach((m) => { m.uniforms.uOn.value = on; });
  }
}

// ======================================================== animated water ==
// Sea / intake / outfall water are flat boxes, so waves are drawn by bending the shading normal (no vertex
// displacement): 3 swells + 2 drifting noise octaves, advected by an optional current (flow, m/s in x/z).
// Sea only: foam along the coast line and around the moored LNG carrier's hull.
const waterTime = { value: 0 };
const WATER_GLSL = `
  varying vec3 vWPos;
  uniform float uTime, uStrength, uFoam, uCoastZ; uniform vec2 uFlow; uniform vec4 uShip;
  float wHash(vec2 p) {                                              // sin-free hash: stable at large world coords
    vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z);
  }
  float wNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f);
    return mix(mix(wHash(i), wHash(i + vec2(1.0, 0.0)), u.x), mix(wHash(i + vec2(0.0, 1.0)), wHash(i + vec2(1.0, 1.0)), u.x), u.y);
  }
  float wHeight(vec2 p) {
    float t = uTime;
    vec2 q = p - uFlow * t;                                            // ripples drift with the current
    float h = sin(dot(p, vec2(0.08, 0.05)) + t * 0.9) * 0.5            // long swells (~50-70 m)
            + sin(dot(p, vec2(-0.05, 0.11)) + t * 1.3) * 0.35
            + sin(dot(p, vec2(0.17, -0.07)) + t * 1.9) * 0.2;
    h += (wNoise(q * 0.18 + vec2(t * 0.12, t * 0.07)) - 0.5) * 0.9;    // choppy ripples (~5 m)
    h += (wNoise(q * 0.55 - vec2(t * 0.2, -t * 0.15)) - 0.5) * 0.35;   // fine ripples (~2 m)
    return h;
  }`;
function addWaves(mat, { flow = [0, 0], strength = 0.6, foam = false } = {}) {
  const U = {
    uTime: waterTime, uFlow: { value: new THREE.Vector2(...flow) }, uStrength: { value: strength },
    uFoam: { value: foam ? 1 : 0 }, uCoastZ: { value: 60.5 },          // sea wall line (three z); the sea lies at z > uCoastZ
    uShip: { value: new THREE.Vector4(0, 0, 0, 0) },                    // hull centre xz + half extents xz
  };
  mat.userData.waves = U;
  mat.customProgramCacheKey = () => 'water-waves';
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>\n${WATER_GLSL}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec2 wp = vWPos.xz; const float we = 0.5;
        float wh = wHeight(wp);
        vec2 wg = vec2(wHeight(wp + vec2(we, 0.0)) - wHeight(wp - vec2(we, 0.0)),
                       wHeight(wp + vec2(0.0, we)) - wHeight(wp - vec2(0.0, we))) / (2.0 * we);
        float wFade = 1.0 - 0.7 * smoothstep(150.0, 700.0, length(cameraPosition - vWPos));   // calm far away (no shimmer)
        diffuseColor.rgb *= 0.82 + 0.36 * clamp(wh * 0.6 + 0.5, 0.0, 1.0);                      // lighter crests, darker troughs
        float wFoam = 0.0;
        if (uFoam > 0.5) {
          float n = wNoise(wp * 0.35 + vec2(uTime * 0.3, 0.0)) * 0.6 + wNoise(wp * 1.1 - vec2(0.0, uTime * 0.4)) * 0.4;
          float coast = (1.0 - smoothstep(uCoastZ + 0.3, uCoastZ + 6.0, vWPos.z)) * (0.6 + 0.4 * sin(uTime * 0.8 + vWPos.x * 0.05));
          vec2 d = abs(wp - uShip.xy) - uShip.zw;
          float sd = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
          float hull = uShip.z > 0.0 ? (1.0 - smoothstep(0.0, 2.5, sd)) * (0.7 + 0.3 * sin(uTime * 1.1 + vWPos.x * 0.2)) : 0.0;
          float m = max(coast, hull);
          wFoam = clamp(m * smoothstep(0.35, 0.75, n + 0.25 * m), 0.0, 1.0);
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.9, 0.94, 0.96), wFoam * 0.85);
          diffuseColor.a = max(diffuseColor.a, wFoam);
        }`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.9, wFoam);')
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        normal = normalize(mat3(viewMatrix) * normalize(vec3(-wg.x * uStrength * wFade, 1.0, -wg.y * uStrength * wFade)));`);
  };
  mat.needsUpdate = true;
}

// ========================================================= model loading ==
const R = {
  shells: [], pipes: [], glass: [], land: [], sea: [], rotors: [], pickables: [], flows: [], labels: [], callouts: [],
  flame: null, banks: {}, tubes: null, hotwell: null, warm: null, plume: null, flameLights: [],
};
const TAME_MATS = { CC_Enclosure: ['#b7c0c8', 0.88, 0.05], CC_EnclosureRib: ['#a3adb7', 0.8, 0.15], CC_FilterHouse: ['#d6ccb4', 0.85, 0], CC_WeatherHood: ['#c9cfd4', 0.75, 0.2] };
const BANK = { SH: '#ff6a4a', EV: '#ffa04a', EC: '#ffe07a', LP: '#9dffb0' };   // tint kept when white-hot
const MAJOR_LABELS = new Set(['GT1', 'GT2', 'HRSG1', 'HRSG2', 'ST', 'CND', 'INTAKE', 'OUTFALL', 'MSH', 'LNG_TANK1', 'LNG_TANK2', 'LNG_SHIP']);

function eqOf(o) { while (o) { if (o.userData && o.userData.eq) return o.userData; o = o.parent; } return {}; }

async function load() {
  const [gltf, data] = await Promise.all([
    new GLTFLoader().loadAsync('assets/ccpp.glb'),
    fetch('assets/ccpp_data.json').then((r) => r.json()),
  ]);
  const model = gltf.scene;
  scene.add(model);
  R.model = model;
  // layer filter: top-level nodes by category; FX that belong to equipment / piping ride in their own groups
  R.layerNodes = [];
  for (const n of model.children) {
    const layer = layerOf(n.name, n.userData.role);
    // structures that carry pipes in the same object (pipe rack): split per material so the pipes follow 'Piping'
    const parts = layer === 'struct' && !n.isMesh ? n.children.filter((c) => c.isMesh) : [];
    if (parts.some((c) => PIPE_MAT.test(c.material.name))) {
      for (const c of parts) R.layerNodes.push({ n: c, layer: PIPE_MAT.test(c.material.name) ? 'pipe' : 'struct' });
    } else R.layerNodes.push({ n, layer });
  }
  R.fx = { equip: new THREE.Group(), pipe: new THREE.Group() };
  scene.add(R.fx.equip, R.fx.pipe);

  model.traverse((o) => {
    if (o.userData.role === 'rotor') R.rotors.push({ obj: o, kind: o.name.startsWith('ST') ? 'st' : 'gt', w: 0 });
    if (!o.isMesh) return;
    const ud = eqOf(o);
    o.userData.eq = ud.eq; o.userData.role = ud.role;
    const role = ud.role;
    o.castShadow = !['glass', 'sea', 'land', 'plume', 'warm_water', 'cold_water', 'hotwell'].includes(role);
    o.receiveShadow = true;
    const own = () => { o.material = o.material.clone(); return o.material; };
    if (role === 'glass') { o.material.depthWrite = false; o.material.opacity = 0.06; o.material.roughness = 0.3; o.renderOrder = 2; R.glass.push(o); }
    else if (role === 'shell') { own(); R.shells.push(o); }
    else if (role === 'pipe') { own(); R.pipes.push(o); }
    else if (role === 'land') { own(); R.land.push(o); }
    else if (role === 'sea') {   // glossy sea mirrored the RoomEnvironment light panel as a bright blob: roughen + dim env
      const m = own(); m.transparent = true; m.roughness = 0.5; m.envMapIntensity = 0.12; R.sea.push(o);
      addWaves(m, { flow: [0.35, 0.05], foam: true }); }                      // slow long-shore current
    else if (role === 'plume') { const m = own(); m.transparent = true; m.depthWrite = false; R.plume = o; }
    else if (role === 'warm_water') { addWaves(own(), { flow: [0, 1.2], strength: 0.45 }); R.warm = o; }   // outfall: out to sea (+z)
    else if (role === 'cold_water') addWaves(own(), { flow: [0, -1.0], strength: 0.45 });                // intake: in from the sea (-z)
    else if (role === 'cnd_tubes') R.tubes = o;
    else if (role === 'hotwell') R.hotwell = o;
    // near-white GT enclosures / filter houses: tone down and roughen so they stop glaring
    const tame = TAME_MATS[o.material.name];
    if (tame && !o.material.userData.tamed) { o.material.color.set(tame[0]); o.material.roughness = tame[1]; o.material.metalness = tame[2]; o.material.userData.tamed = true; }
    if (role && role.startsWith('bank_')) {
      const tag = role.slice(5);
      o.material.emissive = new THREE.Color('#ffffff');
      R.banks[tag] = { mat: o.material, tint: new THREE.Color(BANK[tag]) };
    }
    if (!['glass', 'sea', 'plume'].includes(role)) R.pickables.push(o);
  });

  // condenser tubes: vertex colour gradient along the tube (inlet -> outlet)
  if (R.tubes) {
    const g = R.tubes.geometry, pos = g.attributes.position;
    g.computeBoundingBox();
    const { min, max } = g.boundingBox;
    const t = new Float32Array(pos.count);
    for (let i = 0; i < pos.count; i++) t[i] = (pos.getX(i) - min.x) / (max.x - min.x);
    R.tubes.userData.t = t;
    g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(pos.count * 3), 3));
    R.tubes.material = new THREE.MeshStandardMaterial({ vertexColors: true, metalness: 0.5, roughness: 0.35 });
    R.tubes.userData.key = '';
  }

  const flameMeshes = ['GT1_FLAME', 'GT2_FLAME'].map((n) => model.getObjectByName(n)).filter((f) => f && f.isMesh);
  if (flameMeshes.length) { R.fire = new FlameFX(flameMeshes); R.fx.equip.add(R.fire.group); }

  for (const [name, def] of Object.entries(data.flows)) {
    if (!FLOW_STYLES[def.type]) continue;
    const f = new Flow(name, def);
    scene.add(f.mesh); R.flows.push(f);
  }
  R.cond = new Condensation(data.condenser, R.hotwell);
  R.fx.equip.add(R.cond.mesh);
  for (const [name, def] of Object.entries(data.rotorRows || {})) {
    const r = R.rotors.find((q) => q.obj.name === name);
    if (!r) continue;
    r.blur = makeBlur(name, def); R.fx.equip.add(r.blur);
  }
  R.buried = new BuriedXRay(model); R.fx.pipe.add(R.buried.group);
  initOccluders(model);
  // hull foam: the moored carrier's waterline footprint (bridge wings overhang ~1.4 m past the hull)
  const ship = model.getObjectByName('LNG_SHIP');
  if (ship) {
    const b = new THREE.Box3().setFromObject(ship);
    R.sea.forEach((o) => o.material.userData.waves?.uShip.value.set((b.min.x + b.max.x) / 2, (b.min.z + b.max.z) / 2,
      (b.max.x - b.min.x) / 2, (b.max.z - b.min.z) / 2 - 1.4));
  }
  if (data.steam) { R.steam = new SteamFX(data.steam); R.fx.equip.add(R.steam.mesh); updateSteamScale(); }
  const stackTops = ['STACK1', 'STACK2'].map((n) => model.getObjectByName(n)).filter(Boolean).map((o) => {
    const b = new THREE.Box3().setFromObject(o), c = b.getCenter(new THREE.Vector3());
    return new THREE.Vector3(-4, b.max.y, c.z);           // flue axis at x=-4 (the CEMS hut skews the box centre in x)
  });
  if (stackTops.length) { R.smoke = new StackSmoke(stackTops); R.fx.equip.add(R.smoke.mesh); updateSteamScale(); }

  // equipment labels
  for (const l of data.labels) {
    const el = document.createElement('div');
    el.className = 'lbl';
    el.innerHTML = `${l.text}<small>${l.sub}</small>`;
    const obj = new CSS2DObject(el);
    obj.position.fromArray(l.pos);
    obj.userData = { key: l.id, major: MAJOR_LABELS.has(l.id) };
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const eq = l.id === 'FW' ? 'BFP' : l.id;
      const objs = R.pickables.filter((o) => o.userData.eq === l.id && shown(o));
      showInfo(eq, objs.length === 1 ? objs[0] : null);
      if (!state.tour) focusOn(objs, obj.position);        // auto camera on: info + highlight only, tour keeps going
    });
    scene.add(obj); R.labels.push(obj);
  }

  // ③ world-space callouts (anchored on Blender empties CALLOUT_*)
  for (const c of data.callouts || []) {
    const cfg = CALLOUTS[c.id];
    if (!cfg) continue;
    const el = document.createElement('div');
    el.className = `callout ${cfg.tone} off`;
    el.innerHTML = `<div class="tag"><em>${cfg.label}</em><b>-</b></div><div class="leader"></div><div class="dot"></div>`;
    const obj = new CSS2DObject(el);
    obj.center.set(0.5, 1);                 // dot sits on the anchor
    obj.position.fromArray(c.pos);
    obj.userData = { cfg, val: el.querySelector('b') };
    scene.add(obj); R.callouts.push(obj);
  }

  applyCut(); applyGround(); applyLayers();
  $('loading').classList.add('hidden');
}

// ==================================================== occluder fading ====
// The current step's targets (outlined) and a clicked object must stay visible: whatever stands between the
// camera and them (steel frames, buildings, other equipment) is faded to a ghost while it is in the way.
// Every OCC.every frames, rays go from the camera to sample points of each target's box (centre + corners
// pulled toward the centre); candidates are tested by world box first, then by triangles if light enough.
const OCC = { alpha: 0.14, fade: 4.0, every: 4, corner: 0.55, maxTargets: 6, preciseTris: 30000 };
const occ = { cands: [], want: new Set(), fading: new Map(), tick: 0 };
const _ocRay = new THREE.Raycaster(), _ocP = new THREE.Vector3(), _ocC = new THREE.Vector3(), _ocB = new THREE.Box3();
const _ocHit = new THREE.Vector3(), _ocHits = [];
function initOccluders(model) {
  for (const top of model.children) {
    if (SITE_ALWAYS.test(top.name)) continue;                      // ground, sea, roads: never fade
    top.traverse((o) => {
      if (!o.isMesh || o.userData.role) return;                     // glass / shells / pipes / banks fade themselves
      const g = o.geometry, tris = (g.index ? g.index.count : g.attributes.position.count) / 3;
      occ.cands.push({ o, box: new THREE.Box3().setFromObject(o), precise: tris <= OCC.preciseTris });
    });
  }
}
function occTargets() {
  const t = outline.selectedObjects.filter(shown).slice(0, OCC.maxTargets);
  if (selBox && selBox.object && shown(selBox.object)) t.push(selBox.object);
  return t;
}
function findOccluders(targets) {
  occ.want.clear();
  if (!targets.length) return;
  const own = new Set();
  targets.forEach((t) => t.traverse((o) => own.add(o)));
  const cam = camera.position;
  for (const t of targets) {
    _ocB.setFromObject(t); if (_ocB.isEmpty()) continue;
    _ocB.getCenter(_ocC);
    const pts = [_ocC.clone()];
    for (let i = 0; i < 8; i++) {
      _ocP.set(i & 1 ? _ocB.max.x : _ocB.min.x, i & 2 ? _ocB.max.y : _ocB.min.y, i & 4 ? _ocB.max.z : _ocB.min.z);
      pts.push(_ocC.clone().lerp(_ocP, OCC.corner));
    }
    for (const p of pts) {
      const dist = cam.distanceTo(p);
      _ocRay.set(cam, _ocP.copy(p).sub(cam).normalize()); _ocRay.far = dist;
      for (const c of occ.cands) {
        if (occ.want.has(c.o) || own.has(c.o) || !shown(c.o)) continue;
        if (!_ocRay.ray.intersectBox(c.box, _ocHit) || cam.distanceTo(_ocHit) > dist - 0.5) continue;
        if (c.precise) {
          _ocHits.length = 0; c.o.raycast(_ocRay, _ocHits);
          if (!_ocHits.some((h) => h.distance < dist - 0.5)) continue;
        }
        occ.want.add(c.o);
      }
    }
  }
}
function setOccAlpha(o, a) {
  const ud = o.userData;
  if (a >= 0.999) {                                                 // fully back: original shared material
    if (ud.occOrig) { o.material = ud.occOrig; o.castShadow = ud.occShadow; }
    return;
  }
  if (!ud.occMat) {
    ud.occOrig = o.material; ud.occShadow = o.castShadow;
    ud.occMat = o.material.clone(); ud.occMat.transparent = true; ud.occMat.depthWrite = false; ud.occMat.needsUpdate = true;
  }
  o.material = ud.occMat; o.castShadow = false;
  ud.occMat.opacity = ud.occOrig.opacity * a;
}
function updateOccluders(dt) {
  if (++occ.tick % OCC.every === 0) findOccluders(occTargets());
  for (const o of occ.want) if (!occ.fading.has(o)) occ.fading.set(o, 1);
  for (const [o, a] of occ.fading) {
    const na = occ.want.has(o) ? Math.max(OCC.alpha, a - OCC.fade * dt) : Math.min(1, a + OCC.fade * dt);
    setOccAlpha(o, na);
    if (na >= 1) occ.fading.delete(o); else occ.fading.set(o, na);
  }
}

// ============================================================ toggles =====
function setSeeThrough(o, on, opacity) {
  const m = o.material;
  m.transparent = on; m.opacity = on ? opacity : 1; m.depthWrite = !on;
  o.renderOrder = on ? 3 : 0; o.castShadow = !on;
  m.needsUpdate = true;
}
function applyCut() {
  R.shells.forEach((o) => setSeeThrough(o, state.cut, 0.12));
  R.pipes.forEach((o) => setSeeThrough(o, state.cut, 0.32));
  if (R.tubes) setSeeThrough(R.tubes, state.cut, 0.55);
}
function applyLayers() {
  const L = state.layers;
  R.eqShown = {};
  for (const { n, layer } of R.layerNodes || []) {
    n.visible = layer ? L[layer] : true;
    const eq = n.userData.eq;
    if (eq && layer) R.eqShown[eq] = R.eqShown[eq] || n.visible;
  }
  if (R.fx) { R.fx.equip.visible = L.equip; R.fx.pipe.visible = L.pipe; }
  if (selBox && !shown(selBox.object)) hideInfo();
  const btn = $('btnLayers');
  if (btn) btn.classList.toggle('on', LAYERS.some(([k]) => !L[k]));
}
function buildLayerPanel() {
  const p = $('layerPanel');
  const row = (id, ko, en, on) => `<label class="lyr"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}><b>${ko}</b><i>${en}</i></label>`;
  p.innerHTML = '<h5>보이는 것</h5>' + LAYERS.map(([k, ko, en]) => row('ly_' + k, ko, en, state.layers[k])).join('')
    + '<hr><h5>보기 방식</h5>' + row('ly_xray', '투시', '(설비 외관 반투명)', state.cut);
  p.querySelector('#ly_xray').closest('.lyr').querySelector('i').style.fontFamily = 'inherit';
  for (const [k] of LAYERS) $('ly_' + k).onchange = (e) => { state.layers[k] = e.target.checked; applyLayers(); };
  $('ly_xray').onchange = (e) => { state.cut = e.target.checked; $('tCut').checked = state.cut; applyCut(); };
  $('btnLayers').onclick = (e) => { e.stopPropagation(); p.classList.toggle('hidden'); };
  p.addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', () => p.classList.add('hidden'));
  addEventListener('keydown', (e) => { if (e.key === 'Escape') p.classList.add('hidden'); });
}
function syncLayerPanel() { const x = $('ly_xray'); if (x) x.checked = state.cut; }
function applyGround() {
  R.land.forEach((o) => setSeeThrough(o, state.ground, 0.28));
  R.sea.forEach((o) => { o.material.opacity = state.ground ? 0.45 : 0.9; });
}

// ============================================================== camera ====
let fly = null;
function flyTo(target, dist, from) {
  setTour(false);
  const tgt = new THREE.Vector3().copy(target);
  let pos;
  if (from) pos = new THREE.Vector3().fromArray(from);
  else {
    const dir = camera.position.clone().sub(controls.target).normalize();
    if (dir.y < 0.3) { dir.y = 0.3; dir.normalize(); }     // keep a look-down angle: never skim along the ground
    pos = tgt.clone().addScaledVector(dir, dist);
  }
  fly = { t: 0, p0: camera.position.clone(), t0: controls.target.clone(), p1: pos, t1: tgt };
}

// click focus (labels and objects): frame the equipment from a distance that fits its size, never too close
const FOCUS_MIN = 45, FOCUS_MAX = 220, FOCUS_LONG = 90;    // m; LONG = bounding radius treated as "long run" (pipes)
const _fb = new THREE.Box3(), _fs = new THREE.Sphere();
function focusDist(r) { return THREE.MathUtils.clamp(r * 2.4, FOCUS_MIN, FOCUS_MAX); }
function focusOn(objs, fallback) {
  _fb.makeEmpty();
  objs.forEach((o) => _fb.expandByObject(o));
  if (_fb.isEmpty()) { flyTo(fallback, focusDist(20)); return; }
  _fb.getBoundingSphere(_fs);
  // long pipe runs / spread-out groups: centre on the clicked point (or label) instead of the whole run
  if (_fs.radius > FOCUS_LONG && fallback) flyTo(fallback, focusDist(25));
  else flyTo(_fs.center, focusDist(_fs.radius));
}

const _tp = new THREE.Vector3(), _tt = new THREE.Vector3(), _a = new THREE.Vector3(), _b = new THREE.Vector3();
function tourCam(p) {
  let i = 0;
  while (i < STEPS.length - 1 && STEPS[i + 1].at <= p) i++;
  const A = STEPS[i], Bs = STEPS[i + 1];
  if (!Bs) { _tp.fromArray(A.cam[0]); _tt.fromArray(A.cam[1]); return; }
  const local = (p - A.at) / (Bs.at - A.at);
  const k = smooth((local - 0.6) / 0.4);
  _tp.lerpVectors(_a.fromArray(A.cam[0]), _b.fromArray(Bs.cam[0]), k);
  _tp.y += Math.sin(k * Math.PI) * _a.distanceTo(_b) * 0.18;
  _tt.lerpVectors(_a.fromArray(A.cam[1]), _b.fromArray(Bs.cam[1]), k);
  const drift = Math.sin(local * Math.PI) * 0.05;         // slow orbit while holding a shot
  _tp.sub(_tt).applyAxisAngle(THREE.Object3D.DEFAULT_UP, drift).add(_tt);
}

// ===================================================================== UI ==
const CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳';
const mmss = (sec) => `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(Math.floor(sec % 60)).padStart(2, '0')}`;
let currentStep = -1;

function buildUI() {
  for (const pr of PRESETS) {
    const b = document.createElement('button');
    b.textContent = pr.name;
    b.onclick = () => flyTo(new THREE.Vector3().fromArray(pr.cam[1]), 0, pr.cam[0]);
    $('presets').appendChild(b);
  }
  const list = $('phaseList');
  for (const ph of PHASES) {
    const d = document.createElement('div');
    d.className = 'phase'; d.style.setProperty('--pc', ph.color);
    d.innerHTML = `<div class="phase-head">${ph.name}<span>${ph.title}</span></div>`;
    STEPS.forEach((s, i) => {
      if (s.phase !== ph.id) return;
      const b = document.createElement('button');
      b.className = 'step'; b.dataset.i = i;
      b.innerHTML = `<span>${CIRCLED[i] || ''} ${s.title}</span><span class="pc">${mmss(s.at * TOTAL_SEC)}</span>`;
      b.onclick = () => jumpTo(i);
      d.appendChild(b);
    });
    list.appendChild(d);
  }
  for (const ph of PHASES) {
    const d = document.createElement('div');
    d.style.width = `${(ph.range[1] - ph.range[0]) * 100}%`;
    d.style.background = ph.color;
    d.textContent = `${ph.name} · ${ph.title}`;
    d.title = `${ph.title} (${mmss(ph.range[0] * TOTAL_SEC)}~${mmss(ph.range[1] * TOTAL_SEC)})`;
    $('bands').appendChild(d);
  }
  STEPS.forEach((s, i) => {
    const t = document.createElement('span');
    t.style.left = `${s.at * 100}%`; t.textContent = CIRCLED[i] || '•';
    t.title = s.title; t.onclick = () => jumpTo(i);
    $('ticks').appendChild(t);
  });
  for (const [type, name] of LEGEND) {
    const st = FLOW_STYLES[type];
    const d = document.createElement('div');
    d.innerHTML = `<i style="background:linear-gradient(90deg,${st.colors.map((c) => c[1]).join(',')})"></i>${name}`;
    $('legend').appendChild(d);
  }
  $('btnPlay').onclick = togglePlay;
  $('btnRestart').onclick = () => { state.p = 0; state.playing = true; syncPlay(); setTour(true); };
  $('slider').oninput = (e) => { state.p = e.target.value / TOTAL_FRAMES; };
  $('speed').onchange = (e) => { state.speed = Number(e.target.value); };
  $('tTour').onchange = (e) => setTour(e.target.checked);
  $('tCut').onchange = (e) => { state.cut = e.target.checked; applyCut(); syncLayerPanel(); };
  buildLayerPanel();
  $('tGround').onchange = (e) => { state.ground = e.target.checked; applyGround(); };
  $('tFlow').onchange = (e) => { state.flows = e.target.checked; };
  $('tLabel').onchange = (e) => { state.labels = e.target.checked; };
  $('tLoop').onchange = (e) => { state.loop = e.target.checked; };
  $('infoClose').onclick = hideInfo;
  // mouse on the canvas: right button (pan) hands the camera to the user = auto camera off. Left drag (orbit)
  // and wheel keep the auto camera: the user looks around freely and it eases back TOUR_RESUME s after release.
  // A plain left click (pick an object) must not touch the camera: the hold starts only once the pointer
  // actually drags, otherwise a click would cut a running fly / freeze the auto camera for TOUR_RESUME s.
  const el = renderer.domElement;
  el.addEventListener('pointerdown', (e) => { tourHold.btn = e.button; tourHold.x = e.clientX; tourHold.y = e.clientY; }, true);   // before OrbitControls
  el.addEventListener('pointermove', (e) => {
    if (tourHold.btn !== 0 || tourHold.on) return;
    if (Math.hypot(e.clientX - tourHold.x, e.clientY - tourHold.y) > 5) { fly = null; tourHold.on = true; }
  });
  controls.addEventListener('start', () => {
    if (tourHold.btn === 0) return;                            // left button: wait for a real drag (pointermove)
    fly = null;
    if (tourHold.btn === 2) { if (state.tour) setTour(false); return; }
    tourHold.on = true;                                        // wheel / touch zoom
  });
  controls.addEventListener('end', () => {
    if (tourHold.on) tourHold.until = clock.elapsedTime + TOUR_RESUME;
    tourHold.on = false; tourHold.btn = -1;
  });
  addEventListener('keydown', (e) => {
    if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
    if (e.code === 'ArrowRight') jumpTo(Math.min(STEPS.length - 1, Math.max(0, currentStep) + 1));
    if (e.code === 'ArrowLeft') jumpTo(Math.max(0, currentStep - 1));
    if (e.code === 'Escape') hideInfo();
  });
}
const TOUR_RESUME = 2.0;                                   // s after a left-drag / wheel before the auto camera takes over again
const tourHold = { on: false, until: 0, btn: -1, x: 0, y: 0 };
function setTour(on) { state.tour = on; $('tTour').checked = on; if (on) fly = null; }
function togglePlay() { if (state.p >= 1) state.p = 0; state.playing = !state.playing; syncPlay(); }
function syncPlay() { $('btnPlay').textContent = state.playing ? '❚❚' : '▶'; }
function jumpTo(i) { state.p = STEPS[i].at + 0.0001; setTour(true); }

// outline the current step's target nodes (see STEP_FOCUS)
function setFocus(i) {
  const pats = (STEP_FOCUS[i] || []).map((p) => new RegExp('^' + p.replace(/#/g, '\\d').replace(/\*/g, '.*') + '$'));
  outline.selectedObjects = R.model ? R.model.children.filter((n) => pats.some((re) => re.test(n.name))) : [];
}
function updateStepUI() {
  let i = 0;
  while (i < STEPS.length - 1 && STEPS[i + 1].at <= state.p) i++;
  if (i !== currentStep) {
    currentStep = i;
    const s = STEPS[i], ph = PHASES[s.phase - 1];
    $('nowPhase').textContent = `${ph.name} · ${ph.title}`;
    $('side').style.setProperty('--pc', ph.color);
    $('nowTitle').textContent = `${CIRCLED[i]} ${s.title}`;
    $('nowShot').textContent = s.shot; $('nowDesc').textContent = s.desc;
    document.querySelectorAll('.step').forEach((b) => {
      const k = Number(b.dataset.i);
      b.classList.toggle('active', k === i); b.classList.toggle('done', k < i);
    });
    document.querySelector('.step.active')?.scrollIntoView({ block: 'nearest' });
    setFocus(i);
  }
  const sec = state.p * TOTAL_SEC, f = Math.round(state.p * TOTAL_FRAMES);
  $('tTime').textContent = mmss(sec);
  $('tFrame').textContent = `F ${String(f).padStart(4, '0')} / ${TOTAL_FRAMES}`;
  if (document.activeElement !== $('slider')) $('slider').value = f;
}

// ① + ② HUD numbers
const W = (id, pct) => { $(id).style.width = `${clamp01(pct) * 100}%`; };
function updateHUD(v) {
  // status badge
  let st = STATUS[0];
  for (const s of STATUS) if (state.p >= s.from) st = s;
  const badge = $('status');
  if (badge.textContent !== st.text) badge.textContent = st.text;
  badge.style.color = st.color; badge.style.boxShadow = `0 0 14px ${st.color}55`;
  // KPIs
  $('kOut').textContent = fmt(v.total, 1); W('gOut', v.total / MAX_OUTPUT);
  $('kEff').textContent = fmt(v.eff, 1); W('gEff', v.eff / 70);
  $('kpi').classList.toggle('lit', ev('eff_lit') > 0.5);
  // card 1 GT
  $('vGtRpm').textContent = fmt(v.gtRpm, 0); W('bGtRpm', v.gtRpm / 3600);
  $('vTit').textContent = fmt(v.tit, 0);
  $('vEgt').textContent = fmt(v.egt, 0); W('bEgt', v.egt / 610);
  $('vGtMW').textContent = fmt(v.gtMW, 1); W('bGtMW', v.gtMW / 500);
  // card 2 HRSG (drum: -150 mm -> 15 %, 0 mm -> 60 % of the gauge)
  $('vDrum').textContent = fmt(v.drum, 0);
  $('drumWater').style.height = `${15 + (v.drum + 150) / 150 * 45}%`;
  $('vMsT').textContent = fmt(v.msT, 0); $('vMsP').textContent = fmt(v.msP, 0); W('bMs', v.msT / 580);
  // card 3 ST & condenser
  $('vStRpm').textContent = fmt(v.stRpm, 0);
  $('vStMW').textContent = fmt(v.stMW, 1); W('bStMW', v.stMW / 250);
  $('vVac').textContent = v.vac.toFixed(3);
  $('vSw').textContent = `${fmt(v.swIn, 1)} / ${fmt(v.swOut, 1)}`;
  $('bSw').style.opacity = ev('cw_heat');
  $('vDt').textContent = `+${fmt(v.dT, 1)}`;
}

function updateCallouts(v) {
  for (const c of R.callouts) {
    const { cfg, val } = c.userData;
    const dist = camera.position.distanceTo(c.position);
    const on = state.labels && state.layers.inst && ev(cfg.ev) > 0.02 && dist < cfg.near;
    c.element.classList.toggle('off', !on);
    if (on) val.textContent = cfg.value(v);
  }
}

// ================================================================ info ====
let selBox = null;
function infoFor(eq) {
  if (!eq) return null;
  if (INFO[eq]) return INFO[eq];
  const m = eq.match(/^([A-Z_]+?)(\d+)$/);
  if (m && INFO[m[1]]) return { title: INFO[m[1]].title.replace('#N', `#${m[2]}`), body: INFO[m[1]].body };
  return null;
}
function showInfo(eq, obj) {
  const inf = infoFor(eq);
  if (!inf) return;
  $('infoTitle').textContent = inf.title.replace(' #N', ''); $('infoBody').textContent = inf.body;
  $('info').classList.remove('hidden');
  if (selBox) { scene.remove(selBox); selBox = null; }
  if (obj) { selBox = new THREE.BoxHelper(obj, '#ff9a3d'); scene.add(selBox); }
  R.labels.forEach((l) => l.element.classList.toggle('hot', l.userData.key === eq));
}
function hideInfo() {
  $('info').classList.add('hidden');
  if (selBox) { scene.remove(selBox); selBox = null; }
  R.labels.forEach((l) => l.element.classList.remove('hot'));
}

const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
let downAt = null;
renderer.domElement.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (e.button !== 0) return;                             // pick with the left button only (right = pan)
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
  ndc.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const list = R.pickables.filter((o) => shown(o) && !(state.cut && o.userData.role === 'shell') &&
    !(state.ground && o.userData.role === 'land'));
  const hit = ray.intersectObjects(list, false).find((h) => infoFor(h.object.userData.eq));
  if (!hit) { hideInfo(); return; }
  let node = hit.object;
  if (node.parent && node.parent.userData.eq === node.userData.eq && !node.parent.isScene) node = node.parent;
  showInfo(hit.object.userData.eq, node);
  if (!state.tour) focusOn([node], hit.point);             // like its label; with the auto camera on, keep the tour
});

// ========================================================== animation =====
const tubeGrey = new THREE.Color('#9aa7b1'), cBlue = new THREE.Color('#1a6bff'), cPurple = new THREE.Color('#8a3fd0');
const cBankCold = new THREE.Color('#3d7bd9'), cWhite = new THREE.Color('#ffffff'), cT = new THREE.Color();
const warmA = new THREE.Color('#2a6fa3'), warmB = new THREE.Color('#8a4fc0');

function animatePlant(dt, time) {
  for (const r of R.rotors) {
    const target = spinTarget(r.kind);
    r.w += (target - r.w) * Math.min(1, dt * 2.5);
    r.obj.rotation.x += r.w * dt;
    if (r.blur) {
      const b = clamp01((r.w - 5) / 30), op = b * 0.82;
      r.blur.visible = op > 0.005;
      r.blur.children.forEach((d, i) => { d.material.opacity = op * (0.85 + 0.15 * Math.sin(time * 40 + i)); d.rotation.z += r.w * dt * 0.37; });
    }
  }
  if (R.fire) R.fire.update(dt, time, ev('flame'));
  // HRSG tube banks: blue (cold water) -> white hot
  const heat = ev('hrsg_heat');
  for (const { mat, tint } of Object.values(R.banks)) {
    cT.lerpColors(cWhite, tint, 0.35);
    mat.color.lerpColors(cBankCold, cT, heat);
    mat.emissive.copy(cT);
    mat.emissiveIntensity = heat * 0.55 * (0.9 + 0.1 * Math.sin(time * 2));
  }
  // condenser tubes: grey -> blue (sea water fills) -> blue..purple gradient (heat pick-up)
  if (R.tubes) {
    const fill = ev('cw_tube'), hot = ev('cw_heat'), key = `${fill.toFixed(3)}|${hot.toFixed(3)}`;
    if (key !== R.tubes.userData.key) {
      R.tubes.userData.key = key;
      const col = R.tubes.geometry.attributes.color, t = R.tubes.userData.t;
      for (let i = 0; i < t.length; i++) {
        cT.lerpColors(cBlue, cPurple, t[i] * hot);
        cT.lerpColors(tubeGrey, cT, fill);
        col.setXYZ(i, cT.r, cT.g, cT.b);
      }
      col.needsUpdate = true;
    }
  }
  if (R.hotwell) R.hotwell.scale.y = 0.12 + 0.88 * ev('hotwell');
  if (R.warm) R.warm.material.color.lerpColors(warmA, warmB, ev('cw_heat'));
  if (R.plume) R.plume.material.opacity = 0.42 * ev('plume') * (0.85 + 0.15 * Math.sin(time * 0.8));
}

function updateLabels() {
  for (const l of R.labels) {
    const d = camera.position.distanceTo(l.position);
    l.visible = state.labels && (l.userData.major ? d < 600 : d < 150) && (R.eqShown?.[l.userData.key] ?? true);
  }
}

// ================================================================ loop =====
const clock = new THREE.Clock();
let hudTick = 0;
function frame() {
  const dt = Math.min(clock.getDelta(), 0.05), time = clock.elapsedTime;
  state.time = time;
  if (state.playing) {
    state.p += (dt * state.speed) / TOTAL_SEC;
    if (state.p >= 1) {
      if (state.loop) state.p = 0; else { state.p = 1; state.playing = false; syncPlay(); }
    }
  }
  if (fly) {
    fly.t = Math.min(1, fly.t + dt / 1.6);
    const k = smooth(fly.t);
    camera.position.lerpVectors(fly.p0, fly.p1, k);
    controls.target.lerpVectors(fly.t0, fly.t1, k);
    if (fly.t >= 1) fly = null;
  } else if (state.tour && !tourHold.on && time > tourHold.until) {
    tourCam(state.p);
    const f = 1 - Math.exp(-dt * 2.4);
    camera.position.lerp(_tp, f);
    controls.target.lerp(_tt, f);
  }
  controls.update();

  animatePlant(dt, time);
  R.flows.forEach((f) => f.update(dt));
  if (R.cond) R.cond.update(dt);
  if (R.steam) { const st = R.rotors.find((r) => r.kind === 'st'); R.steam.update(dt, st ? st.w : 0); }
  if (R.smoke) R.smoke.update(dt, ev('exhaust'));
  if (R.buried) R.buried.update(time);
  waterTime.value = time;
  // pulse the target outline; skip parts hidden by the layer filter
  outline.edgeStrength = 7 + 3 * Math.sin(time * 4);
  outline.enabled = outline.selectedObjects.some(shown);
  if (selBox) selBox.update();
  updateOccluders(dt);
  updateLabels();
  updateStepUI();
  if (++hudTick % 3 === 0) { const v = values(); updateHUD(v); updateCallouts(v); }

  composer.render();
  labelRenderer.render(scene, camera);
  requestAnimationFrame(frame);
}

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight); composer.setSize(innerWidth, innerHeight);
  gtao.setSize(innerWidth, innerHeight);
  updateSteamScale();
  labelRenderer.setSize(innerWidth, innerHeight);
});

// deep link: ?t=15 (seconds) or ?p=0.25   &pause  &cut=0  &ground=1
const qs = new URLSearchParams(location.search);
if (qs.has('t')) state.p = clamp01(Number(qs.get('t')) / TOTAL_SEC);
if (qs.has('p')) state.p = clamp01(Number(qs.get('p')));
if (state.p > 0) { tourCam(state.p); camera.position.copy(_tp); controls.target.copy(_tt); }
if (qs.has('pause')) state.playing = false;
if (qs.has('capture')) document.body.classList.add('capture');
if (qs.get('cut') === '0') { state.cut = false; $('tCut').checked = false; }
if (qs.get('ground') === '1') { state.ground = true; $('tGround').checked = true; }

buildUI();
syncPlay();
load().then(() => { updateHUD(values()); requestAnimationFrame(frame); }).catch((e) => {
  console.error(e);
  $('loading').innerHTML = `<span>모델을 불러오지 못했습니다: ${e.message}<br>npm start 로 실행했는지 확인하세요.</span>`;
});
