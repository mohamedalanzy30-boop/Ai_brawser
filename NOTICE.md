# NOTICE: third-party components of AI Browser

هذا الملف يسرد كل جزء من طرف ثالث يشحنه التطبيق في الـAPK أو ينزّله أثناء التشغيل، مع نسخته واستعماله ومصدره ورخصته والمكان الذي قُرئت منه الرخصة.
هو جرد وقائعي وليس استشارة قانونية: كل ما لم أستطع تأكيده مكتوب صراحةً «غير مؤكَّد» ولم يُخمَّن.
نصوص الرخص الكاملة في الروابط المذكورة، وفي ملفات الرخص داخل الحزم نفسها حيث ذُكر ذلك.

Audit date: 2026-12-18, repository HEAD at the time of writing. Scope: the `releaseRuntimeClasspath` of `:browser-core`
(`android/gradlew -p android :browser-core:dependencies --configuration releaseRuntimeClasspath`), the files the CI workflow
`.github/workflows/android.yml` adds to the APK, the app's assets, and what the app downloads. "POM" below means the `<licenses>`
element of the artifact's `.pom` in `~/.gradle/caches/modules-2/files-2.1/<group>/<artifact>/<version>/` (this audit's Gradle cache).
This repository's own code is proprietary (`LICENSE`: "Copyright (c) 2026 the AI Browser author. All rights reserved.").

## 1. Shipped in the APK

### 1.1 Native / ML runtime (arm64-v8a)

| Component | Version | Used for | Source | License | Verified from |
|---|---|---|---|---|---|
| ONNX Runtime Android with QNN EP (`com.microsoft.onnxruntime:onnxruntime-android-qnn`; `libonnxruntime.so`, `libonnxruntime4j_jni.so`, Java classes) | 1.29.0 | Runs the super-resolution model on the Qualcomm NPU | https://github.com/microsoft/onnxruntime | MIT | POM ("MIT License"); `LICENSE` of the repo at tag v1.29.0 ("MIT License, Copyright (c) Microsoft Corporation"). The AAR has no license or notice file; its `classes.jar` carries `META-INF/LICENSE-1DS` (Apache-2.0 text, Microsoft telemetry code), which ends up in the APK |
| ONNX Runtime third-party code (inside `libonnxruntime.so`) | 1.29.0 | Compiled into the library above | https://github.com/microsoft/onnxruntime/blob/v1.29.0/ThirdPartyNotices.txt | Various (BSD-3, Apache-2.0, MIT, Boost, others; the file also has Intel MKL's Intel Simplified Software License, LGPL wording and Open MPI) | Read the file's headings; **which of them are in the Android QNN build was not determined** |
| Qualcomm QNN runtime (`com.qualcomm.qti:qnn-runtime`; in the APK: `libQnnHtp.so`, `libQnnHtpPrepare.so`, `libQnnSystem.so`, `libQnnHtpV68Stub.so`, `libQnnHtpV68Skel.so`, `libQnnHtpV79Stub.so`, `libQnnHtpV79Skel.so`) | 2.52.0 | HTP (Hexagon NPU) backend | https://www.qualcomm.com (artifact is on Maven Central; POM scm is `https://not_public`) | proprietary: Qualcomm "AI Stack License" ("TERMS AND CONDITIONS OF USE", QTI Proprietary/Confidential); the POM names it "Qualcomm AI Hub Model License" | `LICENSE.pdf` (147,577 bytes) and `NOTICE.txt` (130,445 bytes) at the root of `qnn-runtime-2.52.0.aar`; POM `<licenses>` URL `https://softwarecenter.qualcomm.com/api/download/software/licenses/ai_model_hub/v1/LICENSE.pdf` (not fetched, host not allowed). Neither file is copied into the APK (listing of `browser-core-release-unsigned.apk`: only `META-INF/LICENSE-1DS` of that kind) |

### 1.2 Java / Kotlin libraries (all Apache-2.0)

Verified from: POM `<licenses>` = "The Apache Software License, Version 2.0" / "Apache License, Version 2.0" / "Apache-2.0" for every row.
Version = the one resolved in `releaseRuntimeClasspath`. Apache-2.0 asks for the license text and any NOTICE of the library to travel with
redistributions (section 4); none of these artifacts' POMs mention a NOTICE.

| Component | Version | Used for | Source |
|---|---|---|---|
| `org.jetbrains.kotlin:kotlin-stdlib` (+ `org.jetbrains:annotations` 13.0) | 2.5.0 | Kotlin runtime | https://github.com/JetBrains/kotlin ; https://github.com/JetBrains/java-annotations |
| `androidx.webkit:webkit` | 1.18.0 | WebView features: proxy override, profiles, script injection, service-worker interception | https://developer.android.com/jetpack/androidx/releases/webkit |
| `androidx.swiperefreshlayout:swiperefreshlayout` | 1.2.0 | Pull to refresh | https://developer.android.com/jetpack/androidx/releases/swiperefreshlayout |
| `androidx.media3:media3-exoplayer`, `-exoplayer-hls`, `-exoplayer-dash`, `-common`, `-container`, `-datasource`, `-database`, `-decoder`, `-extractor` | 1.11.1 | Native video player (hardware decoding, HLS, DASH) | https://github.com/androidx/media |
| `androidx.exifinterface:exifinterface` | 1.3.6 | Media3 dependency | https://developer.android.com/jetpack/androidx/releases/exifinterface |
| `androidx.core:core` 1.1.0, `androidx.annotation:annotation` (+`-jvm`) 1.8.1, `annotation-experimental` 1.3.1, `androidx.lifecycle:lifecycle-runtime`/`-common` 2.0.0, `androidx.arch.core:core-common` 2.0.0, `androidx.versionedparcelable` 1.1.0, `androidx.collection` 1.0.0, `androidx.interpolator` 1.0.0, `androidx.concurrent:concurrent-futures` 1.2.0 | as listed | AndroidX transitive dependencies | https://developer.android.com/jetpack/androidx |
| `org.jspecify:jspecify` | 1.0.0 | Nullness annotations | https://github.com/jspecify/jspecify |
| `com.google.guava:guava` 33.3.1-android, `failureaccess` 1.0.2, `listenablefuture` 9999.0-empty-to-avoid-conflict-with-guava | as listed | Media3 dependency | https://github.com/google/guava |

Guava's own POMs have no `<licenses>`; the license is read from their parent POMs `guava-parent` 33.3.1-android / 26.0-android in the same cache (Apache-2.0).
R8 shrinks the release build, so not every class above is necessarily in the final dex.

### 1.3 Files the CI adds to the APK (`.github/workflows/android.yml`, step "NPU models into app assets")

| File(s) in `assets/` | What / version | Used for | Source | License | Verified from |
|---|---|---|---|---|---|
| `model/lsdir-640x360-w8a8.onnx` | 4xLSDIRCompactC3 (SRVGGNetCompact x4, 18 convolutions, 64 channels): the published weights, changed by `tools/srq/lsdir/build.py` for the NPU: fixed size, channels rescaled against each other, 8-bit weights, 8-bit and 16-bit activations, 8-bit input and output, then adjusted on film frames and flat colours so that no faint 4x4 pattern shows (the films are listed under "Media / test content" below). The file is in this repository (`tools/srq/models/`, SHA-256 next to it) | NPU video super-resolution | https://huggingface.co/Phips/4xLSDIRCompactC3 (version and SHA-256 pinned in `tools/srq/candidates.py`) | CC BY 4.0, by Philip Hofmann | The model card on Hugging Face (`license: cc-by-4.0`) |
| `adhosts.txt` | Domain list merged at build time from StevenBlack/hosts, HaGeZi `pro-onlydomains.txt`, EasyPrivacy and Liste AR `\|\|domain^` rules | Ad / tracker blocking | see section 2 for each list | MIT + GPL-3.0 + CC BY-SA 3.0 + GPL-3.0/CC BY-SA 3.0 dual (EasyPrivacy), merged into one file | see section 2 |
| `adulthosts.txt` | HaGeZi `nsfw-onlydomains.txt` | Optional adult-site filter (off by default) | https://github.com/hagezi/dns-blocklists | GPL-3.0 | `LICENSE` in the repo (GNU GPL v3 text) and the README ("The Lists are published under the GNU General Public License v3.0") |

### 1.4 Assets in the source tree (`android/app/src/main/assets/`)

| File | Origin | License |
|---|---|---|
| `engine.js`, `tapguard.js`, `webrtc_guard.js`, `cookies.js`, `framebridge.js`, `rtcleak.html` | Written for this project (no third-party header; git history starts at the app's first commits) | Project's own (proprietary) |
| `surrogates/adblock-detect.js`, `adsbygoogle.js`, `analytics.js`, `gpt.js`, `ima3.js` | Headers say "Stand-in for ..." (FuckAdBlock, AdSense, GA, GPT, IMA). Added in commit 6579b32 as "silent stand-ins". They are short re-implementations of public API names; no uBlock Origin, DuckDuckGo or AdGuard header or text was found (`grep -ri ublock\|adguard` in `android/` only hits unrelated search-engine labels) | Project's own; the names FuckAdBlock, AdSense, IMA are third-party trademarks/APIs only |
| `brand/logo.webp` (+ launcher icons in `res/mipmap-*` and `res/drawable/ic_launcher_monochrome.xml`, `docs/logo.png`) | The owner's logo, redrawn as layers for this project (`tools/brand/foreground.png`, `background.png`), processed by `tools/brand/make_icons.py` | Owner's |
| `licenses/index.html`, `licenses/*.txt` | The app's licenses page (Settings > حول > «تراخيص المصادر المفتوحة», `Licenses.kt`) and the full texts it shows: Apache-2.0, GPL-3.0 (HaGeZi's copy), MIT of ONNX Runtime and of StevenBlack/hosts, ONNX Runtime's `ThirdPartyNotices.txt` (tag v1.31.1) and the QNN AAR's `NOTICE.txt`, each copied unchanged from the source named in this file | Each text under its own terms; the page is the project's own |
| `selftest/clip360.mp4` | 8 s, 640x360, H.264, generated test pattern (commit 1867d09: "built-in 360p clip (generated test pattern)"). Not a film excerpt | Project's own; no credit needed |
| `res/drawable/ic_*.xml` (24 vector icons) | Plain paths, no source header, no recorded origin | Project's own as far as the repository shows (origin of the shapes not documented) |

## 2. Downloaded by the app at run time

| What | From | Kept as | License | Verified from |
|---|---|---|---|---|
| Ad / tracker host list: StevenBlack `hosts` | `https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts` (`Blocking.kt` `listSources`) | `files/adhosts.txt` (weekly refresh when not metered) | MIT, "Copyright © 2026 Steven Black" | `license.txt` on master |
| HaGeZi Pro list | `https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/pro-onlydomains.txt` | same file | GPL-3.0 | `LICENSE` (GPL v3 text) and README on main |
| EasyPrivacy | `https://easylist.to/easylist/easyprivacy.txt` | same file | Dual: GPL-3.0 or later, **and** CC BY-SA 3.0 Unported or later (use under either); attribute "The EasyList authors (https://easylist.to/)" | `pages/licence.html` of `easylist/easylist.github.io` on master (the source of easylist.to/pages/licence.html): "the contents of the EasyList repository … is dual licensed under the GNU General Public License version 3 … and Creative Commons Attribution-ShareAlike 3.0 Unported"; it names EasyPrivacy among its own lists |
| Liste AR | `https://raw.githubusercontent.com/easylist/listear/master/Liste_AR.txt` | same file | CC BY-SA 3.0 (`https://creativecommons.org/licenses/by-sa/3.0/`) | Repo `README.md` ("License: creativecommons.org/licenses/by-sa/3.0") and the list's own header "Licence : https://creativecommons.org/licenses/by-sa/3.0/" |
| NPU model pack (optional, user taps "extra NPU models") | `NPU_PACK_URL` = `https://github.com/mohamedalanzy30-boop/Ai_brawser/releases/download/npu-packs-<run>/` (`PackInstaller`), SHA-256 checked | App files | Contents = the video model of the APK at bigger sizes (CC BY 4.0). `tools/packs/students.txt` is empty today, so **no pack is published and none is downloadable yet**. The "full" packs that hold Qualcomm HTP libraries are built as workflow artifacts only (`android.yml`: "never a release") | `tools/packs/build_packs.py`, `android.yml` |

Other network use that does not store third-party content: Google/DuckDuckGo/Startpage search (user navigation), WebView Safe Browsing, and a connectivity probe `https://cp.cloudflare.com/generate_204` in the proxy test (`ProxyJava.kt`). The Android System WebView (Chromium) is the device's, not shipped.

## 3. In this repository's own code

- **Min browser** (https://github.com/minbrowser/min, Apache-2.0, `package.json` author PalmerAL, version 1.35.7 in the copy found): the first Android-era commits say "Min fork prototype" (bad94cf, 2026-11-12) and added a full copy under `desktop-min-prototype/` (with its `LICENSE.txt` Apache-2.0, `ext/abp-filter-parser-modified`, Readability, `easylist+easyprivacy-noelementhiding.txt`, public-suffix list). That directory was **deleted in commit 90ebf57** ("remove unused features"); `git ls-tree -r HEAD` has no `desktop-min-prototype`, no Min files and no Min license header. The Android app (`MainActivity.kt` first written in 3ab2c2d) is Kotlin/WebView code, not Min's Electron/JavaScript. What remains are names only (`appassets.min.local`, `window.__minEnhanceSet`). The code stays in git history, so anyone with the repository's history has Min's files under Apache-2.0. A line-by-line proof that no Min snippet was retyped is not possible from here.
- **Real-ESRGAN / BasicSR code**: `tools/srq/net.py` re-implements `SRVGGNetCompact` and `RRDBNet` ("same layout as xinntao/Real-ESRGAN", "xinntao/BasicSR layout and parameter names") in PyTorch so that official weights load. It has no copyright header. The layer layout/parameter names follow BSD-3 code (Real-ESRGAN, Copyright (c) 2021 Xintao Wang; BasicSR is Apache-2.0, not verified here). Not shipped in the APK.
- **EfRLFN** (`tools/srq/ladder/efrlfn.py`): re-implementation with "the same layer names as the official code"; its docstring says the official repo is MIT. The repo's `LICENSE` reads "MIT License, Copyright (c) 2026 MSU Graphics & Media Lab" (read from GitHub). No code was found copied verbatim; no weights are in this repository. Not shipped.
- **Other models in git**: `tools/srq/models/x4v3-w8a8-qat-64.onnx` (derived from x4v3, BSD-3; **its training/calibration data is not documented in the repo**), `android/media-engine/src/test/resources/meta-props.onnx` (a test file).
- No fonts, no sound files and no third-party images are in the app sources (checked with `git ls-files`).

## 4. Development and CI only (not shipped)

- Gradle 9.9.4 (Apache-2.0), Android Gradle Plugin 9.5.3, Kotlin Gradle plugin 2.5.0, R8, lint
- JUnit 4.13.2 (EPL-1.0), `org.json:json:20260814` (JSON license) for unit tests, Robolectric 4.13 (MIT) in `tools/ui-harness`
- Playwright 1.63.0 (Apache-2.0) in `engine-tests`, `npm`
- Python tools: PyTorch, onnx, onnxruntime 1.29.0, numpy, Pillow, imageio-ffmpeg (bundles an ffmpeg binary), used by `tools/` and CI only
- GitHub Actions (checkout, setup-java/node/python, upload/download-artifact, gradle/actions, CodeQL, android-emulator-runner), ffmpeg on the CI runner
- Big Buck Bunny frames (CC BY, Blender Foundation per the workflow comment) are downloaded in CI by SR Bench (`sr-bench.yml`) to calibrate its models; no frame is shipped. License terms of the clip were not fetched (host not allowed).
- Colab notebooks (`tools/srq/ladder/colab/`) download Blender open movies, test-videos.co.uk and samplelib clips to train the student models; no weights derived from them are shipped.

(Versions in this section were read from the build files only; their licenses were not re-verified for this list.)

## 5. Conditions to act on

**Qualcomm QNN runtime 2.52.0 (proprietary, `LICENSE.pdf` in the AAR)**
- Sec. 1(iv): the license lets You "distribute and sublicense the Software solely in object code format and as incorporated in Your software application"; "nothing herein grants You a license to distribute or sublicense the Software on a standalone basis". The APK case fits; **any separate download of the HTP `.so` files (the full "NPU packs" of `build_packs.py`, today workflow artifacts only) is a standalone distribution** and should not be published without Qualcomm's written permission.
- Sec. 2(b): do not remove or alter copyright / proprietary notices in the libraries. Sec. 10(h): "You must not remove or alter any such Notice File"; the AAR's `NOTICE.txt` (Caffe BSD-2, LLVM/libc++, TensorFlow, TVM, PyTorch, and others) carries the notices Qualcomm must provide for third-party code inside the libraries. Since 2026-12-18 it ships unchanged as `assets/licenses/qualcomm-notice.txt`, shown in Settings > حول > «تراخيص المصادر المفتوحة»; CI fails when it differs from the NOTICE.txt of the AAR the build took.
- Sec. 2(d)/(e): prohibited uses (e.g. biometric categorization, social scoring) and advised-against high-risk uses; Sec. 4 covenant not to assert patents against Qualcomm; Sec. 9 indemnification for the app's distribution; Sec. 8 Qualcomm may terminate "at any time, without cause, upon notice"; Sec. 10(f) export-control compliance.
- The POM calls it "Qualcomm AI Hub Model License" while the PDF is titled "AI Stack License"; whichever applies to this Maven artifact is **not confirmed**.

**Copyleft / share-alike data bundled in the APK**
- HaGeZi lists (Pro, and NSFW in `adulthosts.txt`): GPL-3.0. README: "A copy of the license is included in this repository and has to accompany any redistribution. You may redistribute, modify, and adapt the Lists only under the terms of that license." The APK ships a derived merged file (`adhosts.txt`, `adulthosts.txt`) under a proprietary `LICENSE` ("without modification or redistribution"). Whether the merged data file is a separate work or pulls the app under GPL is a legal question this audit does not answer; the GPL text (`assets/licenses/gpl-3.0.txt`) and the source of the list (the HaGeZi repo URL) are on the app's licenses page since 2026-12-18.
- Liste AR: CC BY-SA 3.0, attribution (name the author, license, link) and ShareAlike for adaptations; `adhosts.txt` is an adaptation (rules reduced to domains merged with GPL data). The app's licenses page names it, its source and the license URI, and says the app's lists are built from it.
- EasyPrivacy: GPL-3.0 or CC BY-SA 3.0 (either, see section 2); its domain rules inside `adhosts.txt` carry the same duties as Liste AR or HaGeZi, whichever of the two licenses is chosen, plus the attribution "The EasyList authors (https://easylist.to/)".
- StevenBlack/hosts (MIT): keep the copyright and permission notice with copies of the list: `assets/licenses/mit-stevenblack.txt`, on the licenses page.

**CC BY 4.0 (4xLSDIRCompactC3, `model/*.onnx`)**
- Sec. 3(a): name the creator, keep the license notice with its URI, link to the material, and say that it was changed. The licenses page does all four (`https://creativecommons.org/licenses/by/4.0/`), and this file says what was changed (section 1.3).

**MIT (ONNX Runtime 1.29.0)**
- "The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software": "Copyright (c) Microsoft Corporation". The license (`assets/licenses/mit-onnxruntime.txt`) and the third-party notices (`ThirdPartyNotices.txt`, 5,000+ lines, BSD/Apache/others with their own notice-reproduction clauses) ship in the APK: `assets/licenses/onnxruntime-notices.txt` is the file of tag v1.29.0, byte for byte (until 0.2.152 it was v1.31.1's, for ONNX Runtime Web: the same file plus one section, DeepSeek DeepGEMM).

**Apache-2.0 libraries (section 1.2 and ORT's `LICENSE-1DS`)**
- Sec. 4: give recipients a copy of the license and retain NOTICE text. The APK holds `META-INF/LICENSE-1DS` only; since 2026-12-18 the Apache-2.0 text ships as `assets/licenses/apache-2.0.txt` and the licenses page names these libraries. `LICENSE` of this repository lists the third parties by name only.

**Media / test content**
- `selftest/clip360.mp4` is generated; nothing to credit.
- The shipped video model was calibrated and adjusted (`tools/srq/lsdir/build.py`, `tune.py`) on frames of five open films, against its own published picture; no frame is in the app or in this repository. The licenses page credits them:
  - Tears of Steel: CC BY 3.0, "(CC) Blender Foundation | mango.blender.org" (https://mango.blender.org/about, https://download.blender.org/demo/movies/ToS/copyright.txt; its soundtrack is CC BY-ND and was not used).
  - Elephants Dream: CC BY 2.5, "(c) copyright 2006, Blender Foundation / Netherlands Media Art Institute / www.elephantsdream.org" (https://orange.blender.org/press/).
  - Glass Half: CC BY 3.0 (https://studio.blender.org/films/glass-half/pages/licensing).
  - Caminandes 2, Gran Dillama: CC BY 3.0, read from the film's own end card: "Released under Creative Commons Attribution 3.0, Blender Foundation - www.caminandes.org" (Wikimedia Commons lists it as CC BY-SA 3.0).
  - Caminandes 3, Llamigos: Creative Commons Attribution, version not found (https://studio.blender.org/blog/caminandes-3-caminandes-on-creative-commons-blog).
  - All but the end card were read through search results: the pages themselves are blocked from the build environment.

**Could not be confirmed**
- Which Qualcomm license name applies to the Maven artifact (POM vs PDF), and the PDF at the POM URL itself.
- Which of ONNX Runtime's third-party components are inside the Android QNN `libonnxruntime.so`.
- Training/calibration data of `tools/srq/models/x4v3-w8a8-qat-64.onnx` (SR Bench only, no longer in the app), and the terms of the pictures 4xLSDIRCompactC3 was trained on (the LSDIR dataset, named in its model card).
- Origin of the 24 vector icons and of the five surrogate scripts beyond what their headers and the commit message say.
- Whether any snippet was retyped from Min browser sources during the first Android commits (only file-level absence at HEAD was verified).
- BasicSR's license (referenced by `tools/srq/net.py`, tools only).
