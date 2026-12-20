/**
 * Ours: the Live option of the Chimera box on the Visuals page. The Voice lab's play-along (ui/song.ts, the lab's
 * singing.ts edits and the APC from the Pi, ui/vis.ts) run by the Singer page on the Pi (web/singer.html?stream), so
 * the singing works exactly as in the Voice lab; only the picture is the Singer page's own, with the keys and the
 * falling notes drawn into it (core.ts). Built by voice-lab/build.sh into web/lab-layer/.
 *
 * The engine (wasm) must be loaded before the rest: Chimera's modules call into it as they load (as main.tsx does).
 */
import { initChimera } from "../wasm/chimera.ts";

export async function startLive(): Promise<typeof import("./core.ts")> {
  await initChimera();
  return import("./core.ts");
}
