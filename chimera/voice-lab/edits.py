"""Our few changes to Chimera's own files, applied to the build copy by build.sh (the copy in vendor/ stays unchanged).
Each replacement must match exactly once, so a new Chimera version that moved things fails loudly here."""
import sys
from pathlib import Path

root = Path(sys.argv[1])


def edit(path, old, new):
    f = root / path
    s = f.read_text()
    if s.count(old) != 1:
        sys.exit(f"edits.py: {path}: expected one '{old[:50]}', found {s.count(old)}")
    f.write_text(s.replace(old, new))


# the menu on the far left, around Chimera's page
edit("src/ui/App.tsx", 'import { presetOf, PRESETS } from "./body.ts";',
     'import { presetOf, PRESETS } from "./body.ts";\nimport { DashBar, VisMenu } from "./components/VisMenu.tsx";\nimport "./vis.css";')
edit("src/ui/App.tsx", '''    <div className={`app text-colors mode-${mode}${inPlugin ? " in-plugin" : ""}`}>
      <TopBar />
      <main className={`wall wall-${mode}`}>
        <LeftScreen />
        {mode === "play" ? <PlayRight /> : mode === "speak" ? <SpeakRight /> : mode === "sing" ? <SingRight /> : mode === "beatbox" ? <BeatboxRight /> : <BestiaryRight />}
      </main>
      {inPlugin && <ResizeGrip />}
    </div>''', '''    <>
    <DashBar />
    <div className="vis-shell">
      <VisMenu />
      <div className={`app text-colors mode-${mode}${inPlugin ? " in-plugin" : ""}`}>
        <TopBar />
        <main className={`wall wall-${mode}`}>
          <LeftScreen />
          {mode === "play" ? <PlayRight /> : mode === "speak" ? <SpeakRight /> : mode === "sing" ? <SingRight /> : mode === "beatbox" ? <BeatboxRight /> : <BestiaryRight />}
        </main>
        {inPlugin && <ResizeGrip />}
      </div>
    </div>
    </>''')
# the plugin page lives on chimera.audio, not on the dashboard
edit("src/ui/App.tsx", 'href="/plugin/"', 'href="https://chimera.audio/plugin/"')

# the APC's control port (pads, knobs) on this computer goes to vis.ts, not to the voice
edit("src/ui/midi.ts", 'import { inPlugin } from "../audio/pluginBridge.ts";',
     'import { inPlugin } from "../audio/pluginBridge.ts";\nimport { control, controlPort } from "./vis.ts";')
edit("src/ui/midi.ts", '''    names.push(input.name || "MIDI keyboard");
    input.onmidimessage = (e: MIDIMessageEvent) => {''', '''    names.push(input.name || "MIDI keyboard");
    if (controlPort(input.name || "")) {
      input.onmidimessage = (e: MIDIMessageEvent) => e.data && control(e.data);
      return;
    }
    input.onmidimessage = (e: MIDIMessageEvent) => {''')

# the dictionaries sit under the tab's own address, not at the server's root
edit("src/wasm/engine.ts", 'load(url = "/data/cmudict.txt.gz")', 'load(url = `${import.meta.env.BASE_URL}data/cmudict.txt.gz`)')
edit("src/wasm/engine.ts", 'load(url = "/data/mandarin.txt.gz")', 'load(url = `${import.meta.env.BASE_URL}data/mandarin.txt.gz`)')

# the on-screen keys follow the APC's Oct-/Oct+ (it only changes the notes it sends): a note outside the 25 keys shown moves
# them by whole octaves, lined up on C like the APC's own 25 keys, and they stay there; Z/X or the body go back to Chimera's
# own placing. Each C has its name (48 = C3), as on our earlier Voice page.
edit("src/ui/components/Keys.tsx", '''  const [shownOctave, setShownOctave] = useState(0);
  const base = BASE(body) + shownOctave * 12;''', '''  const [shownOctave, setShownOctave] = useState(0);
  const [followed, setFollowed] = useState<number | null>(null);
  const base = followed ?? BASE(body) + shownOctave * 12;
  useEffect(() => {
    const low = Math.min(...held), high = Math.max(...held);
    if (!held.length || (low >= base && high <= base + 24)) return;
    setFollowed(low < base ? 12 * Math.floor(low / 12) : 12 * Math.ceil((high - 24) / 12));
  }, [held, base]);
  useEffect(() => setFollowed(null), [body]);''')
edit("src/ui/components/Keys.tsx", '''        setShownOctave(octave.current);''', '''        setShownOctave(octave.current);
        setFollowed(null);''')
edit("src/ui/components/Keys.tsx", '''onPointerDown={press(m)} aria-label={`Note ${m}`} />
          ))}''', '''onPointerDown={press(m)} aria-label={`Note ${m}`}>
              {m % 12 === 0 && <span className="key-c">C{m / 12 - 1}</span>}
            </button>
          ))}''')

# a demo song (the Russian one, say) puts its own words in the lyrics, and a mood brings the player's words back; Chimera
# keeps those only in memory, so after a reload the song's words stayed. Kept in the browser now, and with nothing kept a
# mood brings the opening line back.
edit("src/ui/singing.ts", '''let ownWords: { lyrics: string; lang: Lang } | null = null;''', '''let ownWords: { lyrics: string; lang: Lang } | null = (() => {
  try {
    return JSON.parse(localStorage.getItem("vis-own-words") ?? "null");
  } catch {
    return null;
  }
})();
const keepOwn = (w: { lyrics: string; lang: Lang } | null) => {
  ownWords = w;
  if (w) localStorage.setItem("vis-own-words", JSON.stringify(w));
  else localStorage.removeItem("vis-own-words");
};''')
edit("src/ui/singing.ts", '''      if (!asWritten) ownWords = { lyrics, lang };''', '''      if (!asWritten) keepOwn({ lyrics, lang });''')
edit("src/ui/singing.ts", '''    } else if (asWritten && ownWords !== null) {
      set({ lang: ownWords.lang });
      get().setLyrics(ownWords.lyrics);
      ownWords = null;
    }''', '''    } else if (asWritten) {
      const own = ownWords ?? { lyrics: DEFAULT_LYRICS, lang: "en" as Lang };
      set({ lang: own.lang });
      get().setLyrics(own.lyrics);
      keepOwn(null);
    }''')

# Voice lab only: its own saved settings (overlay/src/lab-storage.ts), set up before anything else loads
edit("src/main.tsx", 'import "./ui/styles.css";', 'import "./lab-storage.ts";\nimport "./ui/styles.css";')

# Voice lab only: play along with a song (overlay/src/ui/song.ts). Before a key sings, the song may move Sing's cursor
# to the words due now; above the keys, the falling-notes guide (overlay/src/ui/components/SongGuide.tsx).
edit("src/ui/singing.ts", '''export function singNoteOn(midi: number, velocity: number, body: BodyMix): void {
  stopDemo();''', '''/** Voice lab: called before each key sings (the song moves the cursor to the words due now). It says true when the
 *  words due are the ones just sung: then they are not sung again, the voice only moves to the new key's pitch (or,
 *  if nothing is sounding, sings their vowel again without the consonants before it). */
let beforeSing: ((velocity: number) => boolean) | null = null;
export function onBeforeSing(f: (velocity: number) => boolean): void {
  beforeSing = f;
}

/** Voice lab: called when the last key is let go; the ms the note should still be held (the song's note goes on), or 0 */
let holdOff: (() => number) | null = null;
export function onHoldOff(f: () => number): void {
  holdOff = f;
}

/** Voice lab: what a planned run (a held key) sings now, for the mouth and the lines over the face */
let runShown: (() => { key: unknown; text: string } | null) | null = null;
export function onRunShown(f: () => { key: unknown; text: string } | null): void {
  runShown = f;
}

/** Voice lab: a run's notes on the pitch roll; times in s from now */
export function rollRun(notes: { midi: number; from: number; to: number; text: string }[]): void {
  const t = now();
  for (const n of notes) addNote(n.midi, t + n.from, n.text, true, t + n.to - 0.02);
}

/** Voice lab: a run stopped: its notes not yet sung leave the roll, the one sounding ends now */
export function cutRoll(): void {
  const t = now();
  roll.notes = roll.notes.filter((n) => !(n.demo && n.t0 > t));
  for (const n of roll.notes) if (n.demo && n.t1 !== null && n.t1 > t) n.t1 = t;
}

/** Voice lab: a planned run of words (a held key) takes over from the note sounding live: it ends, with no coda */
export function handOverLive(): void {
  const s = sounding;
  if (!s) return;
  engine.release(s.tag);
  engine.release(s.tag + 1);
  s.note.t1 = now();
  sounding = null;
}

export function singNoteOn(midi: number, velocity: number, body: BodyMix): void {
  stopDemo();
  const same = beforeSing?.(velocity) ?? false;
  if (same && sounding) {
    keys = keys.filter((k) => k !== midi).concat(midi);
    glide(midi, "~");
    return;
  }''')
edit("src/ui/singing.ts", '''  else startNote(syl.melisma ? { ...parentOf(syls, i), onset: [] } : syl, midi, velocity, body, syl.text);''',
     '''  else startNote(syl.melisma ? { ...parentOf(syls, i), onset: [] } : same ? { ...syl, onset: [] } : syl, midi, velocity, body, syl.text);''')
edit("src/ui/singing.ts", '''  return sounding ? { key: sounding, text: written(sounding.syl) } : null;
}''', '''  return sounding ? { key: sounding, text: written(sounding.syl) } : (runShown?.() ?? null);
}''')
edit("src/ui/singing.ts", '''  return sounding?.syl.text ?? null;''', '''  return sounding?.syl.text ?? runShown?.()?.text ?? null;''')
edit("src/ui/singing.ts", '''  if (keys.length) {
    glide(keys[keys.length - 1], "~");
    return;
  }
  engine.release(s.tag);''', '''  if (keys.length) {
    glide(keys[keys.length - 1], "~");
    return;
  }
  const hold = holdOff?.() ?? 0;                     // Voice lab: a song note that was hit is sung to its end
  if (hold > 0) {
    setTimeout(() => { if (sounding === s && !keys.length) singNoteOff(midi, body); }, hold);
    return;
  }
  engine.release(s.tag);''')
edit("src/ui/components/Keys.tsx", 'import { hostOwnsLetters } from "../hostKeys.ts";',
     'import { hostOwnsLetters } from "../hostKeys.ts";\nimport { SongGuide } from "./SongGuide.tsx";')
edit("src/ui/components/Keys.tsx", '''    <div className="keys-row">
      <div className="keys" data-layout="layered"''', '''    <div className="keys-row">
      <div className="keys-stack">
      <SongGuide base={base} />
      <div className="keys" data-layout="layered"''')
edit("src/ui/components/Keys.tsx", '''          })}
        </div>
      </div>
    </div>
  );
}''', '''          })}
        </div>
      </div>
      </div>
    </div>
  );
}''')
