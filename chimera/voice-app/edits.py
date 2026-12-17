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
