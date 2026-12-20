#!/bin/bash
# Builds the Voice lab tab (/karaoke/lab/ -> web/lab/): a copy of the Voice tab (voice-app/) for experiments, so the Voice
# tab stays as it is. The same Chimera source (vendor/chimera-vocal-synth, MIT, unchanged there), with the lab's own
# additions laid over a copy of it in ~/.cache: overlay/ and edits.py, copied from voice-app/ on 2026-12-17 and free to
# change from there. The lab keeps its own saved settings (overlay/src/lab-storage.ts).
# It builds the page, and web/lab-layer/ (the play-along for the Chimera box's Live option, src/layer/); the engine (chimera.wasm) is built by voice-app/build.sh, run that first if it is missing.
# Needs Bun (~/.bun). Run it again after changing overlay/ or edits.py.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
chimera="$(dirname "$here")"
from=$chimera/vendor/chimera-vocal-synth
build=~/.cache/chimera-lab-build/src-app
bun=~/.bun/bin/bun
wasm=$chimera/singer/target/wasm/wasm32-unknown-unknown/release/chimera_wasm.wasm
[ -f "$wasm" ] || { echo "No engine yet: run voice-app/build.sh first"; exit 1; }

mkdir -p "$build"
rsync -a --delete --exclude target --exclude node_modules --exclude .git --exclude dist --exclude dist-parts --exclude src/wasm/chimera.wasm "$from/" "$build/"
cp -r "$here/overlay/." "$build/"
python3 "$here/edits.py" "$build"
cp "$wasm" "$build/src/wasm/chimera.wasm"

cd "$build"
$bun install --frozen-lockfile --silent
$bun x tsc --noEmit
$bun x vite build --base /karaoke/lab/ --outDir dist --emptyOutDir --sourcemap false --logLevel warn
rm -rf "$chimera/web/lab"
cp -r dist "$chimera/web/lab"
rm -rf "$chimera/web/lab/shows" "$chimera/web/lab/plugin" "$chimera/web/lab/install.sh"
# the play-along for the Chimera box's Live option (Singer page on the Pi): web/lab-layer/, with the dictionaries it reads
$bun x vite build --config vite.layer.config.ts --logLevel warn
rm -rf "$chimera/web/lab-layer"
cp -r dist-layer "$chimera/web/lab-layer"
cp -r "$chimera/web/lab/data" "$chimera/web/lab-layer/data"
echo "Built: $chimera/web/lab"
