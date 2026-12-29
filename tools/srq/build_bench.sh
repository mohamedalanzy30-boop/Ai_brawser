#!/usr/bin/env bash
# Builds the phone bench package (srq-bench.zip) for the SR Bench app (android/srbench).
#   build_bench.sh SRC_FLOAT_ONNX CALIB_RGB(640x360 rgb24 frames) OUT_DIR
# Candidates (64x64 accuracy models; each family shares its encodings with the video-size models):
#   a16w8_mm      the app today: A16W8, MinMax on full 640x360 frames
#   a8w8_mm       W8A8, MinMax
#   a8w8_qat      W8A8 MinMax encodings, weights fine-tuned by QAT (QAT_STEPS set)
# Bias correction, Percentile / Entropy calibration and AdaRound were measured on the S25 Ultra (2026-11-30, CLAUDE.md) and
# rejected; their scripts were removed (git history keeps them).
# Phase 4 ladder students (tools/srq/ladder/README.md): LADDER_DIR=<pack> adds <name>_mm / <name>_qat (PSNR vs their own float)
# and their video models (1280x720, 854x480, 960x540 -> 2560x1440) to the timing list; LADDER_ONLY=1 keeps only them + x4v3 references.
set -euo pipefail
SRC=$1; CAL=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd)
W=$(mktemp -d); mkdir -p "$OUT/models/acc" "$OUT/models/time"
python3 "$ROOT/tools/fix_model.py" "$SRC" "$W/f64.onnx" 64 64 >/dev/null
python3 "$ROOT/tools/fix_model.py" "$SRC" "$W/f360.onnx" 360 640 >/dev/null
cp "$W/f64.onnx" "$OUT/models/acc/float.onnx"
Q="python3 $HERE/quantize.py --frames $CAL"
A=$OUT/models/acc
$Q --act 16 --calib-model "$W/f360.onnx" "$W/f64.onnx:$A/a16w8_mm.onnx"
$Q --act 8  --calib-model "$W/f360.onnx" "$W/f64.onnx:$A/a8w8_mm.onnx"
# QAT (step 4): self-distillation with the device's fake-quant, exported with the SAME encodings as a8w8_mm (tools/srq/qat.py)
if [ -n "${QAT_STEPS:-}" ]; then
  QAT_STEPS=$QAT_STEPS QAT_CROP=${QAT_CROP:-64} QAT_LR=${QAT_LR:-1e-4} python3 -u "$HERE/qat.py" "$W/f64.onnx" "$A/a8w8_mm.onnx" "$CAL" "$A/a8w8_qat.onnx" | grep -E "step|wrote"
fi
# extra ready-made accuracy candidates (e.g. QAT sweep winners, same W8A8 MinMax encodings): EXTRA_ACC=dir of <id>.onnx
if [ -n "${EXTRA_ACC:-}" ]; then cp "$EXTRA_ACC"/*.onnx "$A/"; fi
# phase 4 ladder (tools/srq/ladder): LADDER_DIR = a pack from export.py / qat_ladder.py (acc/, time/, ladder.json);
# its candidates are measured against their OWN float model ("ref"), output size "out"; its video models join the timing list
if [ -n "${LADDER_DIR:-}" ]; then
  [ -f "$LADDER_DIR/ladder.json" ] || { echo "LADDER_DIR has no ladder.json"; exit 1; }
  cp "$LADDER_DIR"/acc/*.onnx "$A/"; (cd "$LADDER_DIR/acc" && ls *.onnx) > "$W/ladder_acc"; mkdir -p "$OUT/models/time"; cp "$LADDER_DIR"/time/*.onnx "$OUT/models/time/" 2>/dev/null || true
  cp "$LADDER_DIR/ladder.json" "$OUT/ladder.json"
fi
# timing models: exactly the app's video models (input size -> 2560x1440); NPU time depends only on the precision
T=$OUT/models/time
for S in 640x360 854x480 960x540 1174x660; do w=${S%x*}; h=${S#*x}
  python3 "$ROOT/tools/fix_model.py" "$SRC" "$T/float-$S.onnx" $h $w 1440 2560 >/dev/null
  $Q --act 16 "$T/float-$S.onnx:$T/a16w8-$S.onnx"
  $Q --act 8  "$T/float-$S.onnx:$T/a8w8-$S.onnx"
done
# SR Bench's compile test: the 640x360 W8A8 model with 8-bit output (as the browser runs it), and the same model compiled ahead of time for
# both phones. PRE_PY = python of the venv tools/srq/precompile.py names; without it the package has no models/ctx
if [ -n "${PRE_PY:-}" ]; then
  mkdir -p "$OUT/models/ctx"
  "$PRE_PY" "$HERE/u8_output.py" "$T/a8w8-640x360.onnx" "$OUT/models/ctx/a8w8u8-640x360.onnx"
  "$PRE_PY" "$HERE/precompile.py" "$OUT/models/ctx/a8w8u8-640x360.onnx" "$OUT/models/ctx"
fi
python3 - "$OUT" <<'PY'
import json, sys, os, time
out = sys.argv[1]
desc = {'a16w8_mm': 'A16W8 MinMax (app fallback)', 'a8w8_mm': 'W8A8 MinMax', 'a8w8_qat': 'W8A8 QAT (same encodings as W8A8 MinMax)'}
desc.update({'qat_mix': 'W8A8 QAT, real + cartoon frames, 1000 steps (sweep B)', 'qat_real': 'W8A8 QAT, real frames, 70% flat crops (sweep F)',
             'qat_mix_long': 'W8A8 QAT, real + cartoon, 1500 steps lr 5e-5 (sweep C)'})
desc = {k: v for k, v in desc.items() if os.path.exists(os.path.join(out, 'models', 'acc', k + '.onnx'))}
cands = [{'id': k, 'desc': v} for k, v in desc.items()] + [{'id': 'float', 'desc': 'float on NPU fp16 (app fallback)', 'backend': 'htp16'}]
tim = []
for s in ['640x360', '854x480', '960x540', '1174x660']:
    w, h = map(int, s.split('x'))
    tim += [{'file': f'a16w8-{s}.onnx', 'backend': 'htp', 'size': [w, h]}, {'file': f'a8w8-{s}.onnx', 'backend': 'htp', 'size': [w, h]},
            {'file': f'float-{s}.onnx', 'backend': 'htp16', 'size': [w, h]}]
lad = os.path.join(out, 'ladder.json')
if os.path.exists(lad):  # phase 4 ladder: students first in the timing list (720p compile can take long; see them early)
    L = json.load(open(lad)); cands += L['candidates']; tim = L['timing'] + tim; os.remove(lad)
    print('ladder:', [c['id'] for c in L['candidates']], [t['file'] for t in L['timing']])
    if os.environ.get('LADDER_ONLY'):  # short phone run: the students + the x4v3 references that matter (W8A8 QAT at 360p)
        keep_c = {c['id'] for c in L['candidates']} | {'qat_mix_long', 'a8w8_qat', 'float'}
        keep_t = {t['file'] for t in L['timing']} | {'a8w8-640x360.onnx'}
        cands = [c for c in cands if c['id'] in keep_c]; tim = [t for t in tim if t['file'] in keep_t]
        refs = {c.get('ref') for c in cands}
        for d, keep in (('acc', {c['id'] + '.onnx' for c in cands} | refs | {'float.onnx'}), ('time', keep_t)):
            for f in os.listdir(os.path.join(out, 'models', d)):
                if f not in keep: os.remove(os.path.join(out, 'models', d, f))
json.dump({'build': os.environ.get('GITHUB_SHA', 'local')[:7] + ' ' + time.strftime('%Y-%m-%d'), 'candidates': cands, 'timing': tim},
          open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
PY
# desktop prediction for the same models (ORT CPU on the QDQ graphs); the phone numbers are the ones that count
# (x4v3 candidates only: the ladder students have their own float reference, tools/srq/ladder/eval.py measures them)
touch "$W/ladder_acc"; X4=$(ls "$A"/*.onnx | grep -v float.onnx | grep -v -F -f "$W/ladder_acc" || true)
python3 "$HERE/sim_eval.py" "$A/float.onnx" $X4 | tee "$OUT/sim.txt" | grep -E "MAX|model"
# HTP simulator (onnxruntime-qnn, separate venv): within ~0.1 of the phone
if [ -n "${HTP_PY:-}" ]; then for AR in 79 68; do echo "HTP v$AR"
  HTP_ARCH=$AR "$HTP_PY" "$HERE/htp_eval.py" "$A/float.onnx" $X4 2>&1 | grep -E "max|rror"; done | tee "$OUT/htp_sim.txt"; fi
cp "$HERE/metrics.py" "$HERE/testset.py" "$OUT/"
rm -rf "$W"; ls -la "$OUT" "$OUT/models/acc" "$OUT/models/time"
