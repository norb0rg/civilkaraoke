/**
 * Ours (Voice lab only, not part of Chimera): play along with a song.
 *
 * A song from the Pi's karaoke library (chimera/songs, the same files the Chimera tab sings) plays its backing track
 * here. The voice stays silent until a key is pressed; each press sings the syllable of the lyrics that is due at that
 * moment of the track, at the pitch of the key pressed. So starting to play 30 s in sings the words 30 s in.
 * The song's notes also feed the falling-notes guide above the keys (SongGuide.tsx).
 *
 * Between the words a press sings only a tone, an open "ah" with no words.
 * Holding a key: the words that follow are sung on the held key until it is let go. They are planned as one run, the way
 * Chimera's Sing button plans a tune (planSong), on the song's own timing: the consonants between the words fit the
 * time there is and the vowels join, instead of each word starting afresh. Pressing another key, letting go, or pausing
 * the song stops the run, and the keys are live again.
 * How the words line up: the song file has its own syllables (with their notes and beats); Chimera reads each word
 * itself (lyricsToSyllables) and its syllables are shared out over the song's. A song syllable over more than one note,
 * or more song syllables than Chimera finds in the word, holds the vowel onto the next note (a melisma, as Chimera's
 * own "-"). Every note is one entry in Sing's syllable list, so a key press only has to move Sing's cursor there.
 * Time: track second = trackStart + beat * 60 / bpm, as on the Chimera tab.
 */
import { create } from "zustand";
import { useSing, onBeforeSing, onHoldOff, onRunShown, rollRun, cutRoll, handOverLive } from "./singing.ts";
import { engine } from "../audio/AudioEngine.ts";
import { useStore } from "./store.ts";
import { lyricsToSyllables, planSong, type Syllable } from "../wasm/engine.ts";
import { g2p } from "./speech.ts";

export interface SongInfo { id: string; title: string; artist: string; tracks: string[] }
/** a note to play: track seconds, MIDI pitch, its words, and its place in Sing's syllable list */
export interface GuideNote { start: number; end: number; pitch: number; text: string; index: number; word: number }

interface SongState {
  songs: SongInfo[];
  id: string | null;
  loading: boolean;
  playing: boolean;
  error: string;
  /** the song's lowest and highest note (MIDI), for fitting it on the keys */
  low: number;
  high: number;
  volume: number;
}

const KEEP = "vis-song";
const keptSong = (() => { try { return JSON.parse(localStorage.getItem(KEEP) ?? "{}") as { id?: string; volume?: number }; } catch { return {}; } })();
const keepSong = () => { const s = useSong.getState(); localStorage.setItem(KEEP, JSON.stringify({ id: s.id, volume: s.volume })); };

export const useSong = create<SongState>(() => ({
  songs: [], id: null, loading: false, playing: false, error: "", low: 48, high: 72,
  volume: keptSong.volume ?? 0.8,
}));

/** read every frame by the guide (not React state: it changes all the time) */
export const song = { notes: [] as GuideNote[], audio: new Audio(), lead: 0 };
song.audio.preload = "auto";
song.audio.volume = useSong.getState().volume;
song.audio.onplay = () => useSong.setState({ playing: true });
song.audio.onpause = () => useSong.setState({ playing: false });
song.audio.onended = () => useSong.setState({ playing: false });

/** the track's time now, in seconds */
export const songTime = (): number => song.audio.currentTime;

/** the songs that have a backing track on the Pi */
export async function listSongs(): Promise<void> {
  try {
    const r = await (await fetch("/karaoke/api/songs")).json() as { songs: SongInfo[] };
    const songs = r.songs.filter((s) => s.tracks.includes("music"));
    useSong.setState({ songs });
    const want = songs.find((s) => s.id === keptSong.id) ?? songs[0];
    if (want && !useSong.getState().id) void loadSong(want.id);
  } catch {
    useSong.setState({ error: "Could not reach the Pi's songs" });
  }
}

interface FileSyllable { text: string; joined: boolean; start: number; end: number; notes: { start: number; len: number; pitch: number }[] }
interface FileSong { id: string; bpm: number; trackStart: number; low: number; high: number; lines: { syllables: FileSyllable[] }[] }

/** a song syllable's notes, with repeats of the same pitch joined into one long note */
function joinRepeats(notes: FileSyllable["notes"]): FileSyllable["notes"] {
  const out: FileSyllable["notes"] = [];
  for (const n of notes) {
    const last = out[out.length - 1];
    if (last && last.pitch === n.pitch && Math.abs(last.start + last.len - n.start) < 1e-6) last.len += n.len;
    else out.push({ ...n });
  }
  return out;
}

export async function loadSong(id: string): Promise<void> {
  pauseSong();
  useSong.setState({ id, loading: true, error: "" });
  keepSong();
  try {
    const [one, singer] = await Promise.all([
      fetch(`/karaoke/song/${encodeURIComponent(id)}`).then((r) => r.json() as Promise<FileSong>),
      fetch("/karaoke/api/singer").then((r) => r.json() as Promise<{ trackStart: Record<string, number> }>).catch(() => null),
    ]);
    try { await g2p.load(); } catch { /* the rules read the words without the dictionary */ }
    if (useSong.getState().id !== id) return;                  // another song was picked meanwhile
    const trackStart = singer?.trackStart?.[id] ?? one.trackStart;
    const spb = 60 / one.bpm;
    const syllables: Syllable[] = [];
    const notes: GuideNote[] = [];
    const words: string[] = [];
    const ah = lyricsToSyllables("ah", "en")[0];
    let wordNo = 0;
    const wordText = (w: FileSyllable[]) => w.map((s) => s.text.replace(/[-~]+$/, "")).join("");
    /** Chimera's syllables for each word of a line: the line read as a whole (so only its end is a phrase end, and
     *  the words run into each other as in a sentence), cut at its word ends; word by word if that doesn't line up */
    const readLine = (ws: FileSyllable[][]): Syllable[][] => {
      const all = lyricsToSyllables(ws.map(wordText).join(" "), "en").filter((s) => !s.melisma);
      const groups: Syllable[][] = [[]];
      for (const s of all) { groups[groups.length - 1].push(s); if (s.wordEnd) groups.push([]); }
      if (!groups[groups.length - 1].length) groups.pop();
      const read = groups.length === ws.length ? groups : ws.map((w) => lyricsToSyllables(wordText(w), "en").filter((s) => !s.melisma));
      return read.map((g, k) => g.map((s, j) => ({ ...s, wordEnd: j === g.length - 1, phraseEnd: k === read.length - 1 && j === g.length - 1 })));
    };
    const addWord = (w: FileSyllable[], read: Syllable[]) => {
      wordNo += 1;
      words.push(wordText(w));
      let mine = read;
      if (!mine.length) mine = [ah];
      const n = w.length, m = mine.length;
      // song syllable k -> Chimera's syllable: the first to the first, the last to the last
      const of = (k: number) => (n >= m ? Math.floor((k * m) / n) : n === 1 ? 0 : Math.round((k * (m - 1)) / (n - 1)));
      w.forEach((s, k) => {
        const own = of(k), again = k > 0 && of(k - 1) === own;
        joinRepeats(s.notes).forEach((nt, j) => {
          const base = mine[own];
          syllables.push(j === 0 && !again ? { ...base } : { ...base, text: "~", melisma: true });
          notes.push({ start: trackStart + nt.start * spb, end: trackStart + (nt.start + nt.len) * spb, pitch: nt.pitch,
                       text: j === 0 ? s.text.replace(/[-~]+$/, "") : "~", index: syllables.length - 1, word: wordNo });
        });
      });
    };
    for (const line of one.lines) {
      const ws: FileSyllable[][] = [];
      let word: FileSyllable[] = [];
      for (const s of line.syllables) {
        word.push(s);
        if (!s.joined) { ws.push(word); word = []; }
      }
      if (word.length) ws.push(word);
      const read = readLine(ws);
      ws.forEach((w, k) => addWord(w, read[k]));
      words.push("\n");
    }
    song.notes = notes.sort((a, b) => a.start - b.start);
    song.audio.src = `/karaoke/track/${encodeURIComponent(id)}/music`;
    song.audio.load();
    useStore.getState().setMode("sing");
    toneAt = syllables.length;
    syllables.push({ ...ah, text: "ah" });                 // the wordless tone for a press between the words (last in the list)
    ours = syllables;
    useSing.setState({ lyrics: words.join(" ").replace(/ \n /g, "\n").trim(), syllables, cursor: 0 });
    useSong.setState({ loading: false, low: one.low, high: one.high });
  } catch {
    useSong.setState({ loading: false, error: "Could not load the song" });
  }
}

export function playSong(): void { if (useSong.getState().id) void song.audio.play().catch(() => useSong.setState({ error: "The browser held the sound back: press Play again" })); }
export function pauseSong(): void { song.audio.pause(); }
export const toggleSong = (): void => (song.audio.paused ? playSong() : pauseSong());
export function restartSong(): void { song.audio.currentTime = 0; }
export function setSongVolume(v: number): void { song.audio.volume = v; useSong.setState({ volume: v }); keepSong(); }

/**
 * The note a key press at track time t sings: the one sounding then (or starting a moment later: a press a little
 * early counts for the next note); in a gap, the next one coming.
 */
/** the last note (its place in song.notes) starting by time t, or -1 */
function lastBy(t: number): number {
  const ns = song.notes;
  let lo = 0, hi = ns.length - 1, i = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (ns[mid].start <= t) { i = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return i;
}

export function noteAt(t: number): number {
  const ns = song.notes;
  if (!ns.length) return -1;
  const i = lastBy(t + 0.15);                              // a press a moment early counts for the next note
  return i >= 0 && t < ns[i].end + 0.1 ? i : -1;           // -1: between the words
}

/** the place in Sing's list of the wordless tone ("ah"), sung by a press between the words */
let toneAt = -1;

/** Sing's syllable list for the loaded song: one entry per note. Chimera re-reads the lyrics text into its own list
 *  at times (when its dictionary has loaded, or a demo tune starts); while a song is loaded, ours is put back. */
let ours: Syllable[] | null = null;
useSing.subscribe((s) => {
  if (ours && useSong.getState().id && s.syllables !== ours) useSing.setState({ syllables: ours });
});
// the page knows a song is loaded (vis.css: the Lyrics box then shows only its words)
useSong.subscribe((s) => document.documentElement.classList.toggle("lab-song", !!s.id && !s.loading && !s.error));

/** the note (place in song.notes) the voice sang last */
let lastSung = -1;

// each key press in Sing: the cursor goes to the words due now (only while a song is loaded)
onBeforeSing(() => {
  if (!song.notes.length || !useSong.getState().id) return false;
  clearTimeout(letGo);
  stopRun();                                                               // a held run stops: the keys are live again
  const i = noteAt(songTime());
  if (i < 0) {
    // between the words: a tone, no words; held on, the next words start on it when they come
    if (toneAt < 0) return false;
    lastSung = lastBy(songTime());
    useSing.setState({ cursor: toneAt });
    return false;
  }
  // a key pressed while the words due are the ones just sung (another key, a wrong key put right): not again
  const same = i === lastSung && songTime() < song.notes[i].end;
  lastSung = i;
  useSing.setState({ cursor: song.notes[i].index });
  return same;
});

// ---------------------------------------------------------------- a held key: the words that follow, planned as a run
const AHEAD = 0.35;        // s: a run is planned and sent this long before its first word (room for its consonants)
const HANDOVER = 0.12;     // s before that word: the live note ends, the run's consonants begin
const BREAK = 3.0;         // s: a pause in the song longer than this ends a run (shorter ones are held through)
const MAX_RUN = 32;        // notes in one run at most; the next run follows on

/** the run being sung: its notes (places in song.notes), and where it ends (track seconds) */
let run = null as { from: number; to: number; end: number } | null;
let handover: ReturnType<typeof setTimeout> | undefined;

/** stop the run (everything the voice has planned goes: only done when the keys take over, or all goes quiet) */
function stopRun(): void {
  clearTimeout(handover);
  if (!run) return;
  run = null;
  engine.stopSpeech();                                                     // this clears the live note too
  cutRoll();
  handOverLive();
}

/** Sing's syllable for note q, as the first of a run: a held-on vowel ("~") becomes its word's vowel, without onset */
function runSyllable(q: number, first: boolean): Syllable {
  const syls = ours ?? [];
  const s = syls[song.notes[q].index];
  if (!first || !s.melisma) return s;
  for (let k = song.notes[q].index - 1; k >= 0; k--) if (!syls[k].melisma) return { ...syls[k], onset: [] };
  return { ...s, melisma: false };
}

function startRun(j: number, midi: number, t: number): void {
  const ns = song.notes;
  const qs = [j];
  while (qs.length < MAX_RUN && qs[qs.length - 1] + 1 < ns.length && ns[qs[qs.length - 1] + 1].start - ns[qs[qs.length - 1]].end <= BREAK)
    qs.push(qs[qs.length - 1] + 1);
  const last = qs[qs.length - 1], after = ns[last + 1];
  // each note lasts until the next one (short pauses held through); the last until the run after it, if it follows on
  const ends = qs.map((q, k) => (k + 1 < qs.length ? ns[qs[k + 1]].start : after && after.start - ns[q].end <= BREAK ? after.start : ns[q].end));
  const notes = qs.map((q, k) => ({ midi, beats: Math.max(0.05, ends[k] - ns[q].start), syl: runSyllable(q, k === 0) }));
  const t0 = Math.max(0.02, ns[j].start - t);
  const plan = planSong(notes, { body: useStore.getState().body, bpm: 60, t0, vibrato: useSing.getState().vibrato });
  engine.schedule({ gestures: plan.gestures, segments: plan.segments, end: plan.end }, false);
  run = { from: j, to: last, end: ends[ends.length - 1] };
  rollRun(qs.map((q, k) => ({ midi, from: ns[q].start - t, to: ends[k] - t, text: notes[k].syl.text })));
  clearTimeout(handover);
  handover = setTimeout(handOverLive, Math.max(0, t0 - HANDOVER) * 1000);
}

/** s left of the song note being sung now (0: none, or it has ended) */
function noteLeft(): number {
  if (lastSung < 0 || song.audio.paused) return 0;
  const left = song.notes[lastSung].end - songTime();
  return left > 0.03 ? left : 0;
}
let letGo: ReturnType<typeof setTimeout> | undefined;

// what the run sings now, at the mouth and over the face (a held-on vowel shows its word's syllable)
onRunShown(() => {
  if (!run || !ours) return null;
  const t = songTime(), q = Math.min(run.to, lastBy(t));
  if (q < run.from || t >= run.end) return null;
  let k = song.notes[q].index;
  while (k > 0 && ours[k].melisma) k--;
  return { key: `run:${k}`, text: ours[k].text };
});

// all keys let go: the run stops once the note sung now has ended (subscribed once all modules are loaded: store.ts and
// this file import in a loop)
setTimeout(() => useStore.subscribe((s, before) => {
  if (s.heldNotes.length || !before.heldNotes.length) return;
  clearTimeout(letGo);
  if (run) letGo = setTimeout(() => { if (!useStore.getState().heldNotes.length) stopRun(); }, noteLeft() * 1000);
}), 0);

// a live note let go: it is held until the song's note ends
onHoldOff(() => (useSong.getState().id ? Math.round(noteLeft() * 1000) : 0));

// a key held down: the words that follow are planned as a run on that key (the newest key held)
(function follow() {
  requestAnimationFrame(follow);
  if (!song.notes.length) return;
  if (song.audio.paused) { stopRun(); return; }
  const held = useStore.getState().heldNotes;
  if (!held.length) return;
  const t = songTime();
  if (run) {
    lastSung = Math.max(lastSung, Math.min(run.to, lastBy(t)));            // where the run has got to
    const next = song.notes[lastSung].index + 1;                            // the Lyrics box follows it
    if (useSing.getState().cursor !== next) useSing.setState({ cursor: next });
    if (t < run.end - AHEAD) return;
    lastSung = Math.max(lastSung, run.to);                                  // it is ending: the next run follows on
    run = null;
  }
  const j = lastSung + 1;
  if (j >= song.notes.length || song.notes[j].start - t > AHEAD || t >= song.notes[j].end) return;
  startRun(j, held[held.length - 1], t);
})();
