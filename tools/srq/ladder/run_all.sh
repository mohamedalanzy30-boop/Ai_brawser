#!/usr/bin/env bash
# Phase 4 on a GPU machine: distil -> export (float + W8A8) -> QAT -> desktop check -> ladder-pack.zip for SR Bench.
#   bash run_all.sh VIDEOS_OR_FOLDERS...        (Linux, macOS, or Git Bash on Windows)
# env: PRESET (strong | quick | low), CKPT_EVERY (2000; Colab 500), DISTILL_ARGS (extra distill.py options), MODELS ("unshuf720 lite"), STEPS (60000), QAT_STEPS (2000), BATCH (16), MAX_GB (6, RAM for frames),
#      IMAGES (side-by-side pictures, >= 2560x1440 best), PY (python), OUT (tools/srq/ladder/out)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-python}; OUT=${OUT:-$HERE/out}
# PRESET=strong: the long recipe for the best result (each value can still be overridden):
#   all three students (the phone keeps the fastest one that passes), 150000 distillation steps, and QAT like sweep C, the
#   recipe that passed on the S25 Ultra (longer, lr 5e-5: amplitude 0.42 / PSNR 42.3 vs 0.47 / 41.0 for the short one).
#   Distillation: teacher Real-ESRGAN x4plus (stronger than x4v3; on the 2nd GPU when there is one), 70 % of the inputs
#   JPEG-damaged like web video, spectrum loss for fine detail, RepConv branches merged at export (same phone speed).
if [ "${PRESET:-}" = strong ]; then
  MODELS=${MODELS:-unshuf720 lite lite_s}; STEPS=${STEPS:-150000}; QAT_STEPS=${QAT_STEPS:-6000}; export QAT_LR=${QAT_LR:-5e-5}
  DISTILL_ARGS=${DISTILL_ARGS:---teacher-arch x4plus --jpeg 0.7 --jpeg-q 30,90 --fft 0.05 --rep}
fi
# PRESET=quick: the fast first pass (about a quarter of strong: ~40000 steps instead of 3 x 150000). Only the two light students that
#   cover 480p / 540p / 660p (one training serves all three sizes), the same recipe as strong, teacher batches reused up to 8x (the
#   teacher is the most expensive part of a step). Measure it on the phone first; run strong afterwards only for what passed.
if [ "${PRESET:-}" = quick ]; then
  MODELS=${MODELS:-lite_s lite}; STEPS=${STEPS:-40000}; QAT_STEPS=${QAT_STEPS:-6000}; export QAT_LR=${QAT_LR:-5e-5}
  DISTILL_ARGS=${DISTILL_ARGS:---teacher-arch x4plus --jpeg 0.7 --jpeg-q 30,90 --fft 0.05 --rep --max-reuse 8}
fi
# PRESET=low: the quick recipe for sources of 360p and below (what web video mostly is): the training frames are 360p plus smaller
#   copies (288p, 240p, 180p, 144p), and the pack holds the models at 640x360, 426x240 and 256x144 (the screen stays 2560x1440; sizes
#   below 360p get the app's resize tail). One training serves all sizes. Another folder is used for the results (out-low) by the notebook.
if [ "${PRESET:-}" = low ]; then
  MODELS=${MODELS:-lite_s lite}; STEPS=${STEPS:-40000}; QAT_STEPS=${QAT_STEPS:-6000}; export QAT_LR=${QAT_LR:-5e-5}
  HEIGHTS=${HEIGHTS:-360,288,240,180,144}; SIZES=${SIZES:-640x360,426x240,256x144}; CALIB_H=${CALIB_H:-360}
  DISTILL_ARGS=${DISTILL_ARGS:---teacher-arch x4plus --jpeg 0.7 --jpeg-q 30,90 --fft 0.05 --rep --max-reuse 8 --heights $HEIGHTS}
fi
MODELS=${MODELS:-unshuf720 lite}; STEPS=${STEPS:-60000}; QAT_STEPS=${QAT_STEPS:-2000}; BATCH=${BATCH:-16}
EVERY=${EVERY:-15} # every N-th video frame; long films: 60-120, so the frames come from the whole film, not its first minutes
[ $# -ge 1 ] || { echo "usage: bash run_all.sh VIDEOS_OR_FOLDERS..."; exit 1; }
for M in $MODELS; do
  if [ -f "$OUT/$M/.done" ] && [ -f "$OUT/pack/acc/${M}_qat.onnx" ]; then echo "=== $M: already finished in an earlier session (delete $OUT/$M/.done to redo) ==="; continue; fi
  echo "=== $M: distillation ($STEPS steps; resumes if stopped) ==="
  "$PY" "$HERE/distill.py" --arch "$M" --data "$@" --out "$OUT/$M" --steps "$STEPS" --batch "$BATCH" --every "$EVERY" --ckpt-every "${CKPT_EVERY:-2000}" --resume ${DISTILL_ARGS:-}
  echo "=== $M: export float + W8A8 MinMax ==="
  "$PY" "$HERE/export.py" --ckpt "$OUT/$M/best.pt" --name "$M" --data "$@" --pack "$OUT/pack" --every "$EVERY" --float-timing ${SIZES:+--sizes $SIZES} ${CALIB_H:+--height $CALIB_H}
  echo "=== $M: QAT ($QAT_STEPS steps) ==="
  "$PY" "$HERE/qat_ladder.py" --pack "$OUT/pack" --name "$M" --data "$@" --steps "$QAT_STEPS" ${CALIB_H:+--height $CALIB_H}
  touch "$OUT/$M/.done"
done
echo "=== desktop check (prediction; the phone decides) ==="
"$PY" "$HERE/eval.py" --pack "$OUT/pack" --out "$OUT/eval" ${IMAGES:+--images $IMAGES} || echo "(eval failed: the pack is still usable)"
rm -f "$OUT/ladder-pack.zip"
(cd "$OUT/pack" && "$PY" -m zipfile -c "$OUT/ladder-pack.zip" acc time meta ladder.json)
ls -la "$OUT/ladder-pack.zip"
echo "next: upload $OUT/ladder-pack.zip to a GitHub release named sr-ladder, then run the workflow 'SR bench package' (README.md)"
