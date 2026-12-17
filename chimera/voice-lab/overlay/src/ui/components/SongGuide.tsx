/**
 * Ours (Voice lab only): the falling-notes guide above the keys, like a piano-learning app. Each note of the song falls
 * from the top and lands on its key at the moment to play it, as long as it should be held; its words ride on it.
 * The song is moved by whole octaves to fit the keys shown, so it follows the APC's Oct-/Oct+ (and Z/X) with the keys.
 * The keys are measured where they really are on screen, so the notes land on them whatever the page's width.
 * Notes in a row on the same key (with at most a short breath between them) are drawn as one bar, the words changing
 * along it: hold the key and the next words come by themselves.
 */
import { useEffect, useRef } from "react";
import { song, songTime, useSong } from "../song.ts";

const LOOK = 3;            // seconds of song above the keys
const H = 200;             // the guide's height (px)
const HOLD_GAP = 0.3;      // s: notes on the same key closer than this are one held bar

/** whole octaves that bring the song's notes onto the 25 keys from `base` */
export function songShift(base: number, low: number, high: number): number {
  let k = Math.ceil((base - low) / 12);
  if (high + 12 * k > base + 24 && low + 12 * (k - 1) >= base - 6) k -= 1;   // too high: a little under is better
  return 12 * k;
}

export function SongGuide({ base }: { base: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const id = useSong((s) => s.id);
  const low = useSong((s) => s.low);
  const high = useSong((s) => s.high);
  const shift = songShift(base, low, high);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !id) return;
    const css = getComputedStyle(document.documentElement);
    const green = css.getPropertyValue("--green").trim() || "#5be381";
    const amber = css.getPropertyValue("--amber").trim() || "#ffb340";
    const lane = css.getPropertyValue("--blue-dim").trim() || "#1f5f8c";
    const label = css.getPropertyValue("--label").trim() || "#a9dcf8";
    let frame = 0;
    const draw = () => {
      frame = requestAnimationFrame(draw);
      const box = c.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      if (c.width !== Math.round(box.width * dpr) || c.height !== Math.round(box.height * dpr)) {
        c.width = Math.round(box.width * dpr);
        c.height = Math.round(box.height * dpr);
      }
      const g = c.getContext("2d")!;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, box.width, box.height);
      // where each key is, under the guide
      const keys = new Map<number, { x: number; w: number; black: boolean }>();
      const row = c.parentElement?.querySelector(".keys");
      row?.querySelectorAll<HTMLButtonElement>("button.key").forEach((b) => {
        const m = Number(b.getAttribute("aria-label")?.replace("Note ", ""));
        const r = b.getBoundingClientRect();
        keys.set(m, { x: r.left - box.left, w: r.width, black: b.classList.contains("black") });
      });
      // lanes: a faint line at each C
      g.strokeStyle = lane;
      g.lineWidth = 1;
      for (const [m, k] of keys) if (m % 12 === 0) { g.beginPath(); g.moveTo(k.x + 0.5, 0); g.lineTo(k.x + 0.5, box.height); g.stroke(); }
      const now = songTime(), pps = box.height / LOOK;
      g.font = "500 12px Hershey, sans-serif";
      g.textBaseline = "bottom";
      const ns = song.notes;
      for (let j = 0; j < ns.length; j++) {
        const n = ns[j];
        if (n.end < now - 0.05) continue;
        if (n.start > now + LOOK) break;
        const k = keys.get(n.pitch + shift);
        if (!k) continue;
        // the next note on the same key soon after: one bar on through to it (hold, only the words change)
        const next = ns[j + 1];
        const end = next && next.pitch === n.pitch && next.start - n.end < HOLD_GAP ? next.start : n.end;
        const bottom = box.height - (n.start - now) * pps, top = box.height - (end - now) * pps;
        const y0 = Math.max(0, top), y1 = Math.min(box.height, bottom);
        if (y1 <= y0) continue;
        const sounding = n.start <= now && now < end;
        const inset = k.black ? 0 : 2;
        g.fillStyle = sounding ? amber : green;
        g.globalAlpha = sounding ? 1 : k.black ? 0.75 : 0.55;
        g.shadowColor = sounding ? amber : "transparent";
        g.shadowBlur = sounding ? 12 : 0;
        g.fillRect(k.x + inset, y0, k.w - 2 * inset, y1 - y0);
        g.shadowBlur = 0;
        g.globalAlpha = 1;
        if (n.text !== "~" && bottom > 14 && bottom < box.height + 2) {
          g.fillStyle = label;
          g.fillText(n.text, k.x + k.w + 3, Math.min(bottom, box.height) - 1);
        }
      }
    };
    draw();
    return () => cancelAnimationFrame(frame);
  }, [id, shift]);

  if (!id) return null;
  return <canvas ref={canvas} className="song-guide" style={{ height: H }} aria-label="The song's notes, falling onto the keys to play" />;
}
