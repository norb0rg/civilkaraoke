/**
 * Ours, added to Chimera's app for the dashboard's Voice tab (not part of Chimera): the APC Key 25 mk2.
 *
 * The APC has two MIDI ports, both on channel 1: "keys" (the 25 keys, and Sustain as control 64) and "control"
 * (the 40 pads = notes 0-39, the buttons = notes 64-98, the 8 knobs = controls 48-55). Plugged into the Pi, the
 * dashboard passes both on at /karaoke/api/midi, each message tagged with its port (chimera/apc.py). Plugged into
 * this computer, midi.ts hands the control port's messages here (see controlPort).
 *
 * Keys play the voice as Chimera's own keys do. Knobs 1-8 turn the Sing page's dials, in its order (Vibrato, Rate,
 * Breathy, Ring, Tempo, Key, Bright) and then Volume; they are endless, sending steps (1..63 one way, 127..65 the
 * other). Bottom row of pads: 1 Sing/Stop, 2 lyrics from the start, 6-8 Male/Female/Child. Voice lab: Play plays or pauses
 * the song (song.ts), Stop All takes it back to the start.
 */
import { create } from "zustand";
import { useStore } from "./store.ts";
import { useSing } from "./singing.ts";
import { PRESETS } from "./body.ts";
import { restartSong, toggleSong } from "./song.ts";

export interface Dial { name: string; min: number; max: number; step?: number; get: () => number; set: (v: number) => void }

const src = () => useStore.getState().source;
export const DIALS: Dial[] = [
  { name: "Vibrato", min: 0, max: 80, step: 1, get: () => useSing.getState().vibrato, set: (v) => useSing.getState().setVibrato(Math.round(v)) },
  { name: "Rate", min: 3.5, max: 7.5, get: () => src().vibratoRate, set: (v) => useStore.getState().setSource({ vibratoRate: v }) },
  { name: "Breathy", min: 0, max: 1, get: () => src().breathiness, set: (v) => useStore.getState().setSource({ breathiness: v }) },
  { name: "Ring", min: 0, max: 1, get: () => useStore.getState().artic.epilarynx, set: (v) => useStore.getState().setArtic({ epilarynx: v }) },
  { name: "Tempo", min: 0.5, max: 1.5, step: 0.05, get: () => useSing.getState().tempo, set: (v) => useSing.getState().setTempo(Math.round(v * 20) / 20) },
  { name: "Key", min: -12, max: 12, step: 1, get: () => useSing.getState().key, set: (v) => useSing.getState().setKey(Math.round(v)) },
  { name: "Bright", min: 0, max: 1, get: () => src().brightness, set: (v) => useStore.getState().setSource({ brightness: v }) },
  { name: "Volume", min: 0, max: 1, get: () => useStore.getState().volume, set: (v) => useStore.getState().setVolume(v) },
];
export const PADS: [number, string][] = [[1, "Sing / Stop"], [2, "Lyrics from the start"], [6, "Male"], [7, "Female"], [8, "Child"]];

/** what the menu shows: where the APC is, and the knob turned last */
export const useVis = create<{ pi: string; here: string; turned: number | null }>(() => ({ pi: "Pi: looking…", here: "", turned: null }));

const TICKS = 64;                                  // APC steps from one end of a dial to the other
const kept = new Map<number, { pos: number; v: number }>();
let glow: ReturnType<typeof setTimeout> | undefined;

/** APC knob n (control 47 + n) moves dial n by its steps */
export function knob(control: number, value: number): void {
  const n = control - 48, d = DIALS[n];
  if (!d) return;
  const steps = value < 64 ? value : value - 128;
  const span = d.max - d.min, now = d.get();
  // a dial with a grain (Key, Tempo, Vibrato) keeps its in-between position, so slow turns still add up
  const last = kept.get(n);
  let pos = last && Math.abs(last.v - now) < 1e-9 ? last.pos : (now - d.min) / span;
  pos = Math.min(1, Math.max(0, pos + steps * Math.max(1 / TICKS, d.step ? d.step / span / 2 : 0)));
  d.set(d.min + pos * span);
  kept.set(n, { pos, v: d.get() });
  useVis.setState({ turned: n });
  clearTimeout(glow);
  glow = setTimeout(() => useVis.setState({ turned: null }), 600);
}

/** a pad on the control port */
export function pad(note: number): void {
  if (note === 0) (document.querySelector(".right-sing .act-primary") as HTMLButtonElement | null)?.click();
  else if (note === 1) useSing.getState().setCursor(0);
  else if (note >= 5 && note <= 7) useStore.getState().setBody(PRESETS[(["male", "female", "child"] as const)[note - 5]]);
  else if (note === 91) toggleSong();                     // the Play button
  else if (note === 81) restartSong();                    // Stop All

}

/** the APC's control port on this computer, by its name (Linux "Control", Windows "Port 2" or "MIDIIN2") */
export const controlPort = (name: string): boolean => /control|port 2|midiin2/i.test(name);

/** a message from the control port: pads and knobs, never notes to sing */
export function control(d: Uint8Array | number[]): void {
  const kind = d[0] & 0xf0;
  if (kind === 0x90 && d[2] > 0 && (d[1] < 40 || d[1] === 81 || d[1] === 91)) pad(d[1]);
  else if (kind === 0xb0) knob(d[1], d[2]);
}

// ---------------------------------------------------------------- the APC on the Pi
const held = new Set<number>();
function fromPi(e: { type: string; port?: string; note?: number; velocity?: number; control?: number; value?: number; device?: string | null }): void {
  if (e.type === "status") {
    useVis.setState({ pi: e.device ? `${e.device} on the Pi` : "Nothing plugged into the Pi" });
    return;
  }
  const isControl = e.port ? e.port === "control" : false;
  if (isControl) {
    if (e.type === "on") pad(e.note!);
    else if (e.type === "cc") knob(e.control!, e.value!);
    return;
  }
  const s = useStore.getState();
  if (e.type === "on" && !held.has(e.note!)) { held.add(e.note!); s.noteOn(e.note!, e.velocity); }   // starts the sound if need be
  else if (e.type === "off" && held.delete(e.note!)) s.noteOff(e.note!);
}

export function listenToPi(): void {
  const es = new EventSource("/karaoke/api/midi");
  es.onmessage = (m) => fromPi(JSON.parse(m.data));
  es.onerror = () => useVis.setState({ pi: "Pi: reconnecting…" });
}
