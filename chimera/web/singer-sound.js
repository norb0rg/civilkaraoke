// The sound of the effect Singer on another computer: the dashboard there plays the same recordings itself, in step with the picture on
// the projector. The Singer page on the Pi reports when its song started by the Pi's clock; how far this computer's clock is off is measured.
const api = "/karaoke/api/", OFF = 60;                // OFF: ms it may be out of step before it is put right
const getJson = async u => (await fetch(u, {cache: "no-store"})).json();
let c = null, out = null, now = null, info = null, shift = null, measured = 0, starts = [], bad = 0, busy = false, wish = false, state = "";
const loaded = {};

async function clock() {                              // the quickest of some answers says best what time it is on the Pi
  let best = Infinity;
  for (let i = 0; i < 8; i++) { const a = performance.timeOrigin + performance.now(), {time} = await getJson(api + "clock"), b = performance.timeOrigin + performance.now(); if (b - a < best) { best = b - a; shift = time - (a + b) / 2; } }
  measured = Date.now();
}
const piTime = () => performance.timeOrigin + performance.now() + shift;
const load = url => loaded[url] ??= fetch(url).then(r => { if (!r.ok) throw new Error("The sound could not be loaded."); return r.arrayBuffer(); }).then(b => c.decodeAudioData(b)).catch(e => { delete loaded[url]; throw e; });
function stop() { if (now) for (const n of now.nodes) { n.gain.setTargetAtTime(0, c.currentTime, .01); try { n.stop(c.currentTime + .06); } catch {} } now = null; }
const middle = xs => [...xs].sort((a, b) => a - b)[xs.length >> 1];

async function step(show) {
  const {set, turn, report} = show;
  if (!c) {
    c = new AudioContext(); out = {voice: c.createGain(), music: c.createGain()}; for (const g of Object.values(out)) g.connect(c.destination);
    for (const e of ["pointerdown", "keydown"]) addEventListener(e, () => wish && c.resume());
  }
  if (c.state !== "running") { c.resume(); await new Promise(r => setTimeout(r, 100)); if (c.state !== "running") { state = "Click anywhere on this page to hear it."; return; } }
  if (Date.now() - measured > 30000) await clock();
  info ??= await getJson(api + "singer"); out.voice.gain.value = set["pc-voice"]; out.music.gain.value = set.with ? set["pc-music"] : 0;
  const key = [turn, set.song, set.voice, set.ring].join("/");
  if (report.start == null || report.turn !== turn) { stop(); starts = []; state = "Waiting for the song to start…"; return; }
  if (starts.key !== key) { starts = []; starts.key = key; } starts.push(report.start); if (starts.length > 7) starts.shift();
  // where in the song the sound must be at this moment, so that it is heard when the picture is seen
  const should = () => (piTime() - middle(starts) - set.delay) / 1000 + (c.outputLatency || c.baseLatency || 0);
  if (now?.key === key) {
    const wrong = (c.currentTime - now.t0 - should()) * 1000; state = "Playing on this computer"; bad = Math.abs(wrong) > OFF ? bad + 1 : 0;
    if (bad < 2) return;
  }
  const [voice, music] = await Promise.all([load(`/karaoke/sung/${set.song}/${encodeURIComponent(set.voice + set.ring)}`), load(`/karaoke/track/${set.song}/music`).catch(() => null)]);
  if (!wish) return;
  stop(); bad = 0;
  const nodes = [], begin = c.currentTime + .1, at = should() + .1;
  for (const [data, to, from] of [[voice, out.voice, at], [music, out.music, at + info.trackStart[set.song]]]) {
    if (!data || from >= data.duration) continue;
    const n = c.createBufferSource(), g = c.createGain(); n.buffer = data; n.gain = g.gain; g.gain.setValueAtTime(0, begin); g.gain.linearRampToValueAtTime(1, begin + .03); n.connect(g).connect(to); n.start(begin + Math.max(0, -from), Math.max(0, from)); nodes.push(n);
  }
  now = {key, t0: begin - at, nodes}; state = "Playing on this computer";
}

// on: the singer runs and this browser was told to play it. Called about twice a second; gives a line of text for the page.
export async function play(on) {
  wish = on; if (!on) { if (c) stop(); return ""; }
  if (busy) return state; busy = true;
  try { const show = await getJson(api + "show"); if (show.set.pc) await step(show); else { stop(); state = ""; } } catch (e) { state = "No sound here: " + e.message; } finally { busy = false; }
  return state;
}
export const debug = () => now && {off: Math.round((c.currentTime - now.t0) * 1000), key: now.key, state: c.state, latency: c.outputLatency, shift};
