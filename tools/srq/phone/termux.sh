#!/data/data/com.termux/files/usr/bin/bash
# Phone bench for the x4v3 4x4 pattern (Termux; S25 Ultra = HTP v79, Snapdragon 888 = HTP v68). Runs every candidate model on the NPU (QNN HTP)
# and the float model on the CPU, measures pattern amplitude, PSNR and NPU time, and writes a report.
#   bash termux.sh [N]   N = how many of the newest camera photos to use as real flat inputs (default 6; 0 = none)
# Take the sky / white wall photos just before running it.
set -e
N=${1:-6}
D=$HOME/srq; mkdir -p "$D/lib"; cd "$D"
REPO=https://github.com/mohamedalanzy30-boop/ai-browser-download
MVN=https://repo1.maven.org/maven2
echo "== 1/5 packages"
pkg install -y python python-numpy python-pillow clang curl unzip >/dev/null
[ -d "$HOME/storage/dcim" ] || { termux-setup-storage; sleep 4; }
echo "== 2/5 bench models (release sr-bench)"
curl -fL --retry 3 -o bench.zip "$REPO/releases/download/sr-bench/srq-bench.zip"
rm -rf bench; unzip -oq bench.zip -d bench
echo "== 3/5 ONNX Runtime 1.29 + QNN 2.42 (same versions as the app)"
[ -s ort.aar ] || curl -fL --retry 3 -o ort.aar "$MVN/com/microsoft/onnxruntime/onnxruntime-android-qnn/1.29.0/onnxruntime-android-qnn-1.29.0.aar"
[ -s qnn.aar ] || curl -fL --retry 3 -o qnn.aar "$MVN/com/qualcomm/qti/qnn-runtime/2.42.0/qnn-runtime-2.42.0.aar"
unzip -oqj ort.aar 'jni/arm64-v8a/libonnxruntime.so' -d lib
unzip -oq ort.aar 'headers/*'
unzip -oqj qnn.aar 'jni/arm64-v8a/libQnnHtp.so' 'jni/arm64-v8a/libQnnHtpV79*' 'jni/arm64-v8a/libQnnHtpV68*' 'jni/arm64-v8a/libQnnSystem.so' 'jni/arm64-v8a/libQnnHtpPrepare.so' -d lib
echo "== 4/5 compile"
RAW=https://raw.githubusercontent.com/mohamedalanzy30-boop/Ai_brawser/claude/project-thread-vr6re8/tools/srq
for f in phone/srrun.c phone/bench.py metrics.py testset.py; do curl -fsSL -o "bench/${f#phone/}" "$RAW/$f"; done  # latest code without rebuilding the models
clang -O2 bench/srrun.c -I headers -L lib -lonnxruntime -Wl,-rpath,"$D/lib" -o srrun
export SRQ_LIB="$D/lib" LD_LIBRARY_PATH="$D/lib" ADSP_LIBRARY_PATH="$D/lib;/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp"
echo "== 5/5 bench (compiling each model for the NPU takes a while, ~5-15 min in all)"
PH=()
if [ "$N" -gt 0 ]; then
  while IFS= read -r f; do PH+=("$f"); done < <(ls -t "$HOME"/storage/dcim/Camera/*.jpg "$HOME"/storage/dcim/Camera/*.JPG 2>/dev/null | head -n "$N")
fi
echo "camera photos used: ${#PH[@]}"
T=$(date +%Y%m%d-%H%M); OUT="$D/out-$T"
python bench/bench.py bench ./srrun "$OUT" "${PH[@]}"
python - "$OUT" "$HOME/storage/downloads/srq-results-$T.zip" <<'PY'
import os, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as z:
    for r, _, fs in os.walk(src):
        for f in fs:
            if not f.endswith('.f32'): z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src))
print('results:', dst)
PY
echo "Send report.txt (or the zip in Downloads) back in the thread."
