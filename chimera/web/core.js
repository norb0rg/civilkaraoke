// Shared by the stage and the three styles: the clock, the song's scenes, and setting words.

export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const ease = t => { t = clamp(t); return t * t * t * (t * (6 * t - 15) + 10); };
export const out = t => 1 - Math.pow(1 - clamp(t), 3);
export function seeded(seed) {                     // the same "random" numbers every time
  let s = (seed * 2654435761 + 1013904223) >>> 0;
  return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
}

// The player's state on the Pi, followed by this page's own clock between answers.
export class Clock {
  constructor() { this.state = null; this.offset = 0; this.best = Infinity; this.song = null; }
  take(state, sent, got) {                         // sent/got: when the question left and the answer came, in ms
    if (sent !== undefined) {
      const trip = got - sent;
      this.best = Math.min(this.best * 1.02 + 0.1, 1e6);      // trust an old measurement a little less each time
      if (trip <= this.best) { this.best = trip; this.offset = state.at - (sent + got) / 2000; }
    }
    this.state = state;
  }
  raw() {                                          // beats since bar 1, as the test track follows it
    const s = this.state;
    if (!s) return -4;
    return s.status === "playing" ? s.beat + (performance.timeOrigin / 1000 + performance.now() / 1000 + this.offset - s.at) * s.bpm / 60 : s.beat;
  }
  beat() { return this.raw() + (this.state?.nudge || 0); }    // as the words follow it
}
export const stamp = () => performance.timeOrigin + performance.now();

// Cuts a song into scenes: a line of words, a wait without words, the end. Each scene knows when it is on screen.
export function prepare(song) {
  const READ = 6, LONG = 10;                       // a line shows this many beats ahead; a wait this long gets its own scene
  song.lines.forEach((line, i) => {
    line.i = i;
    line.words = [];
    let word = null;
    for (const s of line.syllables) {
      s.line = line;
      if (!word) line.words.push(word = []);
      word.push(s);
      if (!s.joined) word = null;
    }
    line.text = line.words.map(w => w.map(s => s.text).join("")).join(" ");
    line.name = song.sections[line.section].name;
    line.chorus = /^(chorus|refr)/i.test(line.name);
  });
  const scenes = [];
  song.lines.forEach((line, i) => {
    const before = i ? song.lines[i - 1].end : -1e6, free = line.start - before;
    const wait = free >= LONG;
    let from = line.start - READ;
    if (wait) scenes.push({type: "wait", from: i ? before + .75 : -1e6, next: line, after: i ? song.lines[i - 1] : null,
                           start: i ? before : 0, goal: line.start});
    else from = Math.max(from, before + Math.min(.4, free * .4));
    scenes.push({type: "line", from, line, cue: wait});
  });
  const last = song.lines.at(-1);
  scenes.push({type: "end", from: last.end + 1.5, start: last.end, goal: song.beats, after: last});
  scenes.forEach((s, i) => { s.i = i; s.to = scenes[i + 1]?.from ?? 1e6; });
  song.scenes = scenes;
  song.mid = (song.low + song.high) / 2;
  song.span = Math.max(1, song.high - song.low);
  return song;
}
export function sceneAt(song, b) {
  let i = song.scenes.length - 1;
  while (i && song.scenes[i].from > b) i--;
  return song.scenes[i];
}
export function barsLeft(song, b, goal) {          // whole bars until goal, counting the one we are in
  return song.bars.filter(r => r.start + r.beats > b + 1e-6 && r.start < goal - 1e-6).length;
}
export function barAt(song, b) {
  const r = song.bars.find(r => b < r.start + r.beats) || song.bars.at(-1);
  return {...r, at: b - r.start, i: song.bars.indexOf(r)};
}
export function cueOf(scene, b) {                  // 4, 3, 2, 1 before the first word after a wait; 0 = nothing
  if (scene.type !== "line" || !scene.cue) return 0;
  const left = scene.line.start - b;
  return left > 0 && left <= 4 ? Math.ceil(left) : 0;
}
export function sung(s, b) { return clamp((b - s.start) / Math.max(.05, s.end - s.start)); }
export function pitchAt(s, b) {
  let p = s.notes[0].pitch;
  for (const n of s.notes) if (b >= n.start) p = n.pitch;
  return p;
}

// Sets a line in one or more rows around (0, 0), as large as fits. Gives every syllable its place.
export function setLine(ctx, line, font, {maxW, maxH, size, rows = 3, lead = 1.06}) {
  const REF = 100;
  ctx.font = font(REF);
  const space = ctx.measureText(" ").width;
  const words = line.words.map(w => {
    let text = "";
    const parts = w.map(s => { const x = ctx.measureText(text).width; text += s.text; return {s, x, w: ctx.measureText(text).width - x}; });
    return {parts, w: ctx.measureText(text).width};
  });
  const width = row => row.reduce((a, w) => a + w.w, 0) + space * (row.length - 1);
  let best = null;
  for (let n = 1; n <= Math.min(rows, words.length); n++) {
    for (const split of splits(words, n)) {
      const widest = Math.max(...split.map(width));
      const fit = Math.min(size, maxW / widest * REF, maxH / (n * lead));
      const even = widest - Math.min(...split.map(width));
      const score = fit - even * .02 - n * .5;
      if (!best || score > best.score) best = {score, fit, split};
    }
  }
  const k = best.fit / REF, places = [], step = best.fit * lead;
  best.split.forEach((row, r) => {
    let x = -width(row) * k / 2;
    const y = (r - (best.split.length - 1) / 2) * step;
    for (const w of row) {
      for (const p of w.parts) places.push({s: p.s, x: x + p.x * k, w: p.w * k, y, row: r});
      x += (w.w + space) * k;
    }
  });
  return {size: best.fit, places, rows: best.split.length, h: best.split.length * step, w: Math.max(...best.split.map(width)) * k};
}
function splits(words, n) {                        // every way to cut the words into n rows, in order
  if (n === 1) return [[words]];
  const all = [];
  for (let i = 1; i <= words.length - n + 1; i++) for (const rest of splits(words.slice(i), n - 1)) all.push([words.slice(0, i), ...rest]);
  return all;
}

export function makeCanvas(host) {
  const c = document.createElement("canvas");
  c.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block";
  host.append(c);
  return c;
}
export function program(gl, vertex, fragment) {
  const p = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const s = gl.createShader(kind);
    gl.shaderSource(s, "#version 300 es\nprecision highp float;\n" + text);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {};
  for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
    const {name} = gl.getActiveUniform(p, i);
    u[name] = gl.getUniformLocation(p, name);
  }
  return {p, u};
}
