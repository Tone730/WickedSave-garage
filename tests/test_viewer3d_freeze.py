# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Freeze view (GitHub #299, ultrasliver259-ux): a Freeze view / Resume view button on the car showroom's 3D views
(Mod shop, Police & emergency, the View in 3D dialog for a vehicle; not the plain Viewer the Wardrobe and a garment's
View in 3D use, which already draw on demand). While frozen: no animation loop (the turntable and the light bars'
flashing stop), dragging and wheel zoom are off (controls.enabled), and the last frame stays on screen; a change
still draws once through render(), which does not go through the loop. Resuming puts the loop back as setSpin and
setSirens left it. ui/viewer3d.js runs here in Node with three.js stubbed and a frame queue for
requestAnimationFrame, reusing the harness tests/test_viewer3d_frames_157.py built for the same loop."""
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

UI = pathlib.Path(__file__).resolve().parents[1] / 'ui'
NODE = shutil.which('node')


THREE_STUB = r"""
export const any = () => { const f = function () {}; return new Proxy(f, {
  get(t, k) { if (k === Symbol.toPrimitive) return () => 1; if (k === 'then') return undefined; if (k === Symbol.iterator) return function* () {};
    if (!(k in t)) t[k] = any(); return t[k]; },
  apply() { return any(); }, construct() { return any(); }, set(t, k, v) { t[k] = v; return true; } }); };
export const renderers = [];
export class WebGLRenderer {
  constructor(o) { this.opts = o; this.renders = 0; this.capabilities = {getMaxAnisotropy: () => 16}; this.shadowMap = {};
    this.domElement = new EventTarget(); this.domElement.setAttribute = () => {}; this.domElement.remove = () => {}; renderers.push(this); }
  getContext() { return {RENDERER: 7937, getExtension: () => null, getParameter: () => 'ANGLE (Test GPU)'}; }
  setPixelRatio(r) { this.pr = r; } setSize() {} render() { this.renders++; } dispose() { this.disposed = true; }
  forceContextLoss() {}
}
"""
# OrbitControls as three.js's: update() moves the camera when it turns on its own and says so with a 'change' event;
# enabled gates whether a pointer-driven 'start' would fire (none is simulated here, so Freeze is checked on the flag
# itself, the same thing app.js's drag handling and three.js's own OrbitControls both gate on).
CONTROLS = r"""
export class OrbitControls extends EventTarget {
  constructor() { super(); this.autoRotate = false; this.enabled = true; this.target = any(); }
  update() { if (!this.autoRotate) return false; this.dispatchEvent(new Event('change')); return true; }
  dispose() {}
}
"""
NAMES = ('ACESFilmicToneMapping Bone Box3 BufferAttribute CanvasTexture CircleGeometry Color DirectionalLight DoubleSide FrontSide '
         'Group LinearSRGBColorSpace LoadingManager MathUtils Mesh MeshBasicMaterial MeshPhysicalMaterial MeshStandardMaterial '
         'PCFSoftShadowMap PerspectiveCamera PlaneGeometry PMREMGenerator PointLight PropertyBinding Quaternion Scene '
         'ShadowMaterial Skeleton Spherical SRGBColorSpace TextureLoader Vector3').split()
ADDONS = 'GLTFLoader RoomEnvironment LineSegments2 LineSegmentsGeometry LineMaterial MeshoptDecoder'.split()

FREEZE_TEST = r"""
globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
globalThis.window = globalThis; globalThis.devicePixelRatio = 1;
globalThis.matchMedia = () => ({matches: false});
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
let queue = new Map(), nextId = 1;
globalThis.requestAnimationFrame = f => { const id = nextId++; queue.set(id, f); return id; };
globalThis.cancelAnimationFrame = id => { queue.delete(id); };
const el = () => ({style: {}, classList: {toggle() {}, add() {}}, setAttribute() {}, append() {}, addEventListener() {}, remove() {},
  getContext: () => ({drawImage() {}, createRadialGradient: () => ({addColorStop() {}}), createLinearGradient: () => ({addColorStop() {}}), fillRect() {}})});
globalThis.document = {createElement: el, createElementNS: el, addEventListener() {}, removeEventListener() {}, visibilityState: 'visible'};
globalThis.location = {href: 'http://127.0.0.1/', origin: 'http://127.0.0.1'};
globalThis.fetch = () => Promise.reject(new TypeError('offline'));
const T = await import('./three.mjs');
const V = await import('./viewer3d.mjs');
V.setBackdrops?.(() => ({}));
const host = () => { const h = new EventTarget(); h.clientWidth = 800; h.clientHeight = 600; h.append = () => {}; return h; };
const r = () => T.renderers[T.renderers.length - 1];
let t = 0;
const frames = (rd, n) => {
  const draws = [];
  for (let i = 0; i < n; i++) {
    const now = queue; queue = new Map(); t += 16.7;
    const before = rd.renders;
    for (const f of now.values()) f(t);
    draws.push(rd.renders - before);
  }
  return draws;
};
const settle = () => { for (let i = 0; i < 4 && queue.size; i++) { const now = queue; queue = new Map(); t += 16.7; for (const f of now.values()) f(t); } };
const out = {};
const s = new V.Showroom(host(), {quality: 'web'}); const rs = r();
settle();
out.notFrozenByDefault = s.frozen;
// spinning: the loop draws every frame
s.tick();
out.beforeFreeze = frames(rs, 3);
// freeze: the loop stops (no more frames asked for), dragging/zoom are off, the frame already on screen stays
out.frozenNow = s.freeze(true);
out.controlsEnabled = s.controls.enabled;
out.noMoreFrames = queue.size;
out.whileFrozen = frames(rs, 3);                 // nothing left in the queue to run: no draws
// a change while frozen (a paint colour, say) still draws once, straight through render(), no loop
const before = rs.renders;
s.render();
out.drawnWhileFrozen = rs.renders - before;
// resume: the loop picks back up where setSpin/setSirens left it
out.resumed = s.freeze(false);
out.controlsEnabledAgain = s.controls.enabled;
out.afterResume = frames(rs, 3);
// freezing with the turntable off and the light bars off: nothing was looping, so nothing changes about that
s.setSpin(false); settle();
s.freeze(true);
out.idleControlsDisabled = s.controls.enabled;
out.idleStillNothing = frames(rs, 2);
s.freeze(false); s.setSpin(true); settle();
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class FreezeView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = (UI / 'viewer3d.js').read_text('utf-8')
        src = src.replace("from 'three';", "from './three.mjs';")
        src = re.sub(r"from 'three/addons/[^']+'", "from './addons.mjs'", src)
        src = src.replace("from './vendor/meshoptimizer/meshopt_decoder_reference.js'", "from './addons.mjs'")
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / 'viewer3d.mjs').write_text(src, 'utf-8')
            (p / 'three.mjs').write_text(THREE_STUB + ''.join(f'export const {n} = any();\n' for n in NAMES), 'utf-8')
            (p / 'addons.mjs').write_text(THREE_STUB.split('export const renderers')[0] + CONTROLS
                                          + ''.join(f'export const {n} = any();\n' for n in ADDONS), 'utf-8')
            (p / 'test.mjs').write_text(FREEZE_TEST, 'utf-8')
            r = subprocess.run([NODE, str(p / 'test.mjs')], capture_output=True, text=True, timeout=60, cwd=d)
            if r.returncode:
                raise AssertionError(r.stderr or r.stdout)
            cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_not_frozen_by_default(self):
        self.assertFalse(self.out['notFrozenByDefault'])

    def test_freezing_stops_the_loop_and_disables_controls(self):
        self.assertEqual(self.out['beforeFreeze'], [1, 1, 1])
        self.assertTrue(self.out['frozenNow'])
        self.assertFalse(self.out['controlsEnabled'])
        self.assertEqual(self.out['noMoreFrames'], 0)
        self.assertEqual(self.out['whileFrozen'], [0, 0, 0])

    def test_a_change_still_draws_once_while_frozen(self):
        self.assertEqual(self.out['drawnWhileFrozen'], 1)

    def test_resuming_restores_the_loop_and_controls(self):
        self.assertFalse(self.out['resumed'])
        self.assertTrue(self.out['controlsEnabledAgain'])
        self.assertEqual(self.out['afterResume'], [1, 1, 1])

    def test_freezing_an_already_idle_view_changes_nothing_about_the_loop(self):
        self.assertFalse(self.out['idleControlsDisabled'])
        self.assertEqual(self.out['idleStillNothing'], [0, 0])


if __name__ == '__main__':
    unittest.main()
