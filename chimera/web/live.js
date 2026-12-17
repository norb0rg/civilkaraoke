// The Live view of the Chimera tab: Chimera's engine (vendor/chimera-vocal-synth, MIT, converted by viewer/build.sh) runs in
// this browser and makes the voice as you play, so the sound comes from this computer.
// Played by: the APC Key 25 on the Pi (its keys come over /karaoke/api/midi), a MIDI keyboard plugged into this computer
// (Web MIDI), or the computer keyboard (A W S E D F T G Y H U J K = one octave from C, Z/X = octave down/up).
// Modes: Sing (each key sings the next syllable of the words, at its pitch), Ah (each key an open vowel), Speak (the words spoken).
// The APC's knobs: 1 volume, 2 vibrato, 3 breathiness, 4 tension (bright/dark), 5 roughness, 6 pitch glide, 7 fry, 8 transpose.
// The browser only starts the engine on a secure page: see ~/Documents/Markdown/CHIMERA-APP.md for the Edge/Chrome flag.
import { head } from "/karaoke/chimera-view.js";

const KEEP = "chimera-live", OWN_WORDS = "Lights go low and the room starts to hum, every key a little voice, here we come.";
const KEYS = "awsedftgyhujk", BASE = 60;              // computer keyboard: C4 upwards
const KNOBS = {                                         // APC knob (control change) -> what it changes
  48: {name: "Volume", apply: (e, v) => e.setVolume(v / 127)},
  49: {name: "Vibrato", apply: (e, v, s) => s.setVibrato(Math.round(v / 127 * 100))},
  50: {name: "Breath", apply: (e, v) => e.setSource({breathiness: v / 127})},
  51: {name: "Tension", apply: (e, v) => e.setSource({tension: v / 127})},
  52: {name: "Roughness", apply: (e, v) => e.setSource({roughness: v / 127})},
  53: {name: "Glide", apply: (e, v) => e.setSource({glide: v / 127})},
  54: {name: "Fry", apply: (e, v) => e.setSource({fry: v / 127})},
  55: {name: "Transpose", apply: (e, v, s, live) => { live.shift = Math.round((v - 64) / 64 * 12); }},
};

export async function live(ui) {
  // ui: {canvas, status, start, mode (radio group), words (textarea), speak (button), sources (element), knobs (element), voice()}
  const kept = JSON.parse(localStorage.getItem(KEEP) || "{}"), save = () => localStorage.setItem(KEEP, JSON.stringify(kept));
  kept.mode ??= "sing"; kept.words ??= OWN_WORDS;
  const say = (text, bad) => { ui.status.textContent = text; ui.status.className = bad ? "bad" : ""; };
  const st = {shift: 0, octave: 0, held: new Map(), engine: null, sing: null, speech: null, body: null, ready: false};

  // Chimera's own modules; the engine is loaded by chimera-view.js (imported above) before these read it
  const [{engine}, sing, speech, {PRESETS}] = await Promise.all([import("/karaoke/chimera/audio/AudioEngine.js"),
    import("/karaoke/chimera/ui/singing.js"), import("/karaoke/chimera/ui/speech.js"), import("/karaoke/chimera/ui/body.js")]);
  st.engine = engine; st.sing = sing; st.speech = speech;
  const body = () => PRESETS[ui.voice()] || PRESETS.male;
  sing.useSing.getState().setLyrics(kept.words); sing.ensureDictionary();

  // the head follows the engine as it plays
  const liveTele = {message: () => engine.latest, indexAt: () => 0};
  head(ui.canvas, () => ({voice: ui.voice(), ring: false, tele: engine.latest ? liveTele : null, t: engine.latest ? 0 : null,
                          syllable: kept.mode === "speak" ? speech.spokenWordNow() : sing.sungNow()}), true);
  (function tick() { requestAnimationFrame(tick); if (st.ready) sing.tickSinging(); })();

  async function start() {
    if (!window.isSecureContext) {
      say("The browser blocks live sound on this address. Set the Edge/Chrome flag 'unsafely-treat-insecure-origin-as-secure' " +
          `to ${location.origin} (see Documents/Markdown/CHIMERA-APP.md), restart the browser, then press Start again.`, true);
      return false;
    }
    try {
      say("Starting the voice…"); await engine.start(); engine.setBody(body()); st.body = ui.voice(); st.ready = true;
      ui.start.textContent = "Sound on"; ui.start.disabled = true; say("Play the keys. Sound from this computer."); return true;
    } catch (e) { say("The sound could not start: " + e.message, true); return false; }
  }
  ui.start.onclick = start;

  function voiceChanged() { if (st.ready && st.body !== ui.voice()) { engine.setBody(body()); st.body = ui.voice(); } }
  const pitch = n => Math.max(0, Math.min(127, n + st.shift + 12 * st.octave));
  async function noteOn(note, velocity = 100) {
    if (!st.ready && !(await start())) return;
    voiceChanged();
    const p = pitch(note); st.held.set(note, p);
    if (kept.mode === "speak") return;
    if (kept.mode === "ah") { const s = sing.useSing.getState(); if (s.lyrics) { kept.ahWords = s.lyrics; s.setLyrics(""); } }
    sing.singNoteOn(p, velocity / 127, body());
  }
  function noteOff(note) {
    const p = st.held.get(note); if (p === undefined) return; st.held.delete(note);
    if (kept.mode !== "speak") sing.singNoteOff(p, body());
  }
  function knob(control, value) {
    const k = KNOBS[control]; if (!k || !st.ready) return;
    k.apply(engine, value, sing.useSing.getState(), st);
    ui.knobs.textContent = `${k.name}: ${control === 55 ? (st.shift > 0 ? "+" : "") + st.shift : Math.round(value / 127 * 100) + "%"}`;
  }
  function midi(e) {
    // the APC sends keys on its "keys" port and pads (0-39), buttons (64-98) and knobs on its "control" port; both on channel 1
    const control = e.port ? e.port === "control" : e.note < 40;
    if (e.type === "on") {
      if (control) return e.note < 40 ? pad(e.note) : undefined;
      noteOn(e.note, e.velocity);
    } else if (e.type === "off") { if (!control) noteOff(e.note); }
    else if (e.type === "cc") knob(e.control, e.value);
  }
  // pads: the bottom row (0-2) picks the mode, 5-7 the voice through the page; the rest is free for later
  function pad(n) {
    if (n <= 2) setMode(["sing", "ah", "speak"][n]);
    if (n >= 5 && n <= 7) ui.pickVoice?.(["male", "female", "child"][n - 5]);
    if (n === 3 && kept.mode === "speak") speakNow();
  }

  // modes and words
  function setMode(m) {
    kept.mode = m; save();
    for (const b of ui.mode.children) b.setAttribute("aria-checked", b.dataset.v === m);
    ui.speak.hidden = m !== "speak";
    if (m !== "ah" && kept.ahWords !== undefined) { sing.useSing.getState().setLyrics(kept.words); delete kept.ahWords; }
    if (m === "ah") sing.useSing.getState().setLyrics("");
  }
  for (const b of ui.mode.children) b.onclick = () => setMode(b.dataset.v);
  ui.words.value = kept.words;
  ui.words.oninput = () => { kept.words = ui.words.value; save(); if (kept.mode !== "ah") { sing.useSing.getState().setLyrics(kept.words); sing.useSing.getState().setCursor(0); } };
  async function speakNow() {
    if (!st.ready && !(await start())) return;
    voiceChanged();
    await speech.speakText(kept.words, {ipa: false, lang: "en", body: body(), rate: 1, f0: 0}).catch(e => say(e.message, true));
  }
  ui.speak.onclick = speakNow;
  setMode(kept.mode);

  // where the keys come from
  const sources = {pi: "APC on the Pi: looking…", here: "", keys: "Computer keyboard: A–K, Z/X octave"};
  const showSources = () => { ui.sources.textContent = Object.values(sources).filter(Boolean).join(" · "); };
  (function listen() {
    const es = new EventSource("/karaoke/api/midi");
    es.onmessage = m => { const e = JSON.parse(m.data); if (e.type === "status") { sources.pi = e.device ? `${e.device} on the Pi` : "Nothing plugged into the Pi"; showSources(); } else midi(e); };
    es.onerror = () => { sources.pi = "Pi keyboard: reconnecting…"; showSources(); };
  })();
  if (navigator.requestMIDIAccess) navigator.requestMIDIAccess({sysex: false}).then(a => {
    const attach = () => {
      const names = [];
      for (const input of a.inputs.values()) { input.onmidimessage = m => { const [s, d1, d2] = m.data, k = s & 0xF0, ch = (s & 15) + 1; if (k === 0xB0) input.knobs = true;
        const port = /control|port 2|midiin2/i.test(input.name) || input.knobs ? "control" : /keys/i.test(input.name) ? "keys" : undefined;
        midi(k === 0x90 && d2 > 0 ? {type: "on", note: d1, velocity: d2, channel: ch, port} : k === 0x80 || k === 0x90 ? {type: "off", note: d1, channel: ch, port} : k === 0xB0 ? {type: "cc", control: d1, value: d2, channel: ch} : {}); };
        names.push(input.name); }
      sources.here = names.length ? `On this computer: ${names.join(", ")}` : ""; showSources();
    };
    a.onstatechange = attach; attach();
  }).catch(() => { sources.here = "MIDI on this computer: blocked by the browser"; showSources(); });
  showSources();

  // the computer keyboard (not while typing words)
  const down = new Set();
  addEventListener("keydown", e => {
    if (!ui.active() || e.repeat || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase(), i = KEYS.indexOf(k);
    if (k === "z") { st.octave = Math.max(-2, st.octave - 1); return; }
    if (k === "x") { st.octave = Math.min(2, st.octave + 1); return; }
    if (i >= 0 && !down.has(k)) { down.add(k); noteOn(BASE + i); e.preventDefault(); }
  });
  addEventListener("keyup", e => { const k = e.key.toLowerCase(), i = KEYS.indexOf(k); if (i >= 0 && down.delete(k)) noteOff(BASE + i); });

  say(window.isSecureContext ? "Press Start, or just play: the first key starts the voice." : "Live sound needs the browser flag first (see Start).");
  return {voiceChanged, stop: () => { for (const n of [...st.held.keys()]) noteOff(n); sing.stopSinging(); speech.stopSpeaking(); }};
}
