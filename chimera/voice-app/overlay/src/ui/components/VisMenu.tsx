/**
 * Ours (not part of Chimera): the dashboard's settings menu on the far left of the Voice tab, in Chimera's own look.
 * It folds to a thin strip; the choice is kept in this browser.
 */
import { useEffect, useState } from "react";
import { DIALS, PADS, listenToPi, useVis } from "../vis.ts";
import { useStore } from "../store.ts";

const TABS: [string, string][] = [["Visuals", "/"], ["Chimera", "/karaoke/singer"], ["Voice", "/karaoke/voice"], ["Voice lab", "/karaoke/lab"], ["Experiments", "/experiments"]];
const KEEP = "vis-voice-menu";

/** the dashboard's own top bar with its tabs, as on every other tab, in the dashboard's look */
export function DashBar() {
  return (
    <header className="vis-dashbar">
      <h1>vis</h1>
      <nav aria-label="Dashboard">
        {TABS.map(([name, href]) => (
          <a key={name} href={href} aria-current={name === "Voice" ? "page" : undefined}>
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
