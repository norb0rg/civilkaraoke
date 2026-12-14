// MIRRORS: a camera filming its own screen. Every sung syllable is caught by the screen, and the picture of the picture
// runs away into a tunnel. Verses stream up and down from the words, choruses burst out and fold into a kaleidoscope. The melody turns the tunnel.
import {clamp, lerp, ease, setLine, makeCanvas, program, sung, pitchAt, barsLeft, barAt, cueOf} from "../core.js";

const H = 900, FONT = s => `800 ${s}px Syne, sans-serif`;

export default function mirrors(host, song) {
  const glass = makeCanvas(host), paper = makeCanvas(host);
  const gl = glass.getContext("webgl2", {alpha: false, antialias: false});
  if (!gl) throw new Error("no WebGL2 in this browser");
  const g = paper.getContext("2d"), seed = document.createElement("canvas"), q = seed.getContext("2d");
  const VERTEX = `out vec2 p; void main() { vec2 v = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4. - 1.; p = v; gl_Position = vec4(v, 0., 1.); }`;
  const loop = program(gl, VERTEX, `
    in vec2 p; out vec4 c; uniform sampler2D old, seed; uniform float aspect, zoom, turn, t, fold, add, keep; uniform vec2 mid; uniform vec3 tint;
    vec2 back(vec2 q, float z) {
      q -= mid; float s = sin(turn), k = cos(turn); q = mat2(k, s, -s, k) * q / z + mid;
      q += .0016 * vec2(sin(q.y * 7. + t * .9), cos(q.x * 6. - t * .7));
      return q;
    }
    float take(vec2 q, int ch) {
      vec2 u = vec2(q.x / aspect, q.y) * .5 + .5;
      if (u.x < 0. || u.x > 1. || u.y < 0. || u.y > 1.) return 0.;
      vec4 v = texture(old, u); return ch == 0 ? v.r : ch == 1 ? v.g : v.b;
    }
    void main() {
      vec2 q = vec2(p.x * aspect, p.y);
      float d = (zoom - 1.) * .22;                         // the three colours run at their own speed, so edges split
      vec3 o = vec3(take(back(q, zoom - d), 0), take(back(q, zoom), 1), take(back(q, zoom + d), 2));
      vec4 s = texture(seed, vec2(p.x, -p.y) * .5 + .5);
      o = o * vec3(keep, keep - .004, keep + .004) - .0012;
      c = vec4(max(max(o, 0.), s.rgb * tint * add), 1.);
    }`);
  const show = program(gl, VERTEX, `
    in vec2 p; out vec4 c; uniform sampler2D old; uniform float aspect, fold, t, calm, twin; uniform vec3 deep;
    vec3 at(vec2 q) { vec2 u = vec2(q.x / aspect, q.y) * .5 + .5; u = abs(mod(u + 1., 2.) - 1.); return texture(old, 1. - abs(1. - u)).rgb; }
    float h(vec2 q) { return fract(sin(dot(q, vec2(12.9, 78.2))) * 43758.5); }
    void main() {
      vec2 q = vec2(p.x * aspect, p.y);
      vec3 a = at(q); a = max(a, at(vec2(-q.x, -q.y)) * twin);      // verses: the same echoes, upside down, going the other way
      if (fold > .001) {
        float r = length(q), w = atan(q.y, q.x) + t * .07, n = 3.14159 / 3.; w = abs(mod(w, 2. * n) - n);
        vec3 k = at(vec2(cos(w), sin(w)) * r); a = mix(a, max(a * .55, k), fold);
      }
      float far = length(q * vec2(.6, 1.));
      a = a * mix(1., .62, calm * smoothstep(.62, .1, abs(p.y)));            // calmer behind the words
      a = 1. - exp(-a * 1.9); a += deep * (1.1 - far * .5) * (.7 + .3 * sin(far * 9. - t * .6));
      a *= .94 + .06 * sin(p.y * 900.);
      c = vec4(a + (h(p * 700. + t) - .5) * .03, 1.);
    }`);
  const empty = gl.createVertexArray();
  const filter = () => { for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); };
  const source = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, source); filter();
  let pair = [], W = 1600, rw = 0, rh = 0, owed = 0, zoom = 1, turn = 0, fold = 0, calm = 0, twin = 0, mid = [0, 0], tint = [1, 1, 1], lay = null, layKey = "";

  function resize(w, h) {
    glass.width = paper.width = w; glass.height = paper.height = h; W = H * w / h; layKey = "";
    const k = Math.min(1, 1280 / w); rw = seed.width = Math.round(w * k); rh = seed.height = Math.round(h * k);
    for (const o of pair) { gl.deleteTexture(o.tex); gl.deleteFramebuffer(o.fb); }
    pair = [0, 1].map(() => {
      const tex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, rw, rh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); filter();
      const fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      return {tex, fb};
    });
  }
  function colour(p, hot) {                        // low notes deep, high notes bright; verses cold, choruses hot
    const v = clamp((p - song.low) / song.span);
    return hot ? [1, lerp(.18, .78, v), lerp(.42, .10, v)] : [lerp(.30, .62, v), lerp(.34, 1, v), lerp(1, .82, v)];
  }
  function frameOf(sides, r, a, thick) {           // a polygon with one side per bar left; a ring when there are many
    q.beginPath(); const n = Math.max(3, sides);
    for (let i = 0; i <= n; i++) { const v = a + i / n * 2 * Math.PI; q[i ? "lineTo" : "moveTo"](Math.sin(v) * r, -Math.cos(v) * r); }
    q.closePath(); q.lineWidth = thick; q.stroke();
  }

  function draw({b, dt, t, scene, status, w, h}) {
    if (glass.width !== w || glass.height !== h) resize(w, h);
    const line = scene.type === "line" ? scene.line : null, first = scene.type === "wait" && !scene.after, over = scene.type === "end" && b > scene.goal;
    const key = line ? "l" + line.i : first ? "title" : "";
    if (key !== layKey) {
      layKey = key;
      lay = line ? setLine(g, line, FONT, {maxW: W * .84, maxH: 360, size: 150, rows: 3, lead: 1.08}) :
        first ? setLine(g, {words: song.title.split(" ").map(x => [{text: x}])}, FONT, {maxW: W * .84, maxH: 380, size: 210, rows: 2, lead: 1.0}) : null;
    }
    const places = lay?.places || [], active = line ? places.find(p => b >= p.s.start && b < p.s.end) : null;
    const hot = !!(line || scene.after || scene.next)?.chorus, pitch = active ? pitchAt(active.s, b) : song.mid, lean = (pitch - song.mid) / song.span;
    const bar = barAt(song, Math.max(0, b)), beat = ((b % 1) + 1) % 1, kick = Math.exp(-beat * 6);
    const swing = Math.sin(t * .11) * .004;

    // what the camera sees this moment: only what is being sung, or the shape of a wait
    const sk = rh / H;
    q.setTransform(1, 0, 0, 1, 0, 0); q.globalCompositeOperation = "source-over"; q.fillStyle = "#000"; q.fillRect(0, 0, rw, rh);
    q.setTransform(sk, 0, 0, sk, rw / 2, rh / 2); q.textBaseline = "alphabetic"; q.textAlign = "left"; q.fillStyle = q.strokeStyle = "#fff"; q.lineJoin = "round";
    let add = 1, bars = 0;
    if (active) {
      const p = sung(active.s, b), grow = 1 + .30 * Math.exp(-(b - active.s.start) * 5);
      q.save(); q.translate(active.x + active.w / 2, active.y); q.scale(grow, grow); q.font = FONT(lay.size);
      q.fillText(active.s.text, -active.w / 2, lay.size * .35); q.restore();
      add = lerp(1, .5, p);
    } else if (first) {
      q.font = FONT(lay.size); q.lineWidth = 3;
      for (const p of places) q.strokeText(p.s.text, p.x, p.y + lay.size * .35);
      add = .35 + .45 * (status === "playing" ? kick : .5 + .5 * Math.sin(t * .9));
    } else if (!line && !over) {
      bars = barsLeft(song, b, scene.goal);
      const p = bar.at / bar.beats;
      frameOf(bars, 250 + 40 * kick, t * .25 + bar.i * .4, 5 + 16 * kick);
      for (let i = 0; i < bar.beats; i++) { const v = i / bar.beats * 2 * Math.PI; if (bar.at >= i) { q.beginPath(); q.arc(Math.sin(v) * 340, -Math.cos(v) * 340, 13, 0, 7); q.fill(); } }
      add = .35 + .65 * kick; bars = bars || 0; calm = lerp(calm, .3 + .2 * p, .05);
    } else if (line && cueOf(scene, b)) {
      frameOf(cueOf(scene, b), 300, 0, 6 + 14 * kick); add = .3 + .6 * kick;
    }

    const soft = Math.min(1, dt * 2.2), quick = Math.min(1, dt * 7);
    const goalZoom = over ? .985 : first ? .988 : !line ? 1.012 + .012 * kick : hot ? 1.016 : 1.0085;
    zoom = lerp(zoom, goalZoom, soft);
    turn = lerp(turn, (active ? lean * .018 : 0) + swing * (hot ? -1 : 1) + (!line && !first ? .006 : 0), soft);
    fold = lerp(fold, hot || (!line && !first && !over) ? .85 : 0, soft);
    calm = lerp(calm, line ? 1 : .35, soft); twin = lerp(twin, line && !hot ? .85 : 0, soft);
    const ax = active ? (active.x + active.w / 2) / (H / 2) : 0, ay = active ? -active.y / (H / 2) : 0;
    mid = [lerp(mid[0], line && !hot ? ax * .3 : ax * .45, quick * .5), lerp(mid[1], line && !hot ? ay - 1.5 : ay * .4 + .10 * Math.sin(t * .23), quick * .5)];
    const want = !line && !first ? colour(song.low + song.span * (.5 + .5 * Math.sin(t * .4)), hot) : colour(pitch, hot);
    tint = tint.map((v, i) => lerp(v, want[i], quick));

    gl.bindVertexArray(empty); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, source);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, seed);
    gl.activeTexture(gl.TEXTURE0); gl.useProgram(loop.p); gl.viewport(0, 0, rw, rh);
    const a = W / H;
    gl.uniform1i(loop.u.old, 0); gl.uniform1i(loop.u.seed, 1); gl.uniform1f(loop.u.aspect, a); gl.uniform1f(loop.u.zoom, zoom); gl.uniform1f(loop.u.turn, turn);
    gl.uniform1f(loop.u.t, t % 1000); gl.uniform1f(loop.u.add, add); gl.uniform1f(loop.u.keep, over ? .992 : !line ? .974 : hot ? .978 : .987);
    gl.uniform2fv(loop.u.mid, mid); gl.uniform3fv(loop.u.tint, tint);
    owed = Math.min(4, owed + dt * 60);            // the tunnel runs at the same speed on a slow computer
    for (; owed >= 1; owed--) {
      gl.bindTexture(gl.TEXTURE_2D, pair[0].tex); gl.bindFramebuffer(gl.FRAMEBUFFER, pair[1].fb); gl.drawArrays(gl.TRIANGLES, 0, 3); pair.reverse();
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, h); gl.useProgram(show.p); gl.bindTexture(gl.TEXTURE_2D, pair[0].tex);
    gl.uniform1i(show.u.old, 0); gl.uniform1f(show.u.aspect, a); gl.uniform1f(show.u.fold, fold); gl.uniform1f(show.u.t, t % 1000); gl.uniform1f(show.u.calm, calm); gl.uniform1f(show.u.twin, twin);
    gl.uniform3f(show.u.deep, hot ? .09 : .02, .012, hot ? .045 : .10); gl.drawArrays(gl.TRIANGLES, 0, 3);

    // the words to read
    const k = h / H;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, h); g.setTransform(k, 0, 0, k, w / 2, h / 2);
    g.textBaseline = "alphabetic"; g.textAlign = "left"; g.lineJoin = "round";
    if (line) {
      const seen = ease((b - scene.from) / Math.min(1, Math.max(.2, line.start - scene.from)) + .15);
      g.font = FONT(lay.size); g.lineWidth = lay.size * .13; g.strokeStyle = "rgba(0,0,0,.82)";
      for (const p of places) g.strokeText(p.s.text, p.x, p.y + lay.size * .35);
      for (const p of places) {
        const done = sung(p.s, b), y = p.y + lay.size * .35;
        g.fillStyle = `rgba(150,154,170,${seen})`; g.fillText(p.s.text, p.x, y);
        if (done > 0) {
          g.save(); g.beginPath(); g.rect(p.x - 3, p.y - lay.size, done >= 1 ? p.w + 6 : (p.w + 6) * clamp(done * 1.15 + .1), lay.size * 2); g.clip();
          g.fillStyle = "#fff"; g.fillText(p.s.text, p.x, y); g.restore();
        }
      }
      const next = song.scenes[scene.i + 1];
      if (next.type === "line") small(next.line.text, 372, 36, .72 * seen);
    } else if (first) {
      g.font = FONT(lay.size); g.fillStyle = "#fff";
      for (const p of places) g.fillText(p.s.text, p.x, p.y + lay.size * .35);
      small(song.artist, lay.h / 2 + 66, 40, .9); small(scene.next.text, 372, 36, .72);
      if (b < 0 && status === "playing") small(String(Math.ceil(-b)), -290, 90, 1);
    } else if (!over) {
      small(String(bars), 58, 170, 1);
      if (scene.next) small(scene.next.text, 372, 36, .72);
    }
  }
  function small(text, y, size, alpha) {
    g.textAlign = "center"; g.font = FONT(size); g.lineWidth = size * .22; g.strokeStyle = `rgba(0,0,0,${.75 * alpha})`; g.strokeText(text, 0, y, W * .9);
    g.fillStyle = `rgba(226,228,238,${alpha})`; g.fillText(text, 0, y, W * .9); g.textAlign = "left";
  }
  return {draw, stop() { gl.getExtension("WEBGL_lose_context")?.loseContext(); }};
}
