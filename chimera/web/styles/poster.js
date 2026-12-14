// POSTER: the whole song is one enormous printed sheet. The camera flies from line to line, turning the sheet so the
// line it reaches is upright, and in the waits it pulls back to show everything sung so far. Grey = to come, solid = sung.
import {clamp, lerp, ease, seeded, setLine, makeCanvas, sung, barsLeft, cueOf} from "../core.js";

const T = 1000, GAP = 14, FONT = s => `${s}px Dela, sans-serif`;
const INKS = [
  {paper: "#dfe3e1", ink: "#101314", hot: "#ff3a12", cold: "#1f49e0"},
  {paper: "#e9c92f", ink: "#17120c", hot: "#d8261c", cold: "#14694f"},
];

export default function poster(host, song) {
  const c = makeCanvas(host), g = c.getContext("2d", {alpha: false});
  const ink = INKS[song.index % INKS.length];
  const n = song.scenes.length, cols = Math.max(3, Math.round(Math.sqrt(n * 1.7)));
  const TURNS = [0, -90, 0, 90, 0, 0, 180, 90, 0, -90, 180, 0];
  let angle = 0;
  const tiles = song.scenes.map((scene, i) => {
    const row = Math.floor(i / cols), col = row % 2 ? cols - 1 - i % cols : i % cols, rnd = seeded(i * 7 + 3);
    const turn = scene.type === "line" && !scene.cue ? TURNS[(i * 5 + song.index) % TURNS.length] : 0;
    angle += ((turn - angle) % 360 + 540) % 360 - 180;               // the short way round
    const line = scene.type === "line" ? scene.line : null, chorus = line?.chorus;
    const look = scene.type !== "line" ? {back: ink.ink, type: ink.paper, hot: ink.hot, mark: ink.hot} :
      chorus ? {back: ink.hot, type: ink.paper, hot: ink.ink, mark: ink.ink, dark: 1} :
      i % 7 === 4 ? {back: ink.cold, type: ink.paper, hot: ink.hot, mark: ink.hot, dark: 1} :
      {back: ink.paper, type: ink.ink, hot: ink.hot, mark: i % 3 ? ink.cold : ink.hot};
    const tile = {scene, line, look, x: (col + .5) * T, y: (row + .5) * T, angle: angle * Math.PI / 180, shape: Math.floor(rnd() * 5), a: rnd(), b: rnd()};
    if (line) tile.set = setLine(g, line, FONT, {maxW: 900, maxH: 440, size: 330, rows: 4, lead: 1.04});
    return tile;
  });
  const rows = Math.ceil(n / cols), all = {x: cols * T / 2, y: rows * T / 2};
  const first = tiles[0];
  first.title = setLine(g, {words: song.title.split(" ").map(t => [{text: t}])}, FONT, {maxW: 900, maxH: 440, size: 330, rows: 3, lead: 1.04});

  // Where the camera is for one tile, at beat b. zoom = screen heights per sheet unit, so 1/zoom units fit in the height.
  function pose(tile, b, aspect) {
    const near = Math.min(aspect / 1010, 1 / 640), far = Math.min(aspect / (cols * T + 200), 1 / (rows * T + 200));
    const {scene} = tile;
    if (tile.line) {
      const l = tile.line, p = clamp((b - l.start) / (l.end - l.start));
      const at = tile.set.places.find(q => b < q.s.end) || tile.set.places.at(-1);
      const lean = b > l.start - 1 ? ease((b - l.start + 1) / 1.5) : 0;
      const ox = (at.x + at.w / 2) * .05 * lean, oy = at.y * .10 * lean, s = Math.sin(tile.angle), k = Math.cos(tile.angle);
      return {x: tile.x + ox * k - oy * s, y: tile.y + ox * s + oy * k, a: tile.angle + (p - .5) * .012, z: near * (1 + .035 * p)};
    }
    if (scene.type === "end") {
      const p = ease((b - scene.from) / 14), drift = (b - scene.from) * .002;
      return {x: lerp(tile.x, all.x, p), y: lerp(tile.y, all.y, p), a: lerp(tile.angle, 0, p) + Math.sin(drift) * .05 * p, z: Math.exp(lerp(Math.log(near), Math.log(far), p))};
    }
    if (!scene.after) return {x: tile.x, y: tile.y, a: tile.angle, z: near};
    const p = clamp((b - scene.from) / (scene.to - scene.from)), away = ease(p * 4 - .5) * ease((1 - p) * 4);       // out over the sheet and back
    return {x: lerp(tile.x, all.x, away * .75), y: lerp(tile.y, all.y, away * .6), a: tile.angle + away * .22, z: Math.exp(lerp(Math.log(near), Math.log(far * 1.5), away))};
  }
  function camera(scene, b, aspect) {
    const here = pose(tiles[scene.i], b, aspect), before = tiles[scene.i - 1];
    if (!before) return here;
    const prev = song.scenes[scene.i - 1].type === "line" ? song.scenes[scene.i - 1].line.end : scene.from;
    const take = clamp((scene.line ? scene.line.start : scene.from + 4) - scene.from, .7, 1.8), p = ease((b - scene.from) / take);
    if (p >= 1 || b < prev) return p >= 1 ? here : pose(before, b, aspect);
    const from = pose(before, b, aspect), far = Math.hypot(tiles[scene.i].x - before.x, tiles[scene.i].y - before.y) / T;
    return {x: lerp(from.x, here.x, p), y: lerp(from.y, here.y, p), a: lerp(from.a, here.a, p),
            z: Math.exp(lerp(Math.log(from.z), Math.log(here.z), p)) * (1 - Math.sin(p * Math.PI) * Math.min(.45, .22 * far))};
  }

  function shapes(tile) {                          // one big printed shape behind each line
    const {look, shape, a, b} = tile;
    g.fillStyle = look.mark; g.strokeStyle = look.mark; g.globalAlpha = look.dark ? .22 : .9;
    g.save(); g.beginPath(); g.rect(-T / 2 + GAP, -T / 2 + GAP, T - 2 * GAP, T - 2 * GAP); g.clip(); g.beginPath();
    const side = a < .5 ? -1 : 1, end = b < .5 ? -1 : 1;               // kept to the edges, away from the words
    if (shape === 0) { g.arc(side * 330, end * 430, 170 + a * 70, 0, 7); g.fill(); }
    else if (shape === 1) { g.lineWidth = 46; for (let i = 0; i < 3; i++) { g.beginPath(); g.arc(side * 480, end * 480, 80 + i * 84, 0, 7); g.stroke(); } }
    else if (shape === 2) { for (let i = 0; i < 9; i++) g.fillRect(side * 440 - side * i * 46 - 12, end * 470 - (end > 0 ? 170 - i * 14 : 0), 24, 170 - i * 14); }
    else if (shape === 3) { g.moveTo(side * 500, end * 500); g.lineTo(side * 500, end * 250); g.lineTo(-side * 260, end * 500); g.fill(); }
    else for (let i = 0; i < 12; i++) for (let j = 0; j < 4; j++) { g.beginPath(); g.arc(side * (470 - i * 46), end * (470 - j * 46), 19 - i * 1.4, 0, 7); g.fill(); }
    g.restore(); g.globalAlpha = 1;
  }
  function drawLine(tile, b) {
    const {set, look, line} = tile, base = set.size * .36;
    g.font = FONT(set.size); g.lineJoin = "round";
    g.lineWidth = set.size * .085; g.strokeStyle = look.back;
    for (const p of set.places) g.strokeText(p.s.text, p.x, p.y + base);            // keeps the shapes off the letters
    for (const p of set.places) {
      const done = sung(p.s, b), on = done > 0 && done < 1, y = p.y + base;
      if (done < 1) {
        g.globalAlpha = look.dark ? .52 : .38; g.fillStyle = look.type; g.fillText(p.s.text, p.x, y); g.globalAlpha = 1;
      }
      if (on) {
        g.save(); g.beginPath(); g.rect(p.x - 4, p.y - set.size, (p.w + 8) * clamp(done * 1.15 + .12), set.size * 2); g.clip();
        g.fillStyle = look.hot; g.fillText(p.s.text, p.x, y); g.restore();
      } else if (done >= 1) {
        const cool = clamp((b - p.s.end) / .5);
        g.fillStyle = look.type; g.fillText(p.s.text, p.x, y);
        if (cool < 1) { g.globalAlpha = 1 - cool; g.fillStyle = look.hot; g.fillText(p.s.text, p.x, y); g.globalAlpha = 1; }
      }
    }
    // the sheet music of the line: one bar per note, as wide as it is long and as high as it is sung
    const long = line.end - line.start, k = 900 / long, y0 = set.h / 2 + 62;
    for (const {s} of set.places) for (const m of s.notes) {
      const past = b >= m.start, yy = y0 - (m.pitch - song.low) / song.span * 34;
      g.globalAlpha = past ? 1 : .3; g.fillStyle = past && b < m.start + m.len ? look.hot : look.type;
      g.fillRect(-450 + (m.start - line.start) * k, yy, m.len * k - 5, 11);
    }
    g.globalAlpha = 1;
  }
  function drawWait(tile, b) {                     // a block per bar, knocked out one by one
    const {scene, look} = tile;
    if (tile === first) {
      g.font = FONT(first.title.size); g.fillStyle = look.type;
      for (const p of first.title.places) g.fillText(p.s.text, p.x, p.y + first.title.size * .36);
      g.font = FONT(46); g.fillStyle = look.hot; g.textAlign = "center"; g.fillText(song.artist, 0, first.title.h / 2 + 70); g.textAlign = "left";
      return;
    }
    const goal = Math.min(scene.goal, song.beats), bars = song.bars.filter(r => r.start + r.beats > scene.from && r.start < goal - .01);
    const across = Math.ceil(Math.sqrt(bars.length * 1.8)), s = Math.min(880 / across, 520 / Math.ceil(bars.length / across));
    const down = Math.ceil(bars.length / across);
    bars.forEach((r, i) => {
      const p = clamp((b - r.start) / r.beats), bx = (i % across - across / 2) * s, by = (Math.floor(i / across) - down / 2) * s, m = s * .09;
      g.fillStyle = p >= 1 ? look.hot : look.type; g.globalAlpha = p >= 1 ? 1 : .22;
      g.fillRect(bx + m, by + m, s - 2 * m, s - 2 * m); g.globalAlpha = 1;
      if (p > 0 && p < 1) { const beat = Math.floor(p * r.beats + 1e-6) + 1; g.fillStyle = look.hot; g.fillRect(bx + m, by + m, (s - 2 * m) * Math.min(1, beat / r.beats), s - 2 * m); }
    });
  }

  function draw({b, scene, w, h}) {
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    const aspect = w / h, cam = camera(scene, b, aspect), z = cam.z * h;
    const r = song.bars.length ? (b % 1 + 1) % 1 : 0, bump = b > 0 && b < song.beats ? 1 + .006 * Math.exp(-r * 7) : 1;
    g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = "#060707"; g.fillRect(0, 0, w, h);
    const cos = Math.cos(-cam.a) * z * bump, sin = Math.sin(-cam.a) * z * bump;
    const reach = Math.hypot(w, h) / 2 / z + T * .72;
    for (const tile of tiles) {
      if (Math.hypot(tile.x - cam.x, tile.y - cam.y) > reach) continue;
      g.setTransform(cos, sin, -sin, cos, w / 2 - cam.x * cos + cam.y * sin, h / 2 - cam.x * sin - cam.y * cos);
      g.translate(tile.x, tile.y); g.rotate(tile.angle);
      g.fillStyle = tile.look.back; g.fillRect(-T / 2 + GAP / 2, -T / 2 + GAP / 2, T - GAP, T - GAP);
      g.textAlign = "left"; g.textBaseline = "alphabetic";
      if (tile.line) { shapes(tile); drawLine(tile, b); } else drawWait(tile, b);
    }
    // a strip along the bottom: what comes next, so the turn of the camera never hides the words
    g.setTransform(h / 900, 0, 0, h / 900, 0, 0);
    const W = 900 * aspect, next = song.scenes[scene.i + 1], cue = cueOf(scene, b);
    let text = "", mark = "";
    if (scene.type === "line") { if (next.type === "line") text = next.line.text; mark = cue ? String(cue) : "next"; if (!text && !cue) mark = ""; }
    else if (scene.type === "wait") { text = scene.next.text; mark = scene.after ? String(barsLeft(song, b, scene.goal)) + " bars" : b >= -8 && b < 0 ? String(Math.ceil(-b)) : "first"; }
    if (text || mark) {
      g.fillStyle = ink.ink; g.fillRect(0, 836, W, 64);
      g.font = FONT(30); const mw = g.measureText(mark).width + 44;
      g.fillStyle = cue ? ink.hot : ink.paper; g.fillRect(0, 836, mw, 64);
      g.fillStyle = cue ? ink.paper : ink.ink; g.fillText(mark, 22, 879);
      g.fillStyle = ink.paper; g.fillText(text, mw + 26, 879, W - mw - 50);
    }
  }
  return {draw};
}
