// Ours (not part of Chimera): the second build of build.sh. The pieces of Chimera that the Chimera tab, its dashboard box
// and the projector import (web/chimera/<same path as in src/>.js), one file per source file, so their imports stay as they
// are. three.js stays outside: the pages load it through their import map (web/chimera/three/).
import { defineConfig } from "vite";

const PARTS = [
  "wasm/chimera", "wasm/engine", "show/tele", "audio/AudioEngine",
  "ui/analysis", "ui/body", "ui/colors", "ui/mouthWords", "ui/singing", "ui/speech",
  "ui/render/anatomy", "ui/render/anatomy3d", "ui/render/readouts", "ui/render/vector",
  "rig/rig", "rig/pose", "rig/head", "rig/view",
];

export default defineConfig({
  base: "/karaoke/chimera/",
  worker: { format: "es" },
  publicDir: false,
  // zustand's create() pulls in React, which reads this to pick its production build
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    assetsInlineLimit: 0,         // the engine as a file, not 1.7 MB of base64 inside a script
    target: "es2022",
    outDir: "dist-parts",
    emptyOutDir: true,
    minify: false,
    sourcemap: false,
    lib: { entry: Object.fromEntries(PARTS.map((p) => [p, `src/${p}.ts`])), formats: ["es"] },
    rolldownOptions: {
      external: (id) => id === "three" || id.startsWith("three/"),
      output: { preserveModules: true, preserveModulesRoot: "src", entryFileNames: "[name].js" },
    },
  },
});
