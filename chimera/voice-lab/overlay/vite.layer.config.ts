// Ours (Voice lab): the third build of voice-lab/build.sh. The Voice lab's play-along for the Chimera box's Live option
// (src/layer/), as one module the Singer page imports: web/lab-layer/live.js (its other pieces next to it).
import { defineConfig } from "vite";

export default defineConfig({
  base: "/karaoke/lab-layer/",
  worker: { format: "es" },
  publicDir: false,
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    assetsInlineLimit: 0,         // the engine as a file
    target: "es2022",
    outDir: "dist-layer",
    emptyOutDir: true,
    sourcemap: false,
    lib: { entry: { live: "src/layer/live.ts" }, formats: ["es"] },
  },
});
