#!/bin/bash
# Builds everything of Chimera's that the dashboard uses, from its source (vendor/chimera-vocal-synth, MIT, unchanged there),
# with Chimera's own tools (Bun and Vite) on a copy of it in ~/.cache:
#   web/voice/    the Voice tab: Chimera's own web app, with our additions laid over the copy: overlay/ (the APC and the
#                 fold-left menu) and edits.py (the few lines changed in its files)
#   web/chimera/  the pieces the Chimera tab, its dashboard box and the projector import (engine, replay, head drawing, 3D,
#                 singing), one file per source file at the same path as in src/ (overlay/vite.parts.config.ts), plus the
#                 engine (chimera.wasm), the 3D body, the fonts, the dictionaries and three.js for the pages' import map
# Needs Bun (~/.bun) and Rust with the wasm32 target (~/.cargo). Run it again only after changing overlay/, edits.py or the
# vendor copy.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
chimera="$(dirname "$here")"
from=$chimera/vendor/chimera-vocal-synth
build=~/.cache/chimera-voice-build/src-app
bun=~/.bun/bin/bun
cargo=~/.cargo/bin/cargo
wasm=$chimera/singer/target/wasm/wasm32-unknown-unknown/release/chimera_wasm.wasm

mkdir -p "$build"
rsync -a --delete --exclude target --exclude node_modules --exclude .git --exclude dist --exclude dist-parts --exclude src/wasm/chimera.wasm "$from/" "$build/"
cp -r "$here/overlay/." "$build/"
python3 "$here/edits.py" "$build"

# the engine, built for the browser
(cd "$from" && $cargo build -q -p chimera-wasm --release --target wasm32-unknown-unknown --target-dir "$chimera/singer/target/wasm")
cp "$wasm" "$build/src/wasm/chimera.wasm"

cd "$build"
$bun install --frozen-lockfile --silent
$bun x tsc --noEmit

# 1. the Voice tab
$bun x vite build --base /karaoke/voice/ --outDir dist --emptyOutDir --sourcemap false --logLevel warn
rm -rf "$chimera/web/voice"
cp -r dist "$chimera/web/voice"
rm -rf "$chimera/web/voice/shows" "$chimera/web/voice/plugin" "$chimera/web/voice/install.sh"
echo "Built: $chimera/web/voice"

# 2. the pieces for the Chimera tab, its box and the projector
rm -rf dist-parts
$bun x vite build -c vite.parts.config.ts --logLevel warn
to=$chimera/web/chimera
rm -rf "$to"
cp -r dist-parts "$to"
cp "$wasm" "$to/chimera.wasm"                        # the pages give the engine this address (chimera-view.js)
mkdir -p "$to/rig" "$to/three/addons/lines"
cp src/rig/body.rig.bin "$to/rig/"
cp -r public/fonts public/data "$to/"
cp LICENSE "$to/LICENSE"
cp node_modules/three/LICENSE node_modules/three/build/three.module.js node_modules/three/build/three.core.js "$to/three/"
cp node_modules/three/examples/jsm/lines/{LineSegments2,LineSegmentsGeometry,LineMaterial}.js "$to/three/addons/lines/"
echo "Built: $to"
