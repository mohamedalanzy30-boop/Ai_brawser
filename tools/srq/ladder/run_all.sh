#!/usr/bin/env bash
# Phase 4 on a GPU machine: distil -> export (float + W8A8) -> QAT -> desktop check -> ladder-pack.zip for SR Bench.
#   bash run_all.sh VIDEOS_OR_FOLDERS...        (Linux, macOS, or Git Bash on Windows)
# env: MODELS ("unshuf720 lite"), STEPS (60000), QAT_STEPS (2000), BATCH (16), IMAGES (side-by-side pictures, >= 2560x1440 best),
#      PY (python), OUT (tools/srq/ladder/out)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-python}; OUT=${OUT:-$HERE/out}
MODELS=${MODELS:-unshuf720 lite}; STEPS=${STEPS:-60000}; QAT_STEPS=${QAT_STEPS:-2000}; BATCH=${BATCH:-16}
[ $# -ge 1 ] || { echo "usage: bash run_all.sh VIDEOS_OR_FOLDERS..."; exit 1; }
for M in $MODELS; do
  echo "=== $M: distillation ($STEPS steps; resumes if stopped) ==="
  "$PY" "$HERE/distill.py" --arch "$M" --data "$@" --out "$OUT/$M" --steps "$STEPS" --batch "$BATCH" --resume
  echo "=== $M: export float + W8A8 MinMax ==="
  "$PY" "$HERE/export.py" --ckpt "$OUT/$M/best.pt" --name "$M" --data "$@" --pack "$OUT/pack" --float-timing
  echo "=== $M: QAT ($QAT_STEPS steps) ==="
  "$PY" "$HERE/qat_ladder.py" --pack "$OUT/pack" --name "$M" --data "$@" --steps "$QAT_STEPS"
done
echo "=== desktop check (prediction; the phone decides) ==="
"$PY" "$HERE/eval.py" --pack "$OUT/pack" --out "$OUT/eval" ${IMAGES:+--images $IMAGES} || echo "(eval failed: the pack is still usable)"
rm -f "$OUT/ladder-pack.zip"
(cd "$OUT/pack" && "$PY" -m zipfile -c "$OUT/ladder-pack.zip" acc time meta ladder.json)
ls -la "$OUT/ladder-pack.zip"
echo "next: upload $OUT/ladder-pack.zip to a GitHub release named sr-ladder, then run the workflow 'SR bench package' (README.md)"
