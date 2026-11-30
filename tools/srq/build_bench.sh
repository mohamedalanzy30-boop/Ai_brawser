#!/usr/bin/env bash
# Builds the phone bench package (srq-bench.zip) for tools/srq/phone/termux.sh.
#   build_bench.sh SRC_FLOAT_ONNX CALIB_RGB(640x360 rgb24 frames) OUT_DIR
# Candidates (64x64 accuracy models; each family shares its encodings with the video-size models):
#   a16w8_mm      the app today: A16W8, MinMax on full 640x360 frames
#   a8w8_mm       W8A8, MinMax
#   a16w8_mm_bc   + bias correction of the last conv (per 4x4 slot mean error, tools/srq/bias_correct.py)
#   a8w8_mm_bc
#   a8w8_pct      W8A8, Percentile 99.999 (64x64 crops, histogram methods need it for memory)
#   a8w8_ent      W8A8, Entropy (KL)
#   a8w8_ent_bc   + bias correction
#   a8w8_qat      W8A8 MinMax encodings, weights fine-tuned by QAT (QAT_STEPS set)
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
$Q --act 8 --method Percentile --crop 3 --calib-model "$W/f64.onnx" "$W/f64.onnx:$A/a8w8_pct.onnx"
$Q --act 8 --method Entropy    --crop 3 --calib-model "$W/f64.onnx" "$W/f64.onnx:$A/a8w8_ent.onnx"
for B in 16 8; do
  python3 "$HERE/bias_correct.py" "$W/f64.onnx" "$A/a${B}w8_mm.onnx" "$CAL" "$W/f64.onnx:$W/bc${B}_64.onnx" "$W/f360.onnx:$W/bc${B}_360.onnx"
  $Q --act $B --calib-model "$W/bc${B}_360.onnx" "$W/bc${B}_64.onnx:$A/a${B}w8_mm_bc.onnx"
done
python3 "$HERE/bias_correct.py" "$W/f64.onnx" "$A/a8w8_ent.onnx" "$CAL" "$W/f64.onnx:$W/bce_64.onnx"
$Q --act 8 --method Entropy --crop 3 --calib-model "$W/bce_64.onnx" "$W/bce_64.onnx:$A/a8w8_ent_bc.onnx"
# AdaRound (step 2): int8 weights rounded to match each layer's float output (tools/srq/adaround.py)
if [ -n "${ADAROUND_ITERS:-}" ]; then
  ADAROUND_ITERS=$ADAROUND_ITERS python3 -u "$HERE/adaround.py" "$W/f64.onnx" "$CAL" "$W/f64.onnx:$W/ar64.onnx" "$W/f360.onnx:$W/ar360.onnx"
  $Q --act 8  --calib-model "$W/ar360.onnx" "$W/ar64.onnx:$A/a8w8_adaround.onnx"
  $Q --act 16 --calib-model "$W/ar360.onnx" "$W/ar64.onnx:$A/a16w8_adaround.onnx"
fi
# QAT (step 4): self-distillation with the device's fake-quant, exported with the SAME encodings as a8w8_mm (tools/srq/qat.py)
if [ -n "${QAT_STEPS:-}" ]; then
  QAT_STEPS=$QAT_STEPS QAT_CROP=${QAT_CROP:-64} QAT_LR=${QAT_LR:-1e-4} python3 -u "$HERE/qat.py" "$W/f64.onnx" "$A/a8w8_mm.onnx" "$CAL" "$A/a8w8_qat.onnx" | grep -E "step|wrote"
fi
# extra ready-made accuracy candidates (e.g. QAT sweep winners, same W8A8 MinMax encodings): EXTRA_ACC=dir of <id>.onnx
if [ -n "${EXTRA_ACC:-}" ]; then cp "$EXTRA_ACC"/*.onnx "$A/"; fi
# timing models: exactly the app's video models (input size -> 2560x1440); NPU time depends only on the precision
T=$OUT/models/time
for S in 640x360 854x480 960x540 1174x660; do w=${S%x*}; h=${S#*x}
  python3 "$ROOT/tools/fix_model.py" "$SRC" "$T/float-$S.onnx" $h $w 1440 2560 >/dev/null
  $Q --act 16 "$T/float-$S.onnx:$T/a16w8-$S.onnx"
  $Q --act 8  "$T/float-$S.onnx:$T/a8w8-$S.onnx"
done
python3 - "$OUT" <<'PY'
import json, sys, os, time
out = sys.argv[1]
desc = {'a16w8_mm': 'A16W8 MinMax (app today)', 'a8w8_mm': 'W8A8 MinMax', 'a16w8_mm_bc': 'A16W8 MinMax + bias corr.',
        'a8w8_mm_bc': 'W8A8 MinMax + bias corr.', 'a8w8_pct': 'W8A8 Percentile 99.999', 'a8w8_ent': 'W8A8 Entropy',
        'a8w8_ent_bc': 'W8A8 Entropy + bias corr.', 'a8w8_adaround': 'W8A8 AdaRound', 'a16w8_adaround': 'A16W8 AdaRound', 'a8w8_qat': 'W8A8 QAT (same encodings as W8A8 MinMax)'}
desc.update({'qat_mix': 'W8A8 QAT, real + cartoon frames, 1000 steps (sweep B)', 'qat_real': 'W8A8 QAT, real frames, 70% flat crops (sweep F)',
             'qat_mix_long': 'W8A8 QAT, real + cartoon, 1500 steps lr 5e-5 (sweep C)'})
desc = {k: v for k, v in desc.items() if os.path.exists(os.path.join(out, 'models', 'acc', k + '.onnx'))}
cands = [{'id': k, 'desc': v} for k, v in desc.items()] + [{'id': 'float', 'desc': 'float on NPU fp16 (app fallback)', 'backend': 'htp16'}]
tim = []
for s in ['640x360', '854x480', '960x540', '1174x660']:
    w, h = map(int, s.split('x'))
    tim += [{'file': f'a16w8-{s}.onnx', 'backend': 'htp', 'size': [w, h]}, {'file': f'a8w8-{s}.onnx', 'backend': 'htp', 'size': [w, h]},
            {'file': f'float-{s}.onnx', 'backend': 'htp16', 'size': [w, h]}]
json.dump({'build': os.environ.get('GITHUB_SHA', 'local')[:7] + ' ' + time.strftime('%Y-%m-%d'), 'candidates': cands, 'timing': tim},
          open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
PY
# desktop prediction for the same models (ORT CPU on the QDQ graphs); the phone numbers are the ones that count
python3 "$HERE/sim_eval.py" "$A/float.onnx" $(ls "$A"/*.onnx | grep -v float.onnx) | tee "$OUT/sim.txt" | grep -E "MAX|model"
# HTP simulator (onnxruntime-qnn, separate venv): within ~0.1 of the phone
if [ -n "${HTP_PY:-}" ]; then for AR in 79 68; do echo "HTP v$AR"
  HTP_ARCH=$AR "$HTP_PY" "$HERE/htp_eval.py" "$A/float.onnx" $(ls "$A"/*.onnx | grep -v float.onnx) 2>&1 | grep -E "max|rror"; done | tee "$OUT/htp_sim.txt"; fi
cp "$HERE/metrics.py" "$HERE/testset.py" "$HERE/phone/bench.py" "$HERE/phone/srrun.c" "$OUT/"
rm -rf "$W"; ls -la "$OUT" "$OUT/models/acc" "$OUT/models/time"
