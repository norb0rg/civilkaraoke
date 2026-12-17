/**
 * Ours (not part of Chimera): the dashboard's settings menu on the far left of the Voice lab tab (a copy of the Voice tab's), in Chimera's own look.
 * It folds to a thin strip; the choice is kept in this browser.
 */
import { useEffect, useState } from "react";
import { DIALS, PADS, listenToPi, useVis } from "../vis.ts";
import { useStore } from "../store.ts";
import { listSongs, loadSong, restartSong, setSongVolume, toggleSong, useSong } from "../song.ts";

const TABS: [string, string][] = [["Visuals", "/"], ["Chimera", "/karaoke/singer"], ["Voice", "/karaoke/voice"], ["Voice lab", "/karaoke/lab"], ["Experiments", "/experiments"]];
const KEEP = "vis-voice-menu";

/** the dashboard's own top bar with its tabs, as on every other tab, in the dashboard's look */
export function DashBar() {
  return (
    <header className="vis-dashbar">
      <h1>vis</h1>
      <nav aria-label="Dashboard">
        {TABS.map(([name, href]) => (
          <a key={name} href={href} aria-current={name === "Voice lab" ? "page" : undefined}>
            {name}
          </a>
        ))}
      </nav>
    </header>
  );
}

export function VisMenu() {
  const [folded, setFolded] = useState(() => localStorage.getItem(KEEP) === "folded");
  const pi = useVis((s) => s.pi);
  const turned = useVis((s) => s.turned);
  const midi = useStore((s) => s.midi);
  useEffect(listenToPi, []);
  useEffect(() => void listSongs(), []);
  const sg = useSong();
  const fold = () => {
    localStorage.setItem(KEEP, folded ? "open" : "folded");
    setFolded(!folded);
  };
  const here = midi.status === "on" ? (midi.inputs.length ? midi.inputs.join(", ") : "nothing plugged in") : midi.status === "denied" ? "blocked by the browser" : "press MIDI under Keys";
  return (
    <aside className={`vis-menu${folded ? " folded" : ""}`} aria-label="Settings">
      <button type="button" className="chip vis-fold" onClick={fold} title={folded ? "Show the settings" : "Hide the settings"} aria-expanded={!folded}>
        {folded ? "▶" : "◀"}
      </button>
      {!folded && (
        <div className="vis-inside">
          <h2 className="screen-title">Song</h2>
          <div className="vis-song">
            <select value={sg.id ?? ""} onChange={(e) => void loadSong(e.target.value)} aria-label="Song">
              {sg.songs.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title} ({s.artist})
                </option>
              ))}
            </select>
            <div className="vis-buttons">
              <button type="button" className="chip" onClick={toggleSong} disabled={!sg.id || sg.loading}>
                {sg.playing ? "Pause" : "Play"}
              </button>
              <button type="button" className="chip" onClick={restartSong} disabled={!sg.id}>
                From the start
              </button>
            </div>
            <label className="vis-line">
              Song volume
              <input type="range" min={0} max={1} step={0.01} value={sg.volume} onChange={(e) => setSongVolume(+e.target.value)} />
            </label>
            <p className="vis-line quiet">
              {sg.loading ? "Loading the song…" : sg.error || "The voice only sings while you press: each key sings the words due now, at its pitch; held, it goes on with the next words. Play the notes that fall onto the keys."}
            </p>
          </div>

          <h2 className="screen-title">APC Key 25</h2>
          <p className="vis-line">{pi}</p>
          <p className="vis-line">This computer: {here}</p>

          <h2 className="screen-title">Knobs</h2>
          <ol className="vis-list">
            {DIALS.map((d, i) => (
              <li key={d.name} className={turned === i ? "lit" : ""}>
                <b>{i + 1}</b>
                {d.name}
              </li>
            ))}
          </ol>

          <h2 className="screen-title">Buttons</h2>
          <ol className="vis-list">
            <li><b>▶</b>Play: the song, play / pause</li>
            <li><b>■</b>Stop All: the song from the start</li>
          </ol>

          <h2 className="screen-title">Pads, bottom row</h2>
          <ol className="vis-list">
            {PADS.map(([n, what]) => (
              <li key={n}>
                <b>{n}</b>
                {what}
              </li>
            ))}
          </ol>

          <h2 className="screen-title">Sound</h2>
          <p className="vis-line quiet">
            Made in this browser and played by this computer. It needs a secure page: see Documents/Markdown/CHIMERA-APP.md.
          </p>
          <p className="vis-line quiet">
            Chimera by Jameson Hodge and contributors, MIT: <a href="https://github.com/jamesondh/chimera-vocal-synth" target="_blank" rel="noreferrer">source</a>.
          </p>
        </div>
      )}
    </aside>
  );
}
