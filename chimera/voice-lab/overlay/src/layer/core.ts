/**
 * Ours: the Chimera box's Live option, inside the Singer page on the Pi (see live.ts). Everything that sings is the Voice
 * lab's own code, unchanged: the song and its backing track (ui/song.ts), a key press singing the words due at that
 * moment of the track, a held key singing the words that follow (the lab's edits to singing.ts), and the APC Key 25 on
 * the Pi with its knobs and pads (ui/vis.ts). The voice is made here, on the Pi, as you play.
 *
 * Added for the projector: the 25 keys and the song's notes falling onto them, drawn on a canvas of the Singer page,
 * as the Voice lab's keys and falling-notes guide (Keys.tsx, SongGuide.tsx) do. The picture reaches the projector
 * later than the sound is heard, so the falling notes (and the lyrics, in singer.html) are drawn that much ahead:
 * a note lands on its key when its moment of the backing track is heard. Keys pressed light up late by the same time.
 *
 * Sound: made and played where this runs, at once (not held back for the picture: it is played live). Two places use it:
 * the Singer page on the Pi (Sound from: Pi), or the Visuals page on the PC (Sound from: This computer); then the Pi's page
 * only draws, with the track's time from the PC (follow) and the keys from the APC (watchKeys).
 */
import { useStore } from "../ui/store.ts";
import { sungNow, tickSinging } from "../ui/singing.ts";
import { song, useSong, loadSong, playSong, pauseSong, restartSong, setSongVolume, songTime } from "../ui/song.ts";
import { listenToPi, useVis } from "../ui/vis.ts";
import { songShift } from "../ui/components/SongGuide.tsx";
import { engine } from "../audio/AudioEngine.ts";
import { PRESETS, nearestBody } from "../ui/body.ts";

export type Voice = "male" | "female" | "child";

const BASES: Record<Voice, number> = { male: 48, female: 57, child: 60 };   // the keys' lowest note per voice, as Keys.tsx
const LOOK = 3;            // seconds of song above the keys, as SongGuide.tsx
const HOLD_GAP = 0.3;      // s: notes on the same key closer than this are one held bar, as SongGuide.tsx
const GREEN = "#5be381", AMBER = "#ffb340", LANE = "#1f5f8c", LABEL = "#a9dcf8";   // the Voice lab's colours

let begun: Promise<void> | null = null;
/** start the voice and listen to the APC on the Pi (once) */
export function begin(): Promise<void> {
  begun ??= (async () => {
    listenToPi();
    await useStore.getState().start();
    (function tick() { requestAnimationFrame(tick); tickSinging(); })();
  })();
  return begun;
}

/** load a song (its notes, words and backing track); nothing happens if it is loaded already */
export async function setSong(id: string): Promise<void> {
  if (useSong.getState().id === id && !useSong.getState().error) return;
  await loadSong(id);
}

export function setVoice(v: Voice): void {
  const s = useStore.getState();
  if (nearestBody(s.body) !== v) { s.setBody(PRESETS[v]); followed = null; }
}

/** voice and backing track volume (1 = as the lab's own 100 %); music null = no backing track */
export function setLevels(voice: number, music: number | null): void {
  useStore.getState().setVolume(Math.max(0, Math.min(1.5, voice)) * 0.8);
  setSongVolume(music === null ? 0 : Math.max(0, Math.min(1, music)));
}

export function play(fromStart: boolean): void {
  if (fromStart) restartSong();
  playSong();
}
export function pause(): void { pauseSong(); }
export function stop(): void { pauseSong(); restartSong(); }
export const playing = (): boolean => !song.audio.paused;
/** the backing track has played to its end */
export const ended = (): boolean => song.audio.ended;
/** the backing track's time now, in seconds (its own seconds, not from bar 1) */
export const time = (): number => (clock ? clock() : songTime());
/** the browser lets the voice sound (it needs a click on the page first) */
export const running = (): boolean => engine.running;
export const songId = (): string | null => useSong.getState().id;

/** Live is switched off: the song stops and the voice sleeps (the APC's keys make no sound) */
export function sleep(): void {
  stop();
  void engine.ctx?.suspend();
}
/** Live is switched on (again) */
export async function wake(): Promise<void> {
  await begin();
  await engine.start();
}

/** a line for the dashboard: what is wrong, or where the keys come from */
export function status(): { text: string; bad: boolean } {
  const s = useSong.getState();
  if (s.error) return { text: s.error, bad: true };
  if (engine.error) return { text: engine.error, bad: true };
  if (engine.overloaded) return { text: "The Pi can't keep up: the voice breaks up", bad: true };
  if (s.loading) return { text: "Loading the song…", bad: false };
  if (!useStore.getState().started) return { text: "Starting the voice…", bad: false };
  return { text: `Live · ${useVis.getState().pi}${engine.light ? " · lighter sound (32 kHz)" : ""}`, bad: false };
}

/** for the head: the engine's latest movements, and the syllable sung now */
const liveTele = { message: () => engine.latest, indexAt: () => 0 };
export const tele = () => (engine.latest ? liveTele : null);
export function syllable(): { key: unknown; text: string } | null {
  const s = sungNow();
  return s && { key: s.key, text: s.text.replace(/[^\p{L}\p{N}'’]/gu, "") };
}

// ---------------------------------------------------------------- drawing only (the voice is made on another computer)
/** the track's time comes from elsewhere (the Visuals page on the PC that makes the voice); null: this page's own */
let clock: (() => number) | null = null, held: () => number[] = () => [];
/** get: the track's time; keys: the keys held on the PC (an APC plugged into the PC), as it reports them */
export function follow(get: (() => number) | null, keys: () => number[] = () => []): void { clock = get; held = keys; }

/** the APC's keys held on the Pi, seen without singing them (for the keys drawn when the PC makes the voice) */
const seen = new Set<number>();
let watching: EventSource | null = null;
export function watchKeys(on: boolean): void {
  if (!on) { watching?.close(); watching = null; seen.clear(); return; }
  if (watching) return;
  watching = new EventSource("/karaoke/api/midi");
  watching.onmessage = (m) => {
    const e = JSON.parse(m.data) as { type: string; port?: string; note?: number };
    if (e.port === "control" || e.note === undefined) return;
    if (e.type === "on") seen.add(e.note); else if (e.type === "off") seen.delete(e.note);
  };
}
const heldNow = (): number[] => (clock ? [...new Set([...seen, ...held()])] : useStore.getState().heldNotes);

/** for the Pi's head: how the voice moves now (the engine's latest telemetry, as plain numbers) and the syllable sung; null when silent */
export function teleFrame(): unknown {
  const m = engine.latest;
  if (!m) return null;
  const t: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(m.t)) {
    if (k === "glottalFlow" || k === "glottalArea") continue;      // the waveform scope: not drawn on the Pi
    t[k] = v instanceof Float32Array ? Array.from(v, (x) => Math.round(x * 1e4) / 1e4) : v;
  }
  const syl = syllable();
  return { msg: { ...m, t }, syl: syl && { key: keyId(syl.key), text: syl.text } };
}
/** a syllable's key as a plain id that stays the same while it is sung (the key itself is an object) */
const ids = new WeakMap<object, number>();
let lastId = 0;
function keyId(k: unknown): string {
  if (typeof k !== "object" || k === null) return String(k);
  if (!ids.has(k)) ids.set(k, ++lastId);
  return "k" + ids.get(k);
}

/** a MIDI keyboard plugged into this computer (Chimera's own Web MIDI, as in the Voice lab); only on the PC's page */
export function computerKeys(): void { useStore.getState().setMidi(true); }
/** the keys held now (both the Pi's APC and this computer's), for the Pi to draw */
export const heldKeys = (): number[] => useStore.getState().heldNotes;

// ---------------------------------------------------------------- the keys and the falling notes
/** the keys shown follow a key pressed outside them by whole octaves, lined up on C (as the lab's edit to Keys.tsx) */
let followed: number | null = null;
function keysBase(): number {
  const held = heldNow();
  const base = followed ?? BASES[nearestBody(useStore.getState().body) as Voice];
  if (!held.length) return base;
  const low = Math.min(...held), high = Math.max(...held);
  if (low >= base && high <= base + 24) return base;
  followed = low < base ? 12 * Math.floor(low / 12) : 12 * Math.ceil((high - 24) / 12);
  return followed;
}

const isBlack = (m: number) => [1, 3, 6, 8, 10].includes(((m % 12) + 12) % 12);

/**
 * Draw the keys at the bottom of the canvas and the song's notes falling onto them. ahead: seconds the picture is drawn
 * ahead of the sound (the time it needs to reach the projector).
 */
export function drawKeys(c: HTMLCanvasElement, ahead: number): void {
  const box = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  if (c.width !== Math.round(box.width * dpr) || c.height !== Math.round(box.height * dpr)) {
    c.width = Math.round(box.width * dpr);
    c.height = Math.round(box.height * dpr);
  }
  const g = c.getContext("2d")!, W = box.width, H = box.height;
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  if (!W || !H) return;
  const base = keysBase(), held = heldNow();
  const keyH = Math.round(H * 0.3), guideH = H - keyH;
  const notes = Array.from({ length: 25 }, (_, i) => base + i), whites = notes.filter((m) => !isBlack(m));
  const ww = W / whites.length, bw = ww * 0.62;
  const keys = new Map<number, { x: number; w: number; black: boolean }>();
  whites.forEach((m, i) => keys.set(m, { x: i * ww, w: ww, black: false }));
  notes.forEach((m) => { if (isBlack(m)) { const left = keys.get(m - 1)!; keys.set(m, { x: left.x + ww - bw / 2, w: bw, black: true }); } });

  // the guide: a faint lane at each C, the notes falling (as SongGuide.tsx)
  g.strokeStyle = LANE;
  g.globalAlpha = 0.7;
  g.lineWidth = 1;
  for (const [m, k] of keys) if (m % 12 === 0) { g.beginPath(); g.moveTo(Math.round(k.x) + 0.5, 0); g.lineTo(Math.round(k.x) + 0.5, guideH); g.stroke(); }
  g.globalAlpha = 1;
  const s = useSong.getState();
  if (s.id && !s.loading) {
    const shift = songShift(base, s.low, s.high), now = time() + ahead, pps = guideH / LOOK;
    g.font = `600 ${Math.round(Math.max(13, H * 0.055))}px system-ui, sans-serif`;
    g.textBaseline = "bottom";
    const ns = song.notes;
    for (let j = 0; j < ns.length; j++) {
      const n = ns[j];
      if (n.end < now - 0.05) continue;
      if (n.start > now + LOOK) break;
      const k = keys.get(n.pitch + shift);
      if (!k) continue;
      const next = ns[j + 1];
      const end = next && next.pitch === n.pitch && next.start - n.end < HOLD_GAP ? next.start : n.end;
      const bottom = guideH - (n.start - now) * pps, top = guideH - (end - now) * pps;
      const y0 = Math.max(0, top), y1 = Math.min(guideH, bottom);
      if (y1 <= y0) continue;
      const sounding = n.start <= now && now < end, inset = k.black ? 0 : 3;
      g.fillStyle = sounding ? AMBER : GREEN;
      g.globalAlpha = sounding ? 1 : k.black ? 0.8 : 0.65;
      g.shadowColor = sounding ? AMBER : "transparent";
      g.shadowBlur = sounding ? 14 : 0;
      g.fillRect(k.x + inset, y0, k.w - 2 * inset, y1 - y0);
      g.shadowBlur = 0;
      g.globalAlpha = 1;
      if (n.text !== "~" && bottom > 16 && bottom < guideH + 2) {
        g.fillStyle = LABEL;
        g.shadowColor = "#000";
        g.shadowBlur = 4;
        g.fillText(n.text, k.x + k.w + 4, Math.min(bottom, guideH) - 2);
        g.shadowBlur = 0;
      }
    }
  }

  // the keys: white, then black on top; held keys lit
  const y = guideH, r = Math.min(6, ww * 0.08);
  for (const m of whites) {
    const k = keys.get(m)!, down = held.includes(m);
    g.fillStyle = down ? AMBER : "#e9edf0";
    g.globalAlpha = down ? 1 : 0.9;
    g.beginPath(); g.roundRect(k.x + 1.5, y, k.w - 3, keyH - 2, [0, 0, r, r]); g.fill();
    g.globalAlpha = 1;
    if (m % 12 === 0) {
      g.fillStyle = "#33414d";
      g.font = `600 ${Math.round(Math.max(11, keyH * 0.16))}px system-ui, sans-serif`;
      g.textAlign = "center";
      g.textBaseline = "bottom";
      g.fillText(`C${m / 12 - 1}`, k.x + k.w / 2, y + keyH - 8);
      g.textAlign = "start";
    }
  }
  for (const m of notes) {
    if (!isBlack(m)) continue;
    const k = keys.get(m)!, down = held.includes(m);
    g.fillStyle = down ? AMBER : "#10161b";
    g.beginPath(); g.roundRect(k.x, y, k.w, keyH * 0.62, [0, 0, r * 0.7, r * 0.7]); g.fill();
    if (!down) { g.strokeStyle = "#ffffff30"; g.lineWidth = 1; g.stroke(); }
  }
}
