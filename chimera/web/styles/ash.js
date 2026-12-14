// ASH: a dark room full of dust. The dust gathers into the line before it is sung, glows syllable by syllable,
// and blows away as ash when the syllable ends. A wait is a ring of dust that burns down like a fuse.
import {clamp, lerp, ease, out, setLine, makeCanvas, program, sung, pitchAt, barsLeft, cueOf} from "../core.js";

const H = 900, FONT = s => `${s}px Gloock, serif`;

export default function ash(host, song) {
  const glass = makeCanvas(host), paper = makeCanvas(host);
  const gl = glass.getContext("webgl2", {alpha: false, antialias: false});
  if (!gl) throw new Error("no WebGL2 in this browser");
  const g = paper.getContext("2d"), tool = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
  const N = /aarch64|armv/i.test(navigator.platform) ? 8000 : 16000;
  const f32 = () => new Float32Array(N);
  const x = f32(), y = f32(), vx = f32(), vy = f32(), hx = f32(), hy = f32(), heat = f32(), grain = f32(), pace = f32(), part = f32();
  const who = new Int32Array(N).fill(-1);          // -1 = loose, otherwise the syllable (or ring) it belongs to
  const data = new Float32Array(N * 5);
  let W = 1600, form = null, formed = 0, formKey = null, lastBeat = null, glow = [0, 0, 0], turn = 0;

  for (let i = 0; i < N; i++) {
    x[i] = (Math.random() - .5) * 2000; y[i] = (Math.random() - .5) * 1000;
    grain[i] = .7 + Math.pow(Math.random(), 4) * 3.2; pace[i] = .55 + Math.random() * .9;
  }

  const dust = program(gl, `
    layout(location=0) in vec2 at; layout(location=1) in vec3 look; uniform vec2 half_; uniform float px; out vec2 v;
    void main() { gl_Position = vec4(at.x / half_.x, -at.y / half_.y, 0., 1.); gl_PointSize = max(1.5, look.x * px); v = look.yz; }`, `
    in vec2 v; out vec4 c;
    void main() {
      float d = length(gl_PointCoord - .5) * 2.; float a = smoothstep(1., .1, d) * v.y;
      vec3 cold = vec3(.50, .64, .72), warm = vec3(1., .40, .13), white = vec3(1., .93, .78);
      c = vec4(mix(mix(cold, warm, smoothstep(0., .45, v.x)), white, smoothstep(.55, 1., v.x)) * a, a);
    }`);
  const room = program(gl, `
    out vec2 p; void main() { vec2 q = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2. ; p = q * 2. - 1.; gl_Position = vec4(p, 0., 1.); }`, `
    in vec2 p; out vec4 c; uniform vec2 half_; uniform vec3 glow; uniform float t;
    float h(vec2 q) { return fract(sin(dot(q, vec2(41.3, 289.1))) * 43758.5); }
    float n(vec2 q) { vec2 i = floor(q), f = fract(q); f = f*f*(3.-2.*f);
      return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
    void main() {
      vec2 q = vec2(p.x, -p.y) * half_; float fog = n(q / 260. + vec2(t * .05, t * .02)) * .6 + n(q / 110. - vec2(t * .04, 0.)) * .4;
      float far = length(q) / length(half_);
      vec3 col = mix(vec3(.022, .036, .045), vec3(.004, .006, .010), far) * (.55 + fog * .9);
      float d = length((q - glow.xy) * vec2(1., 1.25));
      col += vec3(1., .33, .10) * glow.z * (.16 * exp(-d / 190.) + .05 * exp(-d / 520.)) * (.55 + fog * .8);
      c = vec4(col + (h(p * 931. + t) - .5) * .012, 1.);
    }`);
  const vao = gl.createVertexArray(), buffer = gl.createBuffer(), empty = gl.createVertexArray();
  gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, data.byteLength, gl.DYNAMIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 20, 0);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 20, 8);

  function loosen(i, push) {
    who[i] = -1;
    vx[i] += (Math.random() - .35) * 170 * push; vy[i] -= (40 + Math.random() * 230) * push;
  }
  // Points inside the letters of one syllable.
  function inside(place, size) {
    const k = .6, w = Math.ceil((place.w + 20) * k), h = Math.ceil(size * 1.5 * k);
    tool.canvas.width = w; tool.canvas.height = h;
    tool.setTransform(k, 0, 0, k, 10 * k, 0); tool.font = FONT(size); tool.textBaseline = "alphabetic"; tool.fillStyle = "#fff";
    tool.fillText(place.s.text, 0, size * 1.05);
    const a = tool.getImageData(0, 0, w, h).data, spots = [];
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (a[(j * w + i) * 4 + 3] > 120) spots.push(place.x + i / k - 10, place.y + j / k - size * .70);
    return spots;
  }
  function gather(layout, b, share) {
    const all = layout.places.map(p => p.s.end !== undefined && b > p.s.end + .2 ? [] : inside(p, layout.size));
    const total = all.reduce((a, s) => a + s.length, 0) || 1, budget = N * share;
    let i = Math.floor(Math.random() * N), left = N;
    const free = () => { while (left-- > 0) { i = (i + 1) % N; if (who[i] < 0) return i; } return -1; };
    all.forEach((spots, n) => {
      for (let m = Math.round(budget * spots.length / total); m > 0; m--) {
        const j = free(); if (j < 0) return;
        const s = Math.floor(Math.random() * spots.length / 2) * 2;
        who[j] = n; hx[j] = spots[s] + Math.random() * 1.6; hy[j] = spots[s + 1] + Math.random() * 1.6;
      }
    });
  }
  function change(scene, key, b) {
    for (let i = 0; i < N; i++) if (who[i] >= 0) loosen(i, form?.type === "line" ? .35 : .6);
    formKey = key; formed = 0; form = null;
    const maxW = W * .86;
    if (key === "title") {
      const words = song.title.split(" ").map(t => [{text: t}]);
      form = {type: "title", layout: setLine(tool, {words}, FONT, {maxW, maxH: 420, size: 230, rows: 2})};
      gather(form.layout, b, .8);
    } else if (scene.type === "line") {
      form = {type: "line", layout: setLine(tool, scene.line, FONT, {maxW, maxH: 430, size: 170, rows: 3, lead: 1.12})};
      gather(form.layout, b, .8);
    } else if (key !== "nothing") {
      form = {type: "ring", r: 265};
      for (let i = 0; i < N * .55; i++) {
        const a = part[i] = Math.random(), r = form.r + (Math.random() + Math.random() + Math.random() - 1.5) * 24;
        who[i] = 9999; hx[i] = Math.sin(a * 2 * Math.PI) * r; hy[i] = -Math.cos(a * 2 * Math.PI) * r;
      }
    }
  }

  function draw({b, dt, t, scene, w, h}) {
    if (glass.width !== w || glass.height !== h) { glass.width = paper.width = w; glass.height = paper.height = h; }
    const wide = H * w / h;
    if (Math.abs(wide - W) > 1) { W = wide; formKey = null; }
    const first = scene.type === "wait" && !scene.after, over = scene.type === "end" && b > scene.goal;
    const key = first ? "title" : over ? "nothing" : scene.i;
    if (key !== formKey || (lastBeat !== null && b < lastBeat - .6)) change(scene, key, b);
    lastBeat = b; formed += dt;

    // which syllable glows, and how far the fuse has burnt
    const layout = form?.layout, places = layout?.places || [];
    let active = null, left = 1;
    if (form?.type === "line") active = places.find(p => b >= p.s.start && b < p.s.end) || null;
    if (form?.type === "ring") left = 1 - clamp((b - scene.from) / (Math.min(scene.to, scene.goal) - scene.from));
    const lift = active ? -(pitchAt(active.s, b) - song.mid) / song.span * 70 : 0;
    const lit = new Float32Array(places.length), gone = new Uint8Array(places.length);
    if (form?.type === "line") places.forEach((p, n) => { lit[n] = b >= p.s.start && b < p.s.end ? 1 : 0; gone[n] = b > p.s.end + .12 ? 1 : 0; });

    const s1 = t * .21, s2 = t * .13, slow = Math.exp(-dt * 1.3), cool = Math.exp(-dt / .9);
    for (let i = 0; i < N; i++) {
      const me = who[i];
      if (me >= 0) {
        let tx = hx[i], ty = hy[i], k = 6.5 * pace[i] * ease(formed / .9 + .25);
        if (me === 9999) {
          heat[i] = Math.max(heat[i] * cool, part[i] > left - .012 ? .9 : 0);
          if (part[i] > left) { heat[i] = 1; loosen(i, .55); }
        } else if (form.type === "line") {
          if (gone[me]) { loosen(i, 1); continue; }
          if (lit[me]) {
            const go = clamp((hx[i] - places[me].x) / Math.max(1, places[me].w)) < sung(places[me].s, b) * 1.1 + .25;
            if (go) heat[i] += (1 - heat[i]) * Math.min(1, dt * 14);
            ty += lift * .35; tx += Math.sin(t * 31 + i) * 1.6; ty += Math.cos(t * 27 + i * 1.7) * 1.6; k *= 1.7;
            if (Math.random() < dt * .22) { loosen(i, .9); continue; }      // a held note keeps shedding sparks
          } else heat[i] *= cool;
        } else heat[i] += (.12 + .1 * Math.sin(t * .8 + hx[i] * .006) - heat[i]) * dt * 2;
        k = Math.min(k, 16);
        vx[i] += ((tx - x[i]) * k * k - 2 * k * vx[i]) * dt; vy[i] += ((ty - y[i]) * k * k - 2 * k * vy[i]) * dt;
      } else {
        const a = x[i] * .0042, c = y[i] * .0051, z = pace[i] * 62;
        const u = (Math.cos(c + s1) + .6 * Math.cos(c * 2.3 - a * 1.4 - s2)) * z + 9;
        const v = (Math.sin(a - s2) + .6 * Math.sin(a * 2.1 + c * 1.2 + s1)) * z - 10;
        vx[i] = u + (vx[i] - u) * slow; vy[i] = v + (vy[i] - v) * slow;
        heat[i] *= cool;
        const ex = W / 2 + 40, ey = H / 2 + 40;
        if (x[i] > ex) x[i] = -ex; else if (x[i] < -ex) x[i] = ex;
        if (y[i] > ey) y[i] = -ey; else if (y[i] < -ey) y[i] = ey;
      }
      x[i] += vx[i] * dt; y[i] += vy[i] * dt;
    }
    for (let i = 0, o = 0; i < N; i++) {
      const tied = who[i] >= 0;
      data[o++] = x[i]; data[o++] = y[i]; data[o++] = grain[i] * (tied ? 1.5 : 1.9) * (1 + heat[i] * .9); data[o++] = heat[i];
      data[o++] = (tied ? .62 : .24) + heat[i] * .4;
    }

    // light follows the voice, or the end of the fuse
    let gx = glow[0], gy = glow[1], gz = 0;
    if (active) { gx = active.x + active.w * sung(active.s, b); gy = active.y + lift * .35; gz = 1; }
    else if (form?.type === "ring" && left > 0) { gx = Math.sin(left * 2 * Math.PI) * form.r; gy = -Math.cos(left * 2 * Math.PI) * form.r; gz = .6; }
    glow = [lerp(glow[0], gx, Math.min(1, dt * 12)), lerp(glow[1], gy, Math.min(1, dt * 12)), lerp(glow[2], gz, Math.min(1, dt * 7))];

    gl.viewport(0, 0, w, h); gl.disable(gl.BLEND);
    gl.useProgram(room.p); gl.bindVertexArray(empty);
    gl.uniform2f(room.u.half_, W / 2, H / 2); gl.uniform3fv(room.u.glow, glow); gl.uniform1f(room.u.t, t % 1000); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
    gl.useProgram(dust.p); gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferSubData(gl.ARRAY_BUFFER, 0, data);
    gl.uniform2f(dust.u.half_, W / 2, H / 2); gl.uniform1f(dust.u.px, h / H); gl.drawArrays(gl.POINTS, 0, N);

    // the letters themselves, thin over the dust, so the line can always be read
    const k = h / H;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, h); g.setTransform(k, 0, 0, k, w / 2, h / 2);
    g.textBaseline = "alphabetic"; g.textAlign = "left";
    const seen = ease(formed / 1.1);
    if (form?.type === "line") {
      g.font = FONT(layout.size);
      for (const p of places) {
        const done = sung(p.s, b), after = clamp((b - p.s.end) / 1.3), by = p.y + layout.size * .35, up = p === active ? lift * .35 : 0;
        if (done > 0 && done < 1) {
          const fill = g.createLinearGradient(p.x, 0, p.x + p.w, 0);
          fill.addColorStop(clamp(done - .05), "rgba(255,240,214,.95)"); fill.addColorStop(clamp(done + .12), "rgba(205,220,228,.66)");
          g.fillStyle = fill;
        } else g.fillStyle = done ? `rgba(255,170,110,${.75 * (1 - out(after)) + .07})` : `rgba(205,220,228,${.40 + .28 * seen})`;
        g.fillText(p.s.text, p.x, by + up);
      }
      const cue = cueOf(scene, b);
      for (let i = 0; i < cue; i++) { g.fillStyle = "rgba(255,150,80,.9)"; g.beginPath(); g.arc((i - 1.5) * 34, -layout.h / 2 - 62, 6, 0, 7); g.fill(); }
      const next = song.scenes[scene.i + 1];
      if (next?.type === "line") small(next.line.text, H / 2 - 74, 38, .42 * seen);
    } else if (form?.type === "ring") {
      const bars = barsLeft(song, b, scene.goal), text = String(bars);
      g.textAlign = "center"; g.font = FONT(170); g.fillStyle = `rgba(205,220,228,${.5 * seen})`; g.fillText(text, 0, 44);
      small(bars === 1 ? "bar" : "bars", 100, 30, .4 * seen);
      if (scene.next) small(scene.next.text, H / 2 - 74, 38, .36 * seen);
    } else if (form?.type === "title") {
      g.font = FONT(layout.size); g.fillStyle = `rgba(205,220,228,${.34 * seen})`;
      for (const p of places) g.fillText(p.s.text, p.x, p.y + layout.size * .35);
      small(song.artist, layout.h / 2 + 70, 40, .6 * seen);
      small(scene.next.text, H / 2 - 74, 38, .42 * seen);
    }
  }
  function small(text, yy, size, alpha) {
    g.textAlign = "center"; g.font = FONT(size); g.fillStyle = `rgba(205,220,228,${alpha})`; g.fillText(text, 0, yy, W * .9); g.textAlign = "left";
  }
  return {draw, stop() { gl.getExtension("WEBGL_lose_context")?.loseContext(); }};
}
