// The Singer tab's video view: a looped video, the sheet's text scrolling over it, its words filling with colour as they are sung.
// The same look as the files video/make.py makes. Chimera's head is drawn by chimera-view.js.
const FILL = "#b6ff00", CROSS = 1.5, SMOOTH = 1.2, EDGE = .16, STEP = 1 / 30;

// A video that repeats without a jump: a second copy starts under the last seconds of the first, and they swap
export function background(a, b) {
  let front = a, back = b, on = false;
  for (const v of [a, b]) v.ontimeupdate = () => {
    if (v !== front || !on || !(v.duration > 4 * CROSS) || v.currentTime < v.duration - CROSS - .3) return;
    [front, back] = [back, front]; front.currentTime = 0; front.play().catch(() => {});
    front.style.zIndex = 1; back.style.zIndex = 0; front.animate([{opacity: 0}, {opacity: 1}], {duration: CROSS * 1000});
  };
  for (const v of [a, b]) v.onended = () => { if (v === front && on) { v.currentTime = 0; v.play().catch(() => {}); } };      // a very short one
  return {
    set(url) { for (const v of [a, b]) { v.getAnimations().forEach(x => x.cancel()); if (url) v.src = url; else { v.removeAttribute("src"); v.load(); } v.hidden = !url; } front = a; back = b; a.style.zIndex = 1; b.style.zIndex = 0; if (on && url) a.play().catch(() => {}); },
    run(yes) { on = yes; if (yes) { if (front.src) front.play().catch(() => {}); } else { a.pause(); b.pause(); } },
  };
}

// now(): {t: seconds from bar 1, or null when not singing}. set(song) loads the sheet of another song.
// pick(seconds): a word was clicked.
export function text(canvas, now, pick) {
  const ctx = canvas.getContext("2d");
  let offset = 0, sheet = null, turn = 0, strip = null, w = 0, h = 0, dpr = 1, want = "";
  const layer = (wide, high) => { const c = document.createElement("canvas"); c.width = Math.ceil(wide); c.height = Math.ceil(high); return c; };
  function build() {                                // the text at the size it is shown: white with a soft shadow, and the same in colour
    strip = null; if (!sheet || !w) return;
    const k = w * dpr / sheet.width, pad = Math.round(14 * dpr), white = layer(w * dpr + 2 * pad, sheet.height * k + 2 * pad), sung = layer(white.width, white.height), plain = layer(white.width, white.height);
    const p = plain.getContext("2d"); p.imageSmoothingQuality = "high"; p.drawImage(sheet.image, pad, pad, sheet.width * k, sheet.height * k);
    const c = white.getContext("2d"); c.shadowColor = "rgba(0,0,0,.8)"; c.shadowBlur = 9 * dpr; c.drawImage(plain, 0, 0); c.shadowBlur = 4 * dpr; c.drawImage(plain, 0, 0);
    const s = sung.getContext("2d"); s.drawImage(plain, 0, 0); s.globalCompositeOperation = "source-in"; s.fillStyle = FILL; s.fillRect(0, 0, sung.width, sung.height);
    strip = {k, pad, white, sung};
  }
  const fit = () => { const b = canvas.getBoundingClientRect(); dpr = Math.min(2, devicePixelRatio || 1); w = b.width; h = b.height; canvas.width = Math.max(1, Math.round((w + 28) * dpr)); canvas.height = Math.max(1, Math.round(h * dpr)); build(); };
  new ResizeObserver(fit).observe(canvas);
  const between = (x, xs, ys) => { let i = 1; while (i < xs.length - 1 && x > xs[i]) i++; const u = xs[i] > xs[i - 1] ? (x - xs[i - 1]) / (xs[i] - xs[i - 1]) : 1; return ys[i - 1] + (ys[i] - ys[i - 1]) * Math.min(1, Math.max(0, u)); };

  function timing(song, places) {
    const sec = 60 / song.bpm, when = [], where = [], words = [];
    song.lines.forEach((line, i) => {
      const [top, bottom, spots] = places.lines[i]; let word = [], n = 0;
      when.push((line.start + line.end) / 2 * sec); where.push((top + bottom) / 2);
      for (const s of line.syllables) {
        word.push(s); if (s.joined) continue;
        const letters = word.reduce((sum, p) => sum + p.text.length, 0), ts = [], share = []; let done = 0;
        for (const p of word) { ts.push(p.start * sec); share.push(done / letters); done += p.text.length; ts.push(Math.min(p.end, p.start + 1.5) * sec); share.push(done / letters); }      // a long note: filled soon, then held
        const [x0, x1, t = top, b = bottom] = spots[n] || [0, 0]; words.push({top: t, bottom: b, x0, x1, ts, share}); n++; word = [];      // a word keeps its own row

      }
    });
    // Each line is at the height of the mouth halfway through its singing; changes of speed are spread out
    const last = when.length - 1, speed = (where[last] - where[0]) / (when[last] - when[0]);
    when.unshift(when[0] - 30); where.unshift(where[0] - 30 * speed); when.push(song.beats * sec); where.push(places.height);
    const from = when[0], raw = [], way = [], reach = Math.round(3 * SMOOTH / STEP); for (let t = from; t < when.at(-1) + 5; t += STEP) raw.push(between(t, when, where));
    const bell = Array.from({length: 2 * reach + 1}, (_, i) => Math.exp(-.5 * ((i - reach) * STEP / SMOOTH) ** 2)), sum = bell.reduce((x, y) => x + y);
    for (let i = 0; i < raw.length; i++) { let v = 0; for (let j = -reach; j <= reach; j++) v += bell[j + reach] * raw[Math.min(raw.length - 1, Math.max(0, i + j))]; way.push(v / sum); }
    return {words, at: t => { const i = Math.min(way.length - 1.001, Math.max(0, (t - from) / STEP)), n = Math.floor(i); return way[n] + (way[n + 1] - way[n]) * (i - n); }};
  }

  requestAnimationFrame(function loop() {
    requestAnimationFrame(loop);
    if (canvas.offsetParent === null) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height); if (!strip) return;
    const t = now().t ?? -.6, {k, pad, white, sung} = strip, line = h * dpr * parseFloat(getComputedStyle(canvas).getPropertyValue("--line")), top = line - sheet.at(t) * k - pad;
    ctx.drawImage(white, 0, top); offset = top;
    for (const s of sheet.words) {
      if (t <= s.ts[0]) continue;
      const y = s.top * k + pad - 6 * dpr, high = (s.bottom - s.top) * k + 12 * dpr; if (top + y + high < 0 || top + y > canvas.height) continue;
      const x = s.x0 * k + pad - dpr, wide = ((s.x1 - s.x0) * k + 2 * dpr) * between(t, s.ts, s.share);
      if (wide > 0) ctx.drawImage(sung, x, y, wide, high, x, top + y, wide, high);
    }
  });
  canvas.onclick = e => {                           // the word under the pointer, or the nearest one on its line
    if (!strip) return; const x = (e.offsetX * dpr - strip.pad) / strip.k, y = (e.offsetY * dpr - offset - strip.pad) / strip.k;
    const near = sheet.words.filter(s => y > s.top - 45 && y < s.bottom + 12).sort((a, b) => Math.max(a.x0 - x, x - a.x1) - Math.max(b.x0 - x, x - b.x1))[0]; if (near) pick(near.ts[0]);
  };
  return {
    async set(song) {                               // gives false when the song has no sheet
      if (want === song.id) return !!sheet; want = song.id; const mine = ++turn; sheet = strip = null;
      const r = await fetch(`/karaoke/sheet/${song.id}/places.json`); if (!r.ok) { if (mine === turn) want = ""; return false; }
      const places = await r.json(), image = new Image(); image.src = `/karaoke/sheet/${song.id}/text.png?${places.height}`; await image.decode();
      if (mine === turn) { sheet = {...places, image, ...timing(song, places)}; build(); } return true;
    }};
}
