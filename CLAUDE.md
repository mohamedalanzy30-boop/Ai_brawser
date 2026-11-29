# AI Browser (Android, Min-based) — notes for Claude

Reply to Basil in Arabic. Do not build or publish the app (`latest` release) unless he asks.
Supported phones: **Galaxy S25 Ultra (Snapdragon 8 Elite, HTP v79)** and **Snapdragon 888 (HTP v68)** only.

## Video super-resolution (native player) — how it really works (checked in code 2026-11-29)
- Model: Real-ESRGAN `realesr-general-x4v3` (SRVGGNetCompact: 34 conv 3x3, 64 ch, PReLU, last conv 48 ch -> PixelShuffle(4) + nearest 4x of the input).
  ONNX from huggingface.co/CoderViking/realesr-general-x4v3-onnx (CI).
- Runtime: ONNX Runtime 1.29 `onnxruntime-android-qnn` (QNN 2.42) with the QNN EP on the HTP: `backend_path=libQnnHtp.so`, `htp_performance_mode=burst`,
  `htp_graph_finalization_optimization_mode=3`, CPU fallback allowed, compiled context cached in filesDir (`PlayerActivity.kt` `load()`).
- Models: fixed sizes 640x360, 854x480, 960x540, 1174x660 (`tools/fix_model.py`); the NPU returns 2560x1440 directly (AvgPool + Resize appended). Whole frame, no tiles.
- Quantization (CI, `tools/quantize_qnn.py`): **A16W8** (uint16 activations, int8 per-channel weights), QDQ, ORT `quantize_static`, MinMax,
  24 Big Buck Bunny frames at 640x360, ranges measured on a 640x360 proxy of each model. Resize scales kept exact (quantized scales gave a colour cast).
  The app does NOT ship a W8A8 model. If the A16W8 model fails it uses the float model on the HTP in fp16.
- Speed gate: blank-frame test > 55 ms => model not used. While playing: budget = 1000/fps of the video, +15 %, AI off after 1 s over.
- Frame-time budget for this work (Basil, 2026-11-29): **per video, 1000/fps** as in the code; report every method against 24 fps (41.7 ms) and 30 fps (33.3 ms).
- Image path (x4plus) is separate: do not touch it.

## 4x4 checkerboard work (thread "إزالة مربعات ٤×٤", started 2026-11-29)
Goal: pattern amplitude <= 1.0 grey level on all test inputs, PSNR >= 37 dB vs float, within the frame budget, no visible squares in the app (video + image of sky / white wall).
Rules from Basil: every accepted number is measured on the phone; no architecture change without asking; steps in order 0 -> 5, stop at the first that passes.

### Tools (`tools/srq/`)
- `metrics.py`: pattern amplitude (Basil's definition, BT.601 luma, 0..255) and PSNR.
- `testset.py`: 64x64 grey 0.25/0.5/0.75, colour (0.1,0.2,0.4), ramp 0.2->0.8, noise sigma 2/255 (seed 0), plus flattest 64x64 crops of camera photos (after 4x box downscale).
- `quantize.py`: A16W8 / W8A8 with MinMax / Percentile / Entropy; shared encodings between the 64x64 measurement model and the video models.
- `bias_correct.py`: empirical bias correction of the last conv (mean error per 4x4 slot and colour, added to its float bias, then re-quantized).
- `sim_eval.py`: desktop prediction only (ORT CPU running the QDQ graph).
- `build_bench.sh` + `.github/workflows/sr-bench.yml`: builds the candidates and publishes release `sr-bench` (no APK).
- `phone/termux.sh`: one paste in Termux on the phone: downloads ORT 1.29 + QNN 2.42 from Maven Central and `sr-bench`, compiles `phone/srrun.c`
  (ORT C API, QNN HTP / CPU), runs `phone/bench.py`, writes report.txt and a zip in Downloads.
  Phone one-liner: `curl -fsSLo srq.sh https://raw.githubusercontent.com/mohamedalanzy30-boop/Ai_brawser/claude/project-thread-vr6re8/tools/srq/phone/termux.sh && bash srq.sh`

### Numbers
Desktop simulation (ORT CPU, QDQ; calibration on 24 crops of project images because BBB is blocked in the Claude sandbox). **Predictions, not results.**

| method | max amplitude | min PSNR vs float |
|---|---|---|
| float | 0.27 | - |
| A16W8 MinMax (app recipe) | 1.89 | 49.1 |
| W8A8 MinMax | 3.31 | 36.3 |
| A16W8 MinMax + bias corr. last conv | 0.57 | 53.1 |
| W8A8 MinMax + bias corr. | 2.07 | 36.4 |
| W8A8 Percentile 99.999 | 2.89 | 38.9 |
| W8A8 Entropy | 2.29 | 37.9 |

Reading: with 16-bit activations the remaining pattern comes mostly from a per-channel mean error of the last conv; correcting its bias removes most of it.
With 8-bit activations the error depends on brightness, so a single bias fix only halves it.

Same prediction with the app's real calibration (24 Big Buck Bunny frames, CI run b73553f, `sim.txt` in release `sr-bench`):
A16W8 MinMax 1.89, W8A8 MinMax 3.01, A16W8 + bias corr. 1.45, W8A8 + bias corr. 2.56, W8A8 Percentile 2.75, W8A8 Entropy 2.67, W8A8 Entropy + bias corr. 2.56.
So the calibration content decides how much the bias fix helps (0.89 with photo crops vs 1.45 with the cartoon): next round calibrates on real S25 Ultra camera frames (step 2).
Bias correction over all crops (not only flat ones) did nothing with BBB (1.89 -> 1.97), so it is measured on the flattest crops.

On-device numbers: none yet (waiting for the first Termux run).

### Errors / dead ends
- Claude sandbox: Hugging Face CDN, Big Buck Bunny mirrors and download.pytorch.org are blocked; repo1.maven.org rate-limits (use maven-central.storage-download.googleapis.com). The weights .pth from the Real-ESRGAN GitHub release do download.
- ORT histogram calibration (Percentile/Entropy) keeps every activation in memory: 640x360 frames run out of memory (15 GB); use 64x64 crops (`--crop 3`).
