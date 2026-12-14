// The stage: shows the song in the chosen style. It only follows the player on the Pi; the buttons are on the karaoke page.
// In the address: ?style=poster keeps one style, whatever is chosen on the karaoke page.
import {Clock, prepare, sceneAt, stamp} from "./core.js";
import ash from "./styles/ash.js";
import poster from "./styles/poster.js";
import mirrors from "./styles/mirrors.js";

const STYLES = {ash, poster, mirrors};
const host = document.getElementById("stage"), say = document.getElementById("say");
const fixed = new URLSearchParams(location.search).get("style");
const clock = new Clock();
let song = null, loading = null, show = null, shown = "", last = 0, broken = "";

async function ask() {
  const sent = stamp();
  try {
    const r = await fetch("/karaoke/api/state"), got = stamp();
    clock.take(await r.json(), sent, got);
    if (!broken) say.textContent = "";
  } catch { if (!clock.state) say.textContent = "no connection to the Pi"; }
}
addEventListener("message", e => {                 // the karaoke page around this one: no need to wait for the next question
  if (e.origin === location.origin && e.data?.karaoke) { clock.offset = e.data.offset; clock.take(e.data.karaoke); }
});

async function getSong(id) {
  loading = id;
  try { const s = prepare(await (await fetch(`/karaoke/song/${id}`)).json()); if (loading === id) song = s; }
  catch { loading = null; }
}

function size() {                                  // sharp, but never more than full HD to draw
  const w = innerWidth, h = innerHeight, k = Math.min(devicePixelRatio || 1, 1920 / w, 1200 / h);
  return {w: Math.max(2, Math.round(w * k)), h: Math.max(2, Math.round(h * k))};
}

function frame(ms) {
  requestAnimationFrame(frame);
  const state = clock.state;
  if (!state) return;
  if (state.song && song?.id !== state.song && loading !== state.song) getSong(state.song);
  if (!song || song.id !== state.song) return;
  const style = STYLES[fixed] ? fixed : state.style, key = style + "|" + song.id;
  const dt = Math.min(.1, (ms - last) / 1000); last = ms;
  try {
    if (key !== shown) {
      shown = key; broken = "";
      show?.stop?.(); host.textContent = "";
      show = null;
      show = STYLES[style](host, song);
    }
    if (!show) return;
    const beat = clock.beat();
    show.draw({b: beat, dt, t: ms / 1000, scene: sceneAt(song, beat), status: state.status, spb: 60 / state.bpm, ...size()});
  } catch (e) {
    show = null; broken = String(e.message || e); console.error(e);
    say.textContent = "This style can't be shown here: " + broken;
  }
}

document.addEventListener("fullscreenchange", () => document.body.classList.toggle("full", !!document.fullscreenElement));
document.addEventListener("dblclick", () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());
await Promise.all(["100px Gloock", "100px Dela", "800 100px Syne"].map(f => document.fonts.load(f, "Aåäö")));
ask(); setInterval(ask, 500);
requestAnimationFrame(frame);
