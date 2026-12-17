// Chimera in 3D, with its own code: "head" is its see-through head with the throat, jaw and tongue inside (after AnatomyView3D.tsx),
// "roam" the same head wandering slowly round the picture, nearer and further, "body" that head on its whole body (web/chimera/rig, docs/rig.md in vendor/chimera-vocal-synth). The face, the mouth and the throat
// move as the voice did; how the body moves to the song is made here (dance).
import * as THREE from "three";
import { model, NEUTRAL, RING, VoiceModel } from "./chimera-view.js";          // starts the engine, which the rest needs
import { V } from "./chimera/ui/colors.js";
import { drawReadouts } from "./chimera/ui/render/readouts.js";
import { mouthWords } from "./chimera/ui/mouthWords.js";
const { Rig } = await import("./chimera/rig/rig.js"), { pose } = await import("./chimera/rig/pose.js"), { wearHead, HEAD_LOOKS } = await import("./chimera/rig/head.js"), { RigView } = await import("./chimera/rig/view.js");
const { Anatomy3D, REST_ARTIC, APP_DRAWING } = await import("./chimera/ui/render/anatomy3d.js");
const bytes = await (await fetch("/karaoke/chimera/rig/body.rig.bin")).arrayBuffer();

const SIZE = {male: 1, female: .94, child: .74}, TURN = 32, SWING = 12;                  // TURN: degrees the camera stands to the side; SWING: how far it drifts
// Roaming head (drawn over the whole picture), at 100 %: where its middle wanders round (part of the picture: middle, and how
// far each way), how big it is (1 = the height of the picture), how much bigger and smaller it drifts, how much nearer it
// comes while singing and on a syllable, the most the view goes above or below it (degrees)
const ROAM = {x: .5, y: .45, wide: .3, tall: .12, near: .8, zoom: .15, sing: .25, kick: .15, beat: .05, nod: 30};
// The settings (now().fx), as stream.py has them: % and degrees, or "on"/"off"
const FX = {size: 100, wander: 100, speed: 100, turn: 30, tilt: 8, nod: 30, pulse: 40, sing_zoom: 40, jumps: 0, shake: 0,
  inner: 100, bone: 100, outline: 100, shell: 100, features: 100, particles: "on", pressure: "on", grid: "off", calipers: "off",
  lip_skin: "on", mouth_words: "on", readouts: "off", big_word: "off"};
const DEG = Math.PI / 180, NAMES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"];
const noteName = hz => { const n = Math.round(69 + 12 * Math.log2(hz / 440)); return NAMES[(n % 12 + 12) % 12] + (Math.floor(n / 12) - 1); };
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

// now(): as in chimera-view.js, and look ("head", "roam" or "body"; anything else: not drawn), beat, and fx (as FX; left out: FX)
export function figure(canvas, over, now) {
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true}), scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(20, 1, 5, 5000);
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace; scene.background = new THREE.Color(0);
  const alone = new Anatomy3D(), VIEW = {pressure: true, particles: true, grid: false, calipers: false}, axis = new THREE.Vector3();
  const ctx = over.getContext("2d"), words = mouthWords(() => now().syllable, V.green);
  let one = null, w = 0, h = 0, dpr = 1, last = performance.now(), clock = 0, open = 0, high = .4;
  // roaming: its own clock (runs at Speed), the jump on a syllable, a quick move's place now and where it goes, the big word
  let roamed = 0, kick = 0, said = null, next = 0, formants = [], counted = 0, of = null;
  const moved = {x: 0, y: 0, k: 0, turn: 0}, goal = {...moved}, big = {text: "", a: 0};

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
  // (roaming: its middle at x, y and k times as big)
  const place = (camera, left, x = left, y = h / 2, k = 1) => { const W = 2 * left * k, H = h * k; camera.aspect = W / H; camera.setViewOffset(W, H, W / 2 - x, H / 2 - y, w, h); camera.updateMatrixWorld(true); };
  // Roaming: slow waves of different lengths, so the path never quite repeats; -1..1 each
  const drift = (t, a, b, c) => .6 * Math.sin(t / a + c) + .4 * Math.sin(t / b + 2 * c);
  function face(s, m, tele, a, dt, fx) {              // the head alone, from where Chimera's own page looks at it, drifting a little round it
    const left = Math.min(w * .42, h * .4), on = v => v / 100; let turn = SWING * wave(clock / 14), x = left, y = h / 2, k = 1, roll = 0, nod = 0;
    if (s.look === "roam") {                          // wandering round the whole picture, at the settings
      roamed += dt * on(fx.speed);
      if (s.syllable?.key !== said) { said = s.syllable?.key; if (said != null) kick = 1; }
      kick *= Math.exp(-dt / .18);
      if (fx.jumps > 0 && clock >= next) {           // a quick move to another place, size and angle
        const r = () => 2 * Math.random() - 1; next = clock + mix(9, 1.2, on(fx.jumps)) * (.6 + .8 * Math.random());
        Object.assign(goal, {x: .25 * r(), y: .12 * r(), k: .35 * r(), turn: 45 * r()});
      } else if (!(fx.jumps > 0)) Object.assign(goal, {x: 0, y: 0, k: 0, turn: 0});
      for (const q in moved) moved[q] += (goal[q] - moved[q]) * (1 - Math.exp(-dt / .22));
      const g = on(fx.wander), shake = on(fx.shake) * open * (.4 + .6 * high), jitter = (a, b, c) => Math.sin(clock * a + c) * Math.sin(clock * b + 2 * c);
      const beat = s.beat === null ? 0 : Math.exp(-6 * (s.beat - Math.floor(s.beat)));
      turn = fx.turn * drift(roamed, 11.3, 6.7, .4) + moved.turn;
      x = w * (ROAM.x + ROAM.wide * g * drift(roamed, 13.1, 7.9, 1.3) + moved.x + .02 * shake * jitter(31, 17, .3));
      y = h * (ROAM.y + ROAM.tall * g * drift(roamed, 9.7, 5.3, 2.1) + moved.y + .02 * shake * jitter(29, 23, 1.1));
      k = Math.max(.1, ROAM.near * on(fx.size) * (1 + ROAM.zoom * drift(roamed, 15.7, 8.3, .7) + ROAM.sing * on(fx.sing_zoom) * open
        + on(fx.pulse) * (ROAM.kick * kick + ROAM.beat * beat) + moved.k));
      roll = fx.tilt * drift(roamed, 10.1, 4.3, 2.7) + 4 * shake * jitter(37, 19, .5);
      nod = ROAM.nod * on(fx.nod) * drift(roamed, 12.7, 6.1, 1.9);
    }
    place(alone.camera, left, x, y, k);
    const {target, home} = alone.poses(m), from = home.sub(target).applyAxisAngle(THREE.Object3D.DEFAULT_UP, turn * DEG);
    if (nod) from.applyAxisAngle(axis.crossVectors(from, THREE.Object3D.DEFAULT_UP).normalize(), nod * DEG);
    alone.camera.position.copy(from.add(target)); alone.camera.lookAt(target); if (roll) alone.camera.rotateZ(roll * DEG); alone.camera.updateMatrixWorld(true);
    Object.assign(alone.drawing, {...APP_DRAWING, inner: on(fx.inner), bone: on(fx.bone), outline: on(fx.outline), shell: on(fx.shell), features: on(fx.features), lipSkin: fx.lip_skin !== "off"});
    Object.assign(VIEW, {pressure: fx.pressure !== "off", particles: fx.particles !== "off", grid: fx.grid === "on", calipers: fx.calipers === "on"});
    const f = m.frame(a); alone.face.update(tele, dt); alone.update(m, f, a, tele, VIEW, dt); renderer.render(alone.scene, alone.camera);
    return {seen: alone.faceView(m, f, a), x, y, k};
  }
  // Chimera's numbers at the right, as on its own page: formants, note, syllable, and the tongue, jaw, lips and soft palate
  function readouts(s, m, a, tele) {
    if (++counted % 4 === 0 || of !== m) { formants = m.transfer(a).formants; of = m; }
    const f = m.frame(a); let vowel = "-", near = Infinity;
    if (formants.length >= 2) for (const v of m.vowels) { const d = Math.hypot(Math.log(formants[0] / v.F1) * 2.2, Math.log(formants[1] / v.F2)); if (d < near) { near = d; vowel = v.ipa; } }
    const info = [];
    if (tele?.t.voicing > .3) info.push(`Note ${noteName(tele.t.f0)} ${tele.t.f0.toFixed(0)} Hz`);
    if (s.syllable) info.push(`Syllable ${s.syllable.text}`);
    info.push(a.epilarynx >= RING - .05 ? "Ring on" : "Ring off");
    drawReadouts(ctx, {w, h, compact: w < 560, slotX: w - 300, slotY: h - 250}, formants, info.map(t => t.toUpperCase()), [
      {label: "Tongue", value: vowel, color: V.green, ipa: vowel !== "-"},
      {label: "Jaw", value: a.jaw.toFixed(1), unit: "cm", color: V.red},
      {label: "Lips", value: a.lipAp.toFixed(1), unit: "cm", color: V.pink},
      f.velumPort > .02 ? {label: "Soft palate", value: f.velumPort.toFixed(2), unit: "cm²", color: V.white} : {label: "Soft palate", value: "Shut", color: V.white}]);
  }
  function bigWord(s, at, dt) {                       // the sung syllable in big letters beside the head, fading after it
    if (s.syllable?.text) { big.text = s.syllable.text.toUpperCase(); big.a = 1; } else big.a *= Math.exp(-dt / .4);
    if (big.a < .02 || !big.text) return;
    const size = Math.round(h * .14 * Math.min(1.8, Math.max(.6, at.k)));
    ctx.save(); ctx.font = `700 ${size}px "Archivo", monospace`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.globalAlpha = .6 * big.a; ctx.fillStyle = V.green; ctx.shadowColor = V.green; ctx.shadowBlur = size * .25;
    ctx.fillText(big.text, Math.min(w - size, at.x + .22 * h * at.k), at.y + .12 * h * at.k); ctx.restore();
  }
  function aim() {
    const size = one.group.scale.y; one.group.updateMatrixWorld(true);
    const high = 205 * size, middle = one.floor + 96 * size, left = Math.min(w * .42, h * .3), angle = (TURN + SWING * wave(clock / 14)) * Math.PI / 180, far = high / 2 / Math.tan(camera.fov * Math.PI / 360);
    camera.position.set(far * Math.cos(angle), middle + far * .05, far * Math.sin(angle)); camera.lookAt(0, middle, 0); place(camera, left);
  }
  requestAnimationFrame(function loop(at) {
    requestAnimationFrame(loop);
    const dt = Math.min(.1, (at - last) / 1000); last = at;
    const s = now(); if (!["head", "roam", "body"].includes(s.look) || canvas.offsetParent === null) { w = 0; return; }
    const body = s.look === "body", m = model(s.voice); if (body && one?.voice !== s.voice) wear(s.voice); fit(); if (!w || !h) return;
    const tele = s.tele && s.t !== null ? s.tele.message(s.tele.indexAt(s.t)) : null, a = tele ? VoiceModel.articFromArray(tele.t.artic) : {...(REST_ARTIC ?? NEUTRAL), epilarynx: s.ring ? RING : 0};
    const sings = tele?.t.voicing > .3; clock += dt; open += ((sings ? 1 : 0) - open) * (1 - Math.exp(-dt / (sings ? .5 : 1.1)));
    if (sings) { const base = {male: 110, female: 220, child: 260}[s.voice], up = Math.min(1, Math.max(0, Math.log2(tele.t.f0 / base) / 1.4)); high += (up - high) * (1 - Math.exp(-dt / .35)); }
    let seen, spot = {x: Math.min(w * .42, h * .3), y: h / 2, k: 1};
    const fx = {...FX, ...s.fx};
    if (body) {
      const {rig, head, view, skinned} = one; aim(); rig.pose(dance(s.beat, clock, open, high)); rig.skin(skinned);
      head.update(camera, a, tele, dt); head.face(skinned, view.posed); view.update(); renderer.render(scene, camera); seen = head.head.faceView(m, m.frame(a), a, camera);
    } else ({seen, ...spot} = face(s, m, tele, a, dt, fx));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    if (!body && fx.big_word === "on") bigWord(s, spot, dt);
    if (body || fx.mouth_words !== "off") words(ctx, seen, m, m.frame(a), a, {w, h, dt});
    if (!body && fx.readouts === "on") readouts(s, m, a, tele);
  });
}
