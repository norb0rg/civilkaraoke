// Chimera's head and pitch screens, drawn by Chimera's own code (web/chimera, made by viewer/build.sh) from the movements
// saved while it sang. After AnatomyView.tsx, SingPanel.tsx and PianoRoll.tsx of chimera-vocal-synth (MIT, (c) its authors).
import { initChimera } from "./chimera/wasm/chimera.js";
import { TeleTrack } from "./chimera/show/tele.js";
import { TEXT, V } from "./chimera/ui/colors.js";
import { AnatomyRenderer } from "./chimera/ui/render/anatomy.js";
import { beam, beamPts, Glow, label, LABEL_MIN, labelWidth, seg } from "./chimera/ui/render/vector.js";
import { mouthWords } from "./chimera/ui/mouthWords.js";

await initChimera("/karaoke/chimera/chimera.wasm");
const { VoiceModel } = await import("./chimera/ui/analysis.js");        // reads the engine while it loads, so only now
const { NEUTRAL } = await import("./chimera/wasm/engine.js");
await Promise.all(["300 20px Hershey", "500 12px Hershey", "500 12px Archivo"].map(f => document.fonts.load(f)));

export { TeleTrack, VoiceModel, NEUTRAL };
export const RING = .85, BACK = 9.4;               // BACK: cm from its middle to the back of the head (HEAD.x0 in anatomy.js)
const BODY = {male: {female: 0, child: 0}, female: {female: 1, child: 0}, child: {female: 0, child: 1}};
export const models = {}, model = voice => models[voice] ??= new VoiceModel(BODY[voice], 48000);
const NAMES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"], BLACK = [1, 3, 6, 8, 10];
const midi = hz => 69 + 12 * Math.log2(hz / 440), noteName = hz => { const m = Math.round(midi(hz)); return NAMES[(m % 12 + 12) % 12] + (Math.floor(m / 12) - 1); };

// A black canvas with the glow, redrawn every frame
function screen(canvas, draw, fitted) {
  const ctx = canvas.getContext("2d"), glow = new Glow();
  let w = 0, h = 0, dpr = 1, last = performance.now();
  const fit = () => {
    const b = canvas.getBoundingClientRect(); dpr = Math.min(2, devicePixelRatio || 1); w = b.width; h = b.height;
    canvas.width = Math.max(1, Math.round(w * dpr)); canvas.height = Math.max(1, Math.round(h * dpr)); fitted?.(w, h);
  };
  new ResizeObserver(fit).observe(canvas);
  requestAnimationFrame(function loop(now) {
    requestAnimationFrame(loop);
    const passed = (now - last) / 1000; last = now;
    if (Math.min(2, devicePixelRatio || 1) !== dpr) fit();
    if (!w || !h) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 1;
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(canvas.width / w, 0, 0, canvas.height / h, 0, 0);
    draw(ctx, w, h, Math.min(.05, passed), Math.min(.5, passed));
    glow.apply(canvas, ctx, dpr);
  });
}

// now(): {voice, ring (chosen), tele (TeleTrack or null), t (seconds from bar 1, null when not singing), syllable: {key, text} or null}
// bare: only the head, at the left of the canvas, and the words from its mouth; no readouts
// show(): optional {pressure, particles, grid, calipers} to switch parts of the drawing (the Voice tab); missing = as before
export function head(canvas, now, bare = false, show = () => ({})) {
  const r = new AnatomyRenderer(), words = mouthWords(() => now().syllable, V.green);
  let formants = [], turn = 0, of = null;
  screen(canvas, (ctx, w, h, dt, elapsed) => {
    const s = now(), m = model(s.voice), tele = s.tele && s.t !== null ? s.tele.message(s.tele.indexAt(s.t)) : null;
    const a = tele ? VoiceModel.articFromArray(tele.t.artic) : {...NEUTRAL, epilarynx: s.ring ? RING : 0}, f = m.frame(a);
    r.face.update(tele, elapsed);
    if (++turn % 4 === 0 || of !== m) { formants = m.transfer(a).formants; of = m; }
    let vowel = "-", near = Infinity;
    if (formants.length >= 2) for (const v of m.vowels) { const d = Math.hypot(Math.log(formants[0] / v.F1) * 2.2, Math.log(formants[1] / v.F2)); if (d < near) { near = d; vowel = v.ipa; } }
    const info = [];
    if (tele?.t.voicing > .3) info.push(`Note ${noteName(tele.t.f0)} ${tele.t.f0.toFixed(0)} Hz`);
    if (s.syllable) info.push(`Syllable ${s.syllable.text}`);
    info.push(a.epilarynx >= RING - .05 ? "Ring on" : "Ring off");
    r.draw(ctx, m, f, a, tele, {pressure: true, particles: true, grid: false, calipers: !bare, ...show()}, {
      hover: null, drag: null, showHandles: false, dt, formants: bare ? [] : formants, info: bare ? [] : info.map(x => x.toUpperCase()), slots: bare ? [] : [
        {label: "Tongue", value: vowel, color: V.green, ipa: vowel !== "-"},
        {label: "Jaw", value: a.jaw.toFixed(1), unit: "cm", color: V.red},
        {label: "Lips", value: a.lipAp.toFixed(1), unit: "cm", color: V.pink},
        f.velumPort > .02 ? {label: "Soft palate", value: f.velumPort.toFixed(2), unit: "cm²", color: V.white} : {label: "Soft palate", value: "Shut", color: V.white}]});
    words(ctx, r, m, f, a, {w, h, dt});
  }, (w, h) => { r.resize(bare ? Math.max(560, w) : w, h); if (bare) r.ox = 6 + BACK * r.scale; });     // under 560 it leaves room for readouts
}

// Only the head, one picture at a time, for a video (video/head.py): draw(t, dt) with t in seconds from bar 1
export function bareHead(canvas, voice, tele) {
  const ctx = canvas.getContext("2d"), glow = new Glow(), r = new AnatomyRenderer(), m = model(voice), w = canvas.width, h = canvas.height;
  r.resize(w, h);
  return (t, dt) => {
    const now = tele.message(tele.indexAt(t)), a = VoiceModel.articFromArray(now.t.artic), f = m.frame(a);
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 1; ctx.fillStyle = "#000"; ctx.fillRect(0, 0, w, h);
    r.face.update(now, dt);
    r.draw(ctx, m, f, a, now, {pressure: true, particles: true, grid: false, calipers: false}, {hover: null, drag: null, showHandles: false, dt, formants: [], info: [], slots: []});
    glow.apply(canvas, ctx, 1);
  };
}

// now(): as above; notes(): [{t0, t1, midi, text}] in seconds from bar 1. Green: the sheet. Amber: what the voice did.
const SPEED = 130, NOW_AT = .5, SPAN = 25;
export function pitch(canvas, now, notes) {
  let centre = NaN, of = null;
  screen(canvas, (ctx, w, h, dt) => {
    const s = now(), all = notes(), clock = s.t ?? s.from, left = 34, mid = left + (w - left) * NOW_AT;
    const from = clock - (mid - left) / SPEED, to = clock + (w - mid) / SPEED, x = t => mid + (t - clock) * SPEED;
    const seen = all.filter(n => n.t1 >= from && n.t0 <= to), near = seen.length ? seen : all;
    const want = near.length ? (Math.min(...near.map(n => n.midi)) + Math.max(...near.map(n => n.midi))) / 2 : 60;
    if (of !== all) { of = all; centre = want; }
    centre += (want - centre) * (1 - Math.exp(-dt / .6));
    const bottom = centre - SPAN / 2, top = 6, rowH = (h - top - 4) / SPAN, y = m => h - 4 - (m - bottom + .5) * rowH;
    const dotted = new Path2D();
    for (let m = Math.floor(bottom) - 1; m <= Math.ceil(bottom + SPAN) + 1; m++) {
      const pc = (m % 12 + 12) % 12, yc = y(m);
      if (yc < top || yc > h) continue;
      if (BLACK.includes(pc)) { dotted.moveTo(left, yc); dotted.lineTo(w, yc); }
      if (pc) continue;
      seg(ctx, left, yc + rowH / 2, w, yc + rowH / 2, V.frame, 1);
      if (yc + 5 <= h) label(ctx, `C${Math.floor(m / 12) - 1}`, 6, yc + 3, {size: LABEL_MIN, color: TEXT.secondary, ls: .1});
    }
    beam(ctx, dotted, V.frame, 1, {dash: [1, 5]});
    const barH = Math.max(4, rowH - 3);
    for (const n of seen) {
      const x0 = Math.max(left, x(n.t0)), x1 = Math.max(x0 + 3, x(n.t1)), yc = y(n.midi), live = s.t !== null && n.t0 <= clock && clock <= n.t1, future = n.t0 > clock, box = new Path2D();
      box.rect(x0, yc - barH / 2, x1 - x0, barH);
      if (live) { ctx.save(); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = "rgba(91, 227, 129, .12)"; ctx.fill(box); ctx.restore(); }
      beam(ctx, box, V.green, live ? 1.6 : 1.2, {alpha: live ? 1 : future ? .38 : .62, hot: live});
      if (!n.text) continue;
      const text = n.text.toUpperCase(), o = {size: LABEL_MIN, color: live ? V.white : future ? TEXT.quiet : TEXT.secondary, ls: .12};
      label(ctx, text, x0 + 1, yc - barH / 2 - 4, {...o, moving: x0 + 1 + labelWidth(ctx, text, o) > w});
    }
    if (s.tele && s.t !== null) {
      let run = [];
      const flush = () => { if (run.length > 1) beamPts(ctx, run, V.amber, 1.5, {hot: true}); run = []; };
      for (let i = s.tele.indexAt(Math.max(0, from)), end = s.tele.indexAt(clock); i <= end; i++) {
        const {f0, voicing, clock: t} = s.tele.message(i).t;
        if (voicing > .3 && f0 > 20 && t >= from) run.push([x(t), y(midi(f0))]); else flush();
      }
      flush();
    }
    seg(ctx, mid, top, mid, h, V.white, 1, {dash: [3, 4], alpha: .6});
  });
}
