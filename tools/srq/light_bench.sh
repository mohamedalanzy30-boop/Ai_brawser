#!/usr/bin/env bash
# The small battery test for the S25 Ultra (android/srbench, -Plight=true): the player's model of today against one or more candidates, all compiled ahead of time.
#   light_bench.sh <folder with 00-today.a8w8.onnx, 1?-<name>.a8w8.onnx, their .png and in-640x360.png> "<name> [name...]" [version]
# The last candidate is there twice: whole on the NPU, like today's, and as the player runs it (<name>_player), with the step from float to 8-bit
# input on the ordinary processor: what that step costs the battery.
# The folder is what candidates.py writes, or assets/models of a full SR Bench APK. PY: python with the packages precompile.py names.
set -euo pipefail
R=$(cd "$(dirname "$0")/../.." && pwd); SRC=$1; NAMES=$2; VC=${3:-1}; A="$R/android/srbench/src/light/assets/models"
rm -rf "$A"; mkdir -p "$A"
put() { "${PY:-python3}" "$R/tools/srq/precompile.py" "$1" "$A" --htp 79 "${@:3}"; mv "$A/$(basename "$1" .onnx)-v79.onnx" "$A/$2.a8w8.v79.onnx"; }
put "$SRC/00-today.a8w8.onnx" 00-today --whole
for NAME in $NAMES; do
  F=$(ls "$SRC"/1?-"$NAME".a8w8.onnx); put "$F" "$(basename "$F" .a8w8.onnx)" --whole; cp "$SRC/$NAME.png" "$A/"
done
put "$F" "19-${NAME}_player"
cp "$SRC/$NAME.png" "$A/${NAME}_player.png"
cp "$SRC/today.png" "$SRC/in-640x360.png" "$SRC/CREDITS.txt" "$A/"
"$R/android/gradlew" -p "$R/android" :srbench:assembleDebug -Plight=true -Pvc="$VC"
ls -l "$R/android/srbench/build/outputs/apk/debug/srbench-debug.apk"
