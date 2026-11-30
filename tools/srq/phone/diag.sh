#!/data/data/com.termux/files/usr/bin/bash
# Why does the NPU not run from Termux? Run after termux.sh (uses ~/srq). Prints a short diagnosis to paste back.
cd "$HOME/srq" || { echo "run termux.sh first"; exit 1; }
RAW=https://raw.githubusercontent.com/mohamedalanzy30-boop/Ai_brawser/claude/project-thread-vr6re8/tools/srq
curl -fsSL -o bench/srrun.c "$RAW/phone/srrun.c" && clang -O2 bench/srrun.c -I headers -L lib -lonnxruntime -Wl,-rpath,"$HOME/srq/lib" -o srrun || exit 1
echo "== device"; getprop ro.product.model; getprop ro.soc.model; getprop ro.build.version.release
echo "== dsp access"; ls -la /dev/fastrpc-* /dev/adsprpc-smd 2>&1 | head; ls -la /vendor/lib64/libcdsprpc.so /system/lib64/libcdsprpc.so 2>&1
grep -h cdsprpc /vendor/etc/public.libraries.txt /system/etc/public.libraries.txt 2>&1 | head -3
echo "== lib dir"; ls lib
M=bench/models/time/a8w8-640x360.onnx; I=out-diag.f32
python -c "import numpy as np; np.full((1,3,360,640),0.5,np.float32).tofile('$I')"
run() { SRQ_LIB="$HOME/srq/lib" LD_LIBRARY_PATH="$HOME/srq/lib${1:+:$1}" ADSP_LIBRARY_PATH="$HOME/srq/lib;/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp" SRQ_VERBOSE=1 ./srrun "$M" htp "$I" - 3 2>&1 \
  | grep -iE "npu_only_failed|^ok|^fail|qnn|htp|dsp|rpc|skel|stub|backend|error|fail" | grep -viE "node placements|assign" | head -40; }
echo "== run 1 (as the bench)"; run
echo "== run 2 (vendor libs on the path)"; run "/vendor/lib64:/system/lib64"
