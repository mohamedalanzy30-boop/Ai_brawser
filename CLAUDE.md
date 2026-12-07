# AI Browser (Android, Min-based) — notes for Claude

Reply to Basil in Arabic. Do not build or publish the app (`latest` release) unless he asks.
Supported phones: **Galaxy S25 Ultra (Snapdragon 8 Elite, HTP v79)** and **Snapdragon 888 (HTP v68)** only.

## Modules (Phase 1 of the "adapt to every phone" plan, 2026-12-01, branch claude/project-thread-58y7oc)
- Gradle (android/): `:browser-core` = the app (folder `android/app`, APK name browser-core-*.apk), `:media-engine` (com.aib.media: FrameSource
  `SurfaceTextureSource`, Enhancer `NpuEnhancer`, Presenter `GlPresenter`, `SrPipeline` = old PlayerActivity.Renderer, pure `SrPolicy` + `SelfTestStats`,
  `Npu` = the only place that builds QNN session options), `:shield` (HostLists / UrlCleaner / Stealth), `:data` (ActionLog, Resume, ExitReport, StartGuard, Watchdog), `:ui` (Ui.kt + ic_chevron),
  `:srbench` (SR Bench, moved from tools/srq/benchapp; opens models via `Npu`, ships the same HTP libs as the browser, QNN 2.52).
- Self-test: Settings > التشخيص > «اختبار الذكاء الاصطناعي» = PlayerActivity with extra `selftest` on `assets/selftest/clip360.mp4` (generated testsrc2, 640x360 24 fps 8 s).
  Report: `path:` GPU / NPU 8bit / NPU / NPU fp16, average / worst / p95 ms, 24 and 30 fps verdicts; logcat tag `AIBSelfTest`, `files/selftest.txt`.
  CI job `selftest-emulator` (x86_64 emulator, `-Pabi=x86_64`, no ORT libs => GPU path) starts it with `am start ... --ez aib_selftest true`.
- Frame bridge (Phase 3 step A, measurement only, 2026-12-01): Settings > التشخيص > «قياس جسر الإطارات (تجريبي)» or `--es aib_framebridge <url>`;
  `assets/framebridge.js` (injected only during the run) -> WebMessageListener `AIBFrameBridge` -> `FrameBridgeProbe.kt` (NpuEnhancer 640x360 + GL upload proxy),
  pure `FrameBridgeStats` (verdict); logcat `AIBFrameBridge`, `files/framebridge.txt`; doc + phone steps `tools/framebridge/README.md`. Not measured on a phone yet.
- Release: R8 + shrink, not debuggable, signed only from secrets RELEASE_KEYSTORE_BASE64 / RELEASE_KEYSTORE_PASSWORD / RELEASE_KEY_ALIAS / RELEASE_KEY_PASSWORD
  (Basil chose a NEW key 2026-12-01: the old debug.keystore is public). `latest` stays the debug APK until Basil asks; switching to the release key needs one uninstall.
- Local build in the Claude sandbox works: SDK from dl.google.com (cmdline-tools -> /home/user/sdk), Gradle 9.9.3, Maven Central via the googleapis mirror (init script).

## App shell, crash detection, UX (2026-12-07, thread "تنظيف وتحديث المتصفح", branch claude/project-thread-3laymi; nothing tested on a phone yet)
- Brand: logo `docs/logo.png` (Basil's image) -> `tools/brand/make_icons.py` makes the adaptive / round / monochrome launcher icons and
  `assets/brand/logo.webp`; background navy `#0F1525` (`Ui.BG`, `colors.xml`, `Theme.AIB`, Android 12+ splash in `values-v31`). Accent blue `#3DA5F0`, AI violet `#A27BF5`, `Ui.BRAND` gradient.
- `AibApp` (Application, full class name in the manifest): ActionLog + crash handler, `StartGuard` (2 crashes within 15 s of start => safe start:
  the last page stays asleep in its tab, a new start-page tab opens), `ExitReport`, `Watchdog` (main thread silent 5 s => FREEZE entry with its stack).
  Next start shows a snackbar for CRASH / FREEZE entries (`ActionLog.severeSince`, pref `crashSeen`).
- Start page `https://appassets.min.local/start` (`StartPage.kt`, built per load, served by shouldInterceptRequest; thumbnails `/thumb/<md5>.jpg` only
  for a Referer that is the start page; `aib:edit` opens the address bar). `History.kt` (history + thumbnails), `ErrorPage.kt`, `Saver.kt` (blob:/data: downloads via MediaStore).
- ✨ button = page menu (`showMenu`, `Ui.actionGrid`); long press = settings. Address suggestions (`updateSuggestions`), find in page (`showFind`),
  `Ui.snack` (snackbars, «تراجع» for closed tabs), welcome sheet once (pref `welcomed`), per-site desktop mode (`SitePolicy.desktop`, json "dt", desktop
  Chrome UA + UserAgentMetadata mobile=false), navigator.share polyfill (`SHARE_JS`), target=_blank links -> new tab, blocked cross-site pop-up -> «فتح».
- Lint is clean and runs in CI (37 errors fixed, e.g. getInsets(Type) crashed below Android 11 -> `Ui.bars` / `Ui.consumed`; pop-up WebViews had no onRenderProcessGone).
- UI harness: `SEED=1 TAG=x gradle test` in tools/ui-harness; it skips AibApp (stub) and needs every new drawable id in `stubs/com/aib/browser/R.java`.

## Phase 2 (device profile, heat governor, NPU packs; 2026-12-01, none of it tested on a phone yet)
- `media-engine`: `HtpMap` (SoC/board -> HTP 68/69/73/75/79, unknown 0), `DeviceProfile` (+ encode/decode) / `DeviceProfiles` (filesDir/device_profile.txt,
  re-measured when versionCode, Build.FINGERPRINT or the pack changes; neural ms filled by the player's load test, kept only if thermal < MODERATE),
  `Governor` (pure) + `ThermalWatch`, `PackCatalog` / `PackInstaller` (pure JVM, Range resume, SHA-256) / `Packs` (filesDir/packs/V<htp>/{lib,model}).
- Player: htp 0 (and not an old "qcom" phone) => GPU without loading ORT; sizes the profile measured > 55 ms start as SLOW (`SrPolicy.SKIP_KNOWN_SLOW`);
  governor modes in Settings (prefs "enhance" `srMode` 0/1/2); BEST steps down at SEVERE (`Governor.BEST_STEPS_DOWN_AT_SEVERE`, ask Basil). Self-test bypasses both.
- Packs only with `-Ppacks=true -PpacksList=packs.txt` (`tools/packs/build_packs.py`); default build unchanged. CI uploads `npu-packs` + `ai-browser-lean-apk`
  artifacts only; the app downloads from release `npu-packs-<run>` (not created). Sizes 2026-12-01: lib-only pack 42.6-42.9 MB, lean release APK 20.4 MB vs 70.3 MB
  (both without the page model and video models). SR Bench button «اختبار تحميل مكتبات NPU من مجلد التطبيق» (`LibDirTestActivity`, process :libtest) = the experiment.

## Phase 5 (browsing) and Phase 4 (model ladder), 2026-12-01
- Phase 5: `TabManager` (+ pure `TabList` in `:data`, live-page limit), `BookmarkList` (`:data`), `SitePolicy` registry (`:shield`, per-site switches + camera/mic/location
  ASK by default via `PermissionGate`), «الموقع لا يعمل؟» = `SitePolicy.relaxed()`, data saver = 360p only if `MediaGlue.realtime360` (DeviceProfile.realtime(640,360)).
- Phase 4: `tools/srq/ladder/` (students `unshuf720` 1280x720 pixel-unshuffle, `lite`/`lite_s` 854x480/960x540; distill/export/qat_ladder/eval, `run_all.sh`, Arabic README).
  Basil trains on his GPU -> `ladder-pack.zip` in release `sr-ladder` -> sr-bench workflow `ladder_release`. Only toy CPU runs so far; app does not use them.
  PReLU slopes are quantized (8-bit) in the W8A8 QDQ models; `qat.py` trains with float slopes, `qat_ladder.py` with the quantized ones.
- PRs (stacked, merge in order): #17 phase 1, #18 phase 2, #19 phase 3A, #20 phase 5, #21 phase 4.
- **Strong ladder recipe (2026-12-02, PR #23 branch):** `PRESET=strong` = teacher Real-ESRGAN x4plus (`net.RRDBNet`, on the 2nd GPU via a replay
  buffer `distill.TeacherFeed`, reuse <= 8 with dihedral aug), 70 % JPEG q30-90 inputs (teacher sees the same), FFT L1 0.05, RepConv branches
  (`models.RepConv`, fused in `from_checkpoint`; `test_ladder.py` checks the merge), 150k steps, QAT 6000 @ 5e-5. CPU end-to-end tested (toy).
- **Kaggle** (account `basil64`, token in ~/.kaggle/access_token of the session only; environment `Ai_brawser` allows www.kaggle.com, api.kaggle.com,
  storage.googleapis.com): `tools/srq/ladder/kaggle/push.sh` (KUSER=basil64, KAGGLE=<cli>). First smoke run 2026-12-02: NO GPU and NO internet =
  the account's phone number is not verified; **Basil refuses phone verification (2026-12-03)** => Kaggle dropped (folder deleted 2026-12-07).
- **Colab instead (Basil's choice 2026-12-03):** `tools/srq/ladder/colab/train.ipynb` (T4, PRESET=strong, checkpoints + pack in Drive
  `MyDrive/aib-ladder/out`, Run all again = resume; run_all.sh skips models with `$OUT/<m>/.done`). Basil runs it; Claude cannot drive Colab.
  Hugging Face Jobs (account Basil287282, not Pro) would be paid: offered, not chosen.
- 2026-12-07: first Colab run got 0 films (Google gtv-videos-bucket now "Access denied") -> notebook downloads Blender films from
  download.blender.org + test-videos.co.uk / samplelib clips and stops if none; BRANCH = ccr-7a282fa1-73rfr9.

## Video super-resolution (native player) — how it really works (checked in code 2026-11-29)
- Model: Real-ESRGAN `realesr-general-x4v3` (SRVGGNetCompact: 34 conv 3x3, 64 ch, PReLU, last conv 48 ch -> PixelShuffle(4) + nearest 4x of the input).
  ONNX from huggingface.co/CoderViking/realesr-general-x4v3-onnx (CI).
- Runtime: ONNX Runtime 1.29 `onnxruntime-android-qnn` (+ qnn-runtime 2.52) with the QNN EP on the HTP: `backend_path=libQnnHtp.so`, `htp_performance_mode=burst`,
  `htp_graph_finalization_optimization_mode=3`, CPU fallback allowed, compiled context cached in filesDir (`media-engine` `NpuEnhancer.load()`, options in `Npu.kt`).
- Models: fixed sizes 640x360, 854x480, 960x540, 1174x660 (`tools/fix_model.py`; **since 2026-12-02 the APK ships only 640x360 W8A8 QAT + A16W8**:
  the other sizes and the fp16 copies never passed the 55 ms gate on the phone, ~24 MB; fp16 kept only if both quantized copies fail in CI); the NPU returns 2560x1440 directly (AvgPool + Resize appended). Whole frame, no tiles.
- Quantization (CI, `tools/quantize_qnn.py`): **A16W8** (uint16 activations, int8 per-channel weights), QDQ, ORT `quantize_static`, MinMax,
  24 Big Buck Bunny frames at 640x360, ranges measured on a 640x360 proxy of each model. Resize scales kept exact (quantized scales gave a colour cast).
  **Since 2026-11-30 (release `latest` 20:50 UTC, run 46508190606, branch claude/project-thread-vr6re8):** the app also ships `*-w8a8qat.onnx` per size
  (CI: `tools/srq/quantize.py --act 8`, then `tools/srq/transplant.py` copies the integers + encodings of `tools/srq/models/x4v3-w8a8-qat-64.onnx`),
  tried first (backend "npu-w8a8", status "NPU 8bit"), then A16W8, then fp16. The manifest now declares `libcdsprpc.so`. Not yet on main (PR #8).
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
- `sim_eval.py`: desktop prediction only (ORT CPU running the QDQ graph).
- `build_bench.sh` + `.github/workflows/sr-bench.yml`: builds the candidates and publishes release `sr-bench` (no APK).
- **Deleted 2026-12-07 (rejected or replaced; history in git, commit caf3d93):** `bias_correct.py`, `bias_apply.py`, `htp_bias.py`, `adaround.py`,
  `texture_eval.py`, `phone/` (Termux bench: the NPU is unreachable from Termux, SR Bench replaced it), `ladder/kaggle/`, workflows `sr-qat-sweep.yml` /
  `sr-qat-report.yml`. The numbers below still name them.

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

### On-device numbers (Galaxy S25 Ultra SM8750, Android 17, SR Bench app, models b73553f, 2026-11-30 11:04)
Accuracy on the HTP (64x64 inputs, max over grey25/50/75, colour, ramp; target amp <= 1.0, PSNR >= 37):

| candidate | max amp | min PSNR (synthetic) |
|---|---|---|
| float on HTP fp16 | 0.29 | 76 |
| A16W8 MinMax (browser today) | **1.96** | 49.5 |
| W8A8 MinMax | 2.17 | 37.8 |
| A16W8 + bias corr. (flat crops) | 1.44 (greys 0.74-0.84, colour 1.38, ramp 1.33) | 50.5 |
| W8A8 + bias corr. | 2.08 | 37.7 |
| W8A8 Percentile 99.999 | 2.25 | 41.9 |
| W8A8 Entropy | 2.80 | 38.4 |
| W8A8 Entropy + bias corr. | 2.02 | 38.6 |

NPU time per frame, output 2560x1440 (median of 20; includes input Q / output DQ on the CPU):

| size | A16W8 | W8A8 | float fp16 |
|---|---|---|---|
| 640x360 | 55.1 | **25.7** | 78.9 |
| 854x480 | 144.6 | 64.2 | 156.8 |
| 960x540 | 196.4 | 62.5 | 206.0 |
| 1174x660 | 397.2 | 82.8 | 311.2 |

=> Step 0 confirmed (1.96 > 1.0). 16-bit activations on the whole network never fit a 24 fps budget (step 3 full w8a16 is out on speed);
W8A8 fits only 360p. The HTP simulator (below) predicted 1.95 / 2.03 / 1.37 for the first three: close enough to iterate on the desktop.

### HTP simulator diagnosis and step 2/3 attempts (2026-11-30, predictions until measured on the phone)
- Where the pattern comes from on the HTP: A16W16 0.24, A16W8 1.95, W8A8 2.03 => 8-bit **weight** rounding, mostly layers 17-33
  (16-bit weights on 17-33 -> 1.01, on 0-16 -> 1.66, on the first 4 -> 1.84). W8A16 (int16 weights, uint8 act) is refused by the HTP (layout error).
- Bias correction measured on the HTP output: W8A8 2.70 (worse), A16W8 1.44.
- AdaRound (`adaround.py`, CI 300 iters, build 5011558): **A16W8 0.57 / PSNR 56.8** (passes accuracy, but A16W8 is too slow above 360p), W8A8 2.36 (8-bit activations undo it).
  AdaRound with W8A8 activation fake-quant in the loop (30 iters): 3.13, worse.
- Mixed precision: AdaRound(300) + uint16 activations on the last 17 layers, rest W8A8: **1.02** / PSNR 44.3; last 8 layers: 1.99. Phone timing not measured yet.
- **QAT (`qat.py`, step 4) — first method that passes in the simulator.** Key finding: HTP v79 fuses Conv+PReLU (the conv output before a PReLU is not
  requantized), v68 does not (same numerics as ORT CPU); the student must model both (QAT_FUSE=both). With fused-only fake-quant: v79 0.89 but v68 1.31;
  without the fusion model (= ORT CPU) QAT fixed the CPU prediction (2.42 -> 0.59) but not the HTP (1.56).
  600 steps, 64x64 crops of Basil's camera video + flat synthetic crops (gentle and steep ramps), lr 1e-4, phase weight 3, same encodings as W8A8 MinMax:
  **HTP sim v79 0.58 / PSNR 40.6, v68 0.89 / PSNR 39.3** (W8A8 MinMax: 2.03 / 2.89). Speed = W8A8 (same graph). To be confirmed on the phone.
- CI build c9efdb6 (QAT 600 steps on the 24 BBB frames, release `sr-bench`, candidate `a8w8_qat`): **HTP sim v79 0.50 / PSNR 41.4, v68 0.66 / 39.5.** Waiting for the phone run.
- QAT speed: the first 128x128 run is ~5 s/step on the 4-core sandbox (200 steps did not finish in 25 min); use QAT_CROP=64 locally, long runs in CI.
- Camera data: Basil's video (HDR10 720p, sky + power pylon) tonemapped to SDR, 48 frames 640x360 = `cam.rgb` (calibration / QAT data / flat test crops).

### On-device, models c9efdb6 (S25 Ultra, SR Bench, 2026-11-30 18:10 local)
Synthetic max amp / min PSNR: a8w8_qat **0.51 / 41.3** (greys 0.18-0.36, colour 0.20, ramp 0.51) — first W8A8 that passes on the phone on synthetic inputs;
a16w8_adaround 0.43-0.59 / 56.9; a16w8_mm 1.96; a8w8_mm 2.17; others as before.
Camera crops (1 small sky photo, crops NOT flat: std 42 / 56): float itself 0.66 / 0.68 (content leaks into the metric); a8w8_qat 1.10 / 0.97, PSNR **32.0** / 34.2;
every W8A8 is 32.8-35.0 dB there, A16W8 37.0, a16w8_adaround 44.8. => QAT fails PSNR >= 37 on real texture: next round weights L1 on real frames more.
Timing (ms, median): a8w8 360p 22.7 (fits 30 fps), 480p 63.8, 540p 61.3, 660p 84.0 (too slow for 24 fps); a16w8 53 / 140 / 190 / 382 (660p compile 1912 s!); float 73 / 147 / 194 / 309.
HTP sim on 64x64 crops of cam.rgb (flat std<1 / medium std 5 / textured std 73), PSNR vs float: a8w8_mm 37.2 / 36 / 30.7, a16w8_mm 49 / 43 / 33,
CI a8w8_qat (BBB-trained) 42 / 38 / 28.3 (textured amp 3.2, worse), cam-trained qatc600 42 / 36 / 30.2 (textured amp 1.3-2.0).
=> PSNR >= 37 on heavily textured crops is not reached even by the app's A16W8; QAT data must include real texture (training on BBB only hurt it).
QAT on cam+BBB frames, QAT_FLAT 0.3, 800 steps (local): worse (sim v79 1.89, v68 1.68, textured PSNR 25.8) — dropped; c9efdb6 a8w8_qat stays the best.
The torch fake-quant matches the HTP amplitudes but not pixel for pixel (mean |diff| 2-4.5 grey levels), so textured-PSNR gains in training do not transfer reliably.
Asked Basil (2026-11-30 19:30) whether PSNR >= 37 applies only to flat / near-flat inputs (recommended) or to all images.
QAT sweep on GitHub (`sr-qat-sweep.yml`, run 46463483066; results via `sr-qat-report.yml` because artifacts are not downloadable from the sandbox).
Real data = public sample clips (jellyfish, samplelib); held-out = samplelib sample-20s (no truly flat area: flattest std 24). HTP sim, synthetic max amp v79/v68, held-out min PSNR flat/med/tex (v79):
| id | setting | v79 | v68 | held-out PSNR |
|---|---|---|---|---|
| A | BBB only, 600 st (= phone a8w8_qat) | 0.47 | 0.79 | 32.8 / 27.2 / 29.5 |
| **B** | real+BBB, 1000 st | 0.81 | 0.51 | **36.1 / 30.4 / 32.4** |
| D | real+BBB, phase weight 1 | 1.02 | 0.95 | 34.9 / 29.0 / 31.4 |
| E | real+BBB, encodings calibrated on real+BBB | 0.84 | 0.73 | 34.6 / 29.2 / 32.1 |
| **C** | real+BBB, 1500 st, lr 5e-5 | **0.44** | **0.43** | **35.9 / 31.5 / 33.6** (best overall) |
| F | real only, 70% flat synthetic | 0.61 | 0.81 | 34.0 / 28.8 / 31.8 (lowest real-crop amp) |
B, C, F go to the phone as `qat_mix`, `qat_mix_long`, `qat_real`; A replaces the in-build QAT as `a8w8_qat` (sr-bench build 2026-11-30 ~22:00).
**On-device, models 6500a65 (S25 Ultra, SR Bench, 2026-11-30 23:19 local) — accuracy target MET on the phone:**
| candidate | max amp | min PSNR | camera crop (sky, std 19.5) amp/PSNR |
|---|---|---|---|
| **qat_mix_long (sweep C)** | **0.42** | **42.3** | 0.38 / 42.9 |
| a8w8_qat (A) | 0.47 | 41.0 | 0.47 / 42.2 |
| qat_mix (B) | 0.82 | 41.9 | 0.66 / 43.0 |
| qat_real (F) | 0.93 | 41.9 | 0.93 / 43.0 |
| a16w8_mm (browser today) | 1.99 | 48.8 | 1.99 / 48.8 |
| float (CPU) | 0.31 | - | 0.31 |
Timing a8w8 (same graph as every QAT model): 360p 24.7 ms (fits 24 and 30 fps), 480p 63.5, 540p 61.5, 660p 82.4 (do not fit).
=> Chosen: **W8A8 QAT, sweep C** (step 4). Not yet done: in-app test (needs a browser build: W8A8 QAT video models + libcdsprpc manifest line), v68 phone check.
The fastrpc "open_shell ... Permission denied" lines in the placement log are benign (compile > 0 s, ms per frame, "all NPU").

### Errors / dead ends
- **Termux cannot use the NPU**: `/dev/fastrpc-cdsp: Permission denied` (SELinux), QNN silently falls back to the CPU. Use the SR Bench app (`android/srbench`, module `:srbench` of the browser build, opens models via `:media-engine` `Npu`; release `sr-bench-apk`).
- **An app needs `<uses-native-library android:name="libcdsprpc.so" android:required="false"/>`** (targetSdk 31+), otherwise fastrpc is refused
  and ORT runs every node on the CPU without an error (seen: compile 0.0 s, seconds per frame). **The browser's manifest lacks it too**, so its NPU path never ran on the phone.
- "PART" in the bench with QNN working = only the input QuantizeLinear and output DequantizeLinear on the CPU (normal for QDQ models).
- HTP simulator on the desktop: `pip install onnxruntime-qnn` (2.8.0, ORT 1.32 plugin EP, Linux x86) in a venv; register with
  `ort.register_execution_provider_library`, `htp_arch=79`. Matches the phone within ~0.1 grey level.
- Claude sandbox: Hugging Face CDN, Big Buck Bunny mirrors and download.pytorch.org are blocked; repo1.maven.org rate-limits (use maven-central.storage-download.googleapis.com). The weights .pth from the Real-ESRGAN GitHub release do download.
- ORT histogram calibration (Percentile/Entropy) keeps every activation in memory: 640x360 frames run out of memory (15 GB); use 64x64 crops (`--crop 3`).
