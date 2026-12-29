#!/usr/bin/env bash
# Trained weights -> the file the app ships (tools/srq/models/efrlfn-640x360-w8a8.onnx) and what is needed to check it.
#   EFRLFN_WORK=<folder> build.sh weights.safetensors out/
# Calibration: 24 frames of the training films at 640x360 after the same H.264 round trip (no test clip among them).
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); W=$1; O=$2; mkdir -p "$O"; export PYTHONPATH="$H"
python3 - "$O/calib.rgb" <<'P'
import sys
import numpy as np
from common import h264
from prep import read
F = [('tos', t) for t in (40, 90, 150, 210, 260, 310, 360, 410, 440, 640)] + [('ed', t) for t in (60, 140, 220, 300, 380, 460, 540)] + \
    [('glass', t) for t in (40, 90, 140)] + [('cam2', t) for t in (40, 90)] + [('cam3', t) for t in (40, 90)]
np.concatenate([h264(read(f, t, 1, 640, 360, 'scale=640:360:force_original_aspect_ratio=increase:flags=bicubic:in_color_matrix=bt709,crop=640:360'), 18 + i % 3 * 5)
                for i, (f, t) in enumerate(F)]).tofile(sys.argv[1])
P
python3 "$H/../ladder/efrlfn.py" export --weights "$W" --size 640x360 --out "$O/x4.onnx"
python3 "$H/../../fix_model.py" "$O/x4.onnx" "$O/float.onnx" 360 640 1440 2560
# check-160x90: the same integers and encodings at a sixteenth of the size, for npu_check.py (the simulator needs 2 minutes for a 640x360 frame)
python3 "$H/../ladder/efrlfn.py" export --weights "$W" --size 160x90 --out "$O/check-float.onnx"
python3 "$H/../quantize.py" --act 8 --frames "$O/calib.rgb:640x360" --calib-model "$O/float.onnx" \
  "$O/float.onnx:$O/efrlfn-640x360-w8a8.onnx" "$O/check-float.onnx:$O/check-160x90.onnx"
for F in efrlfn-640x360-w8a8 check-160x90; do python3 "$H/../u8_output.py" "$O/$F.onnx"; done
(cd "$O" && sha256sum efrlfn-640x360-w8a8.onnx > efrlfn-640x360-w8a8.onnx.sha256)
ls -l "$O"
