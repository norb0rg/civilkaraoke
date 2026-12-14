#!/bin/bash
# Makes web/chimera/ from Chimera's own source: its engine for the browser (chimera.wasm), the drawing of the head (flat and 3D), the
# 3D body, and the fonts; and puts in three/ the 3D library it uses (three.js, in vendor/three, the version named in its package.json).
# Only needed after updating vendor/chimera-vocal-synth.
set -e
cd "$(dirname "$0")/.."
from=vendor/chimera-vocal-synth to=web/chimera cargo=~/.cargo/bin/cargo
(cd viewer && $cargo build -q)
(cd $from && $cargo build -q -p chimera-wasm --release --target wasm32-unknown-unknown --target-dir ../../singer/target/wasm)
rm -rf $to
for f in wasm/chimera wasm/engine show/tele ui/analysis ui/body ui/colors ui/creatureVisuals ui/mouthWords \
         ui/render/{anatomy,anatomy3d,beams3d,expression,geom,profile,readouts,vector} rig/{rig,pose,head,view}; do
  mkdir -p "$to/$(dirname $f)"
  viewer/target/debug/viewer $from/src/$f.ts $to/$f.js
  sed -i -E 's#(from|import) "(\.[^"]+)\.ts"#\1 "\2.js"#' $to/$f.js
done
cp $from/src/rig/body.rig.bin $to/rig/
mkdir -p $to/three/addons/lines
cp vendor/three/LICENSE vendor/three/build/three.{module,core}.js $to/three/
for f in lines/{LineSegments2,LineSegmentsGeometry,LineMaterial}; do
  cp vendor/three/examples/jsm/$f.js $to/three/addons/$f.js
done
mkdir $to/fonts
cp $from/public/fonts/* $to/fonts/
cp $from/LICENSE $to/LICENSE
cp singer/target/wasm/wasm32-unknown-unknown/release/chimera_wasm.wasm $to/chimera.wasm
