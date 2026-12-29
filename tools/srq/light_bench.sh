#!/usr/bin/env bash
# The small battery test for the S25 Ultra (android/srbench, -Plight=true): x4v3 as today against one candidate, both compiled ahead of time.
#   light_bench.sh <folder with 00-today.a8w8.onnx, 10-<name>.a8w8.onnx, their .png and in-640x360.png> <name> [version]
# The folder is what candidates.py writes, or assets/models of a full SR Bench APK. PY: python with the packages precompile.py names.
set -euo pipefail
R=$(cd "$(dirname "$0")/../.." && pwd); SRC=$1; NAME=$2; VC=${3:-1}; A="$R/android/srbench/src/light/assets/models"
rm -rf "$A"; mkdir -p "$A"
for M in 00-today 1?-"$NAME"; do
  M=$(cd "$SRC" && echo $M.a8w8.onnx); M=${M%.onnx}
  "${PY:-python3}" "$R/tools/srq/precompile.py" "$SRC/$M.onnx" "$A" --htp 79; mv "$A/$M-v79.onnx" "$A/$M.v79.onnx"
done
cp "$SRC/today.png" "$SRC/$NAME.png" "$SRC/in-640x360.png" "$SRC/CREDITS.txt" "$A/"
"$R/android/gradlew" -p "$R/android" :srbench:assembleDebug -Plight=true -Pvc="$VC"
ls -l "$R/android/srbench/build/outputs/apk/debug/srbench-debug.apk"
