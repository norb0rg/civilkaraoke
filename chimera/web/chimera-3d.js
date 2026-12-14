// Chimera in 3D, with its own code: "head" is its see-through head with the throat, jaw and tongue inside (after AnatomyView3D.tsx),
// "body" that head on its whole body (web/chimera/rig, docs/rig.md in vendor/chimera-vocal-synth). The face, the mouth and the throat
// move as the voice did; how the body moves to the song is made here (dance).
import * as THREE from "three";
import { model, NEUTRAL, RING, VoiceModel } from "./chimera-view.js";          // starts the engine, which the rest needs
import { V } from "./chimera/ui/colors.js";
import { mouthWords } from "./chimera/ui/mouthWords.js";
const { Rig } = await import("./chimera/rig/rig.js"), { pose } = await import("./chimera/rig/pose.js"), { wearHead, HEAD_LOOKS } = await import("./chimera/rig/head.js"), { RigView } = await import("./chimera/rig/view.js");
const { Anatomy3D, REST_ARTIC } = await import("./chimera/ui/render/anatomy3d.js");
const bytes = await (await fetch("/karaoke/chimera/rig/body.rig.bin")).arrayBuffer();

const SIZE = {male: 1, female: .94, child: .74}, TURN = 32, SWING = 12;                  // TURN: degrees the camera stands to the side; SWING: how far it drifts
const wave = x => Math.sin(Math.PI * x), mix = (a, b, u) => a + (b - a) * u;

// How the body stands at this beat. open 0..1: singing; high 0..1: how high the note is.
function dance(beat, clock, open, high) {
  const side = beat === null ? 0 : wave(beat), slow = beat === null ? 0 : wave(beat / 4), dip = beat === null ? 0 : (1 - Math.cos(2 * Math.PI * beat)) / 2, breath = wave(clock / 2.2);
  const knee = 5 + 7 * dip, arm = (lead, sway) => ({raise: mix(12, 34 + 46 * high, open * lead) + 3 * sway + breath, plane: mix(25, 62, open * lead), elbow: mix(18, 62 - 25 * high, open * lead), turn: mix(0, 45, open), shrug: 5 * high * open});
  return pose({
    body: {lean: 2 * side, y: -.02 * knee * knee}, spine: {bend: -4 * side, twist: 7 * slow, flex: 2 - 6 * high * open + breath},
    neck: {bend: 4 * side, twist: -5 * slow, flex: 3 * dip - 9 * high * open},
    legs: {R: {flex: knee, knee: 2 * knee, ankle: knee, abduct: 5}, L: {flex: knee, knee: 2 * knee, ankle: knee, abduct: 5}},
    arms: {R: arm(1, side), L: arm(.55 + .45 * Math.max(0, slow), -side)},
  });
}

// now(): as in chimera-view.js, and look ("head" or "body"; anything else: not drawn) and beat
export function figure(canvas, over, now) {
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true}), scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(20, 1, 5, 5000);
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace; scene.background = new THREE.Color(0);
  const alone = new Anatomy3D(), VIEW = {pressure: true, particles: true, grid: false, calipers: false};
  const ctx = over.getContext("2d"), words = mouthWords(() => now().syllable, V.green);
  let one = null, w = 0, h = 0, dpr = 1, last = performance.now(), clock = 0, open = 0, high = .4;

  function wear(voice) {                              // another voice is another body
    if (one) { scene.remove(one.group); one.view.dispose(); one.head.dispose(); }
    const rig = new Rig(bytes), m = model(voice), head = wearHead(rig, m, {look: HEAD_LOOKS.outside}), view = new RigView(rig), group = new THREE.Group();
    const floor = Math.min(...rig.rest.filter((_, i) => i % 3 === 1));
    group.scale.setScalar(SIZE[voice]); group.position.y = floor * (1 - SIZE[voice]); group.add(view.group, head.mount); scene.add(group);
    head.head.gazeAtCamera = true; one = {voice, rig, m, head, view, group, floor, skinned: new Float32Array(3 * rig.n)}; w = 0;
  }
  function fit() {
    const b = canvas.getBoundingClientRect(), d = Math.min(1.5, devicePixelRatio || 1); if (b.width === w && b.height === h && d === dpr) return;
    w = b.width; h = b.height; dpr = d; if (!w || !h) return;
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false); one?.head.resize(w, h); alone.resize(w, h);
    over.width = Math.round(w * dpr); over.height = Math.round(h * dpr);
  }
  // The figure is in the left part of the canvas, left pixels from the edge; the rest is for the words
  const place = (camera, left) => { camera.aspect = 2 * left / h; camera.setViewOffset(2 * left, h, 0, 0, w, h); camera.updateMatrixWorld(true); };
  function face(s, m, tele, a, dt) {                  // the head alone, from where Chimera's own page looks at it, drifting a little round it
    place(alone.camera, Math.min(w * .42, h * .4));
    const {target, home} = alone.poses(m); alone.camera.position.copy(home.sub(target).applyAxisAngle(THREE.Object3D.DEFAULT_UP, SWING * wave(clock / 14) * Math.PI / 180).add(target)); alone.camera.lookAt(target); alone.camera.updateMatrixWorld(true);
    const f = m.frame(a); alone.face.update(tele, dt); alone.update(m, f, a, tele, VIEW, dt); renderer.render(alone.scene, alone.camera);
    return alone.faceView(m, f, a);
  }
  function aim() {
    const size = one.group.scale.y; one.group.updateMatrixWorld(true);
    const high = 205 * size, middle = one.floor + 96 * size, left = Math.min(w * .42, h * .3), angle = (TURN + SWING * wave(clock / 14)) * Math.PI / 180, far = high / 2 / Math.tan(camera.fov * Math.PI / 360);
    camera.position.set(far * Math.cos(angle), middle + far * .05, far * Math.sin(angle)); camera.lookAt(0, middle, 0); place(camera, left);
  }
  requestAnimationFrame(function loop(at) {
    requestAnimationFrame(loop);
    const dt = Math.min(.1, (at - last) / 1000); last = at;
    const s = now(); if (s.look !== "head" && s.look !== "body" || canvas.offsetParent === null) { w = 0; return; }
    const body = s.look === "body", m = model(s.voice); if (body && one?.voice !== s.voice) wear(s.voice); fit(); if (!w || !h) return;
    const tele = s.tele && s.t !== null ? s.tele.message(s.tele.indexAt(s.t)) : null, a = tele ? VoiceModel.articFromArray(tele.t.artic) : {...(REST_ARTIC ?? NEUTRAL), epilarynx: s.ring ? RING : 0};
    const sings = tele?.t.voicing > .3; clock += dt; open += ((sings ? 1 : 0) - open) * (1 - Math.exp(-dt / (sings ? .5 : 1.1)));
    if (sings) { const base = {male: 110, female: 220, child: 260}[s.voice], up = Math.min(1, Math.max(0, Math.log2(tele.t.f0 / base) / 1.4)); high += (up - high) * (1 - Math.exp(-dt / .35)); }
    let seen;
    if (body) {
      const {rig, head, view, skinned} = one; aim(); rig.pose(dance(s.beat, clock, open, high)); rig.skin(skinned);
      head.update(camera, a, tele, dt); head.face(skinned, view.posed); view.update(); renderer.render(scene, camera); seen = head.head.faceView(m, m.frame(a), a, camera);
    } else seen = face(s, m, tele, a, dt);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    words(ctx, seen, m, m.frame(a), a, {w, h, dt});
  });
}
