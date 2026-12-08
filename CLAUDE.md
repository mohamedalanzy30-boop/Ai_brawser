# AI Browser (Android، مبني على Min) — ملاحظات (نسخة مختصرة)

Reply to Basil in Arabic. **لا تبنِ ولا تنشر التطبيق (release `latest`) إلا بطلب منه.** الهواتف المدعومة: Galaxy S25 Ultra (Snapdragon 8 Elite، HTP v79) وSnapdragon 888 (HTP v68) فقط.
> **النسخة الكاملة المفصّلة (أرقام القياس والمقارنات) في تاريخ git:** `git show 68b90c9:CLAUDE.md` (نسخة سطحية؟ `git fetch --unshallow` أولاً) — اقرأها بـ offset/limit عند الحاجة فقط؛ بعض ما فيها قديم، وهذا الملف يغلب.

## الوحدات (Gradle في `android/`)
`:browser-core` (التطبيق، المجلد `android/app`) · `:media-engine` (`com.aib.media`: FrameSource/Enhancer `NpuEnhancer`/Presenter/`SrPipeline`/`SrPolicy`، و**`Npu` المكان الوحيد الذي يبني خيارات QNN**، + `HtpMap`, `DeviceProfile(s)`, `Governor`, `ThermalWatch`, `PackCatalog/PackInstaller/Packs`) · `:shield` (HostLists/UrlCleaner/Stealth/`SitePolicy`) · `:data` (ActionLog/Resume/`TabList`/`BookmarkList`/`ExitReport`/`StartGuard`/`Watchdog`) · `:ui` · `:srbench` (SR Bench: يفتح النماذج عبر `Npu` ويشحن مكتبات HTP نفسها، QNN 2.52).

## الأدوات
- **اختبار ذاتي:** الإعدادات > التشخيص > «اختبار الذكاء الاصطناعي» (PlayerActivity بـ`selftest` على `assets/selftest/clip360.mp4`)؛ logcat `AIBSelfTest`، `files/selftest.txt`؛ CI `selftest-emulator` (بلا ORT ← مسار GPU).
- **جسر الإطارات (قياس فقط):** الإعدادات > التشخيص > «قياس جسر الإطارات (تجريبي)»؛ `assets/framebridge.js` → `AIBFrameBridge` → `FrameBridgeProbe.kt`؛ التوثيق `tools/framebridge/README.md`؛ لم يُقَس على هاتف.
- **سلّم النماذج:** `tools/srq/ladder/` (لا يستعمله التطبيق بعد)؛ الحزم `tools/packs/build_packs.py` بـ`-Ppacks=true -PpacksList=packs.txt`؛ الإصدار موقَّع من الأسرار الأربعة `RELEASE_KEY*` (مفتاح جديد؛ `latest` يبقى debug حتى يطلب، والتحويل يتطلب إزالة التطبيق مرة).
- **البناء المحلي** يحتاج dl.google.com وGoogle Maven (نجح 2026-12-01: SDK في `/home/user/sdk`، Gradle 9.9.3؛ محجوبان 2026-12-08) ← بدونهما: UI harness محلياً والباقي في CI.
- **UI harness:** `SEED=1 TAG=x gradle test` في `tools/ui-harness` (Robolectric، Java 21)؛ لا يبني media-engine ويتخطى PlayerActivity/MediaGlue/FrameBridgeProbe/AibApp (بدائل في `stubs/`)، وكل drawable جديد يحتاج سطراً في `stubs/com/aib/browser/R.java`.

## واجهة التطبيق وكشف الأعطال (2026-12-07، PR #26؛ لم يُجرَّب على هاتف)
- صورة باسل `tools/brand/logo-source.jpg` → `tools/brand/make_icons.py` → أيقونات adaptive/round/monochrome و`assets/brand/logo.webp` و`docs/logo.png`؛ الخلفية كحلي `#0F1525` (`Ui.BG`، `colors.xml`، `Theme.AIB`، splash لـ Android 12+ في `values-v31`)؛ أزرق `#3DA5F0`، بنفسجي الذكاء `#A27BF5`، تدرّج `Ui.BRAND`.
- `AibApp` (Application): ActionLog + معالج الأعطال، `StartGuard` (عطلان خلال 15 ث من الفتح ← بدء آمن: الصفحة الأخيرة نائمة في تبويبها وتُفتح صفحة بداية جديدة)، `ExitReport`، `Watchdog` (الخيط الرئيسي صامت 5 ث ← مدخل FREEZE بمكدّسه). الفتح التالي يُظهر snackbar لمدخلات CRASH/FREEZE (`ActionLog.severeSince`، pref `crashSeen`).
- صفحة البداية `https://appassets.min.local/start` (`StartPage.kt`، تُبنى لكل تحميل عبر shouldInterceptRequest؛ المصغّرات `/thumb/<md5>.jpg` فقط حين يكون Referer صفحة البداية؛ `aib:edit` يفتح شريط العنوان). `History.kt` (السجل + المصغّرات)، `ErrorPage.kt`، `Saver.kt` (تنزيل blob:/data: عبر MediaStore).
- زر ✨ = قائمة الصفحة (`showMenu`، `Ui.actionGrid`)، الضغط المطوّل = الإعدادات. اقتراحات العنوان `updateSuggestions`، البحث في الصفحة `showFind`، `Ui.snack` («تراجع» للتبويب المغلق)، ورقة ترحيب مرة واحدة (pref `welcomed`)، وضع سطح المكتب لكل موقع (`SitePolicy.desktop`، json ‏"dt"، UA كروم سطح المكتب + UserAgentMetadata mobile=false)، `navigator.share` (`SHARE_JS`)، target=_blank ← تبويب جديد، نافذة منبثقة محجوبة من موقع آخر ← «فتح».
- lint نظيف ويعمل في CI (منه: getInsets(Type) كان يعطّل ما تحت Android 11 ← `Ui.bars`/`Ui.consumed`؛ WebViews المنبثقة كانت بلا onRenderProcessGone).

## توحيد الإصلاحات القديمة (2026-12-08، PR #27 = #26 + #23 + #24 + ما بقي من #1 و#2 و#3 و#10 و#25؛ لم يُجرَّب على هاتف)
- المتصفح: `MainActivity` قُسِّم (AddressBar/Blocking/Bridge/Diagnostics/Downloads/HistorySheet/NativeHandoff/PageChrome/PageClient/Sheets/TabActions)؛ `LinkActivity` (روابط التطبيقات الأخرى تُفتح في تبويب جديد؛ Back في أول صفحة ينقل المتصفح للخلفية)؛ حماية على كل مسار (فلتر البالغين وhttps وتنظيف التتبع)؛ حدود جسر الصوت/السطوع/المشغّل؛ «أكمل المشاهدة» تشمل مشغّل الموقع ويمسحها نهاية الفيلم (خطاف محدّد في `engine.js`).
- المحرك: سياق WebGL واحد للصور، فيديو متوقف يشغّل الذكاء مرة، فيديو من موقع آخر لا يعطّل الصفحة، إعادة فحص النموذج البطيء بتأخير متزايد (لا wasm)، ملء الشاشة/الشفافية/opacity. `engine-tests`: `npm ci && npm test` (18 اختباراً، تعمل وحدها وفي CI).
- المشغّل: النموذج المترجَم يُعاد استعماله (`ep.context_embed_mode=1`، اسم النسخة بـSHA-256 في `NpuCache`)؛ ترجمة NPU واحدة في وقت واحد؛ خطأ NPU أثناء الفيلم ← GPU (`Enhancer.dropFailed`)؛ PiP ← GPU؛ إعادة المحاولة لأخطاء 5xx فقط. ميزانية الإطار تبقى 1000/fps (قرار باسل).
- CI: `engine-tests.yml` (وتُستدعى قبل النشر اليدوي)؛ وظيفة `release` وحدها تكتب وتبدّل ملف `latest` في مكانه؛ SHA-256 مثبّت لنموذج SR؛ `RELEASE_TOKEN`/`DOWNLOAD_REPO` اختياريان (بدونهما السلوك كما كان)؛ `LICENSE` نصّ قانوني يؤكده باسل.

## الوسيط وحماية WebRTC (2026-12-08؛ لم يُجرَّب على هاتف)
- وسيطان يُدخلهما المستخدم فقط (HTTP/HTTPS/SOCKS5)، مطفآن افتراضياً، بلا خادم لنا وبلا ترويسات مزيّفة (X-Forwarded-For مرفوض، قرار باسل). كلمة المرور مشفّرة بـKeystore (AES-GCM) ولا تُسجَّل. الكود: shield (`ProxyConfig/ProxyGate/ProxyStore`) وapp (`ProxyNet/ProxyRuntime/ProxySheet/ProxyProbe`).
- الصفحات: `ProxyController.setProxyOverride` (androidx.webkit 1.18) و**مغلق عند الفشل**: أي حالة غير READY ← 503 وصفحة شرح (`ErrorPage.proxy`)، ونافذة بلا حارس WebRTC لا تحمّل شيئاً. حركة التطبيق نفسه (قوائم، مشغّل، حزم) عبر ProxySelector/Authenticator عامَّين (HTTP فقط؛ مع SOCKS5 تتوقف). التنزيلات وروابط التطبيقات الأخرى (intent:/market:) وSafe Browsing متوقفة أثناء الوسيط؛ `aib:proxyoff` من زر صفحة الشرح فقط.
- `assets/webrtc_guard.js` (document-start في كل إطار؛ relay-only وTURN على TCP/TLS فقط): يلتقط كل دالة مدمجة عند البدء ويقرأ إعداد الصفحة مرة واحدة (صفحة تغيّر Array/String/Object أو تُرجع toString مختلفاً في القراءة الثانية لا تؤثر)؛ اختباراته `engine-tests/webrtc-*.js` (والتلاعب في `webrtc-tamper.js`). **لا تقل إنه يخفي الـIP قبل تجربته على الهاتف**: حقن الإطارات about:blank/srcdoc/blob والنوافذ المنبثقة ونسخة WebView غير مُتحقَّق منها محلياً.
- Keystore وcommit() على الخيط الرئيسي (مقصود: وسيط شُغِّل يبقى بعد القتل)؛ قارن أي تغيير بـWatchdog (5 ث).

## سلّم النماذج (Phase 4)
- **`PRESET=strong` (2026-12-02):** معلّم Real-ESRGAN x4plus (`net.RRDBNet`، على GPU الثاني عبر `distill.TeacherFeed`، إعادة استعمال ≤8 مع dihedral)، 70% مدخلات JPEG q30-90 (والمعلّم يرى نفسها)، FFT L1 ‏0.05، فروع RepConv (`models.RepConv`، تُدمج في `from_checkpoint`؛ `test_ladder.py` يتحقق)، 150k خطوة، QAT ‏6000 @ 5e-5. مُختبر على CPU (لعبة) فقط.
- **Kaggle متروك:** لا GPU ولا إنترنت دون توثيق رقم الهاتف، وباسل يرفض التوثيق (2026-12-03)؛ `ladder/kaggle/` حُذف 2026-12-07.
- **Colab (اختيار باسل 2026-12-03):** `tools/srq/ladder/colab/train.ipynb` (T4، PRESET=strong، النقاط والحزمة في Drive `MyDrive/aib-ladder/out`، Run all مجدداً = استئناف؛ `run_all.sh` يتخطى ما فيه `$OUT/<m>/.done`). باسل يشغّله؛ Claude لا يستطيع. HF Jobs (حساب Basil287282، ليس Pro) مدفوع: عُرض ولم يُختر.
- 2026-12-07: أول تشغيل Colab بلا أفلام (Google gtv-videos-bucket ‏"Access denied") ← الدفتر ينزّل أفلام Blender من download.blender.org + مقاطع test-videos.co.uk/samplelib ويتوقف إن لم يجد شيئاً؛ `BRANCH = ccr-7a282fa1-73rfr9`.

## التحسين (Video SR)
نموذج Real-ESRGAN `realesr-general-x4v3` (ONNX من HF `CoderViking/realesr-general-x4v3-onnx`)، ORT 1.29 `onnxruntime-android-qnn` + QNN EP على HTP (`htp_performance_mode=burst`، السياق المترجَم مخزَّن في filesDir)، أحجام ثابتة 640×360/854×480/960×540/1174×660 تُخرج 2560×1440؛ **منذ 2026-12-02 يشحن الـAPK ‏640×360 فقط (W8A8 QAT + A16W8؛ أصغر بـ~24MB)**: البقية ونسخ fp16 لم تمرّ بوابة 55ms على الهاتف (W8A8: ‏360p ‏25ms، 480p-660p ‏61-84ms؛ A16W8 ‏360p ‏53-55ms؛ fp16 ‏73-79ms)، وfp16 يبقى فقط إن فشل التكميمان في CI. الترتيب في `NpuEnhancer`: **W8A8 QAT `*-w8a8qat.onnx`** (المختار، الخطوة 4، sweep C: amp 0.42، PSNR 42.3 على S25 Ultra) ← A16W8 (CI `tools/quantize_qnn.py`) ← fp16. لا قياس مسجَّل بعد داخل التطبيق ولا على v68. بوابة السرعة: >55ms ← لا يُستعمل؛ الميزانية 1000/fps لكل فيديو ‎+15%‎ وإيقاف الذكاء بعد ثانية فوق؛ **قارن كل طريقة بـ24fps (41.7ms) و30fps (33.3ms)** (باسل). **مسار الصور (x4plus) منفصل: لا تلمسه** (لا x4plus في كود التطبيق اليوم: صور الصفحة يكبّرها مُظلِّل WebGL في `engine.js`). هدف المربعات 4×4: amp ≤1.0 و PSNR ≥37 ضمن الميزانية وبلا مربعات مرئية في التطبيق (فيديو + صورة سماء/جدار أبيض)؛ الخطوات 0→5 بالترتيب والتوقف عند أول ما ينجح؛ كل رقم مقبول يُقاس على الهاتف؛ لا تغيير معماري دون سؤال.

**مخرج 10-bit (2026-12-08؛ لم يُجرَّب على هاتف):** `GlPresenter.start()` يجرّب نافذة EGL بصيغة R10G10B10A2 (`OutputFormat.pick1010102` + تبديلان تجريبيان) ويرجع بصمت إلى 8-bit مع سطر `[player] output:` (وسطر `output:` في تقرير الاختبار الذاتي)؛ مُظلِّلا GPU والعصبي يُنعّمان الأشرطة في المناطق المسطّحة فقط (تصحيح يُضاف فوق بكسل مُظلِّل GPU المُحَدَّد: لا بكسل يتحرّك أكثر من 2.4 درجة عن مخرج 8-bit، وتفصيل بدرجتين يبقى بنحو نصف سعته، والحبيبات الخفيفة تخفّ بحدود 30% ولا تُمحى؛ مثبَّتة في glsl-output10.js) مع dither مثلّثي ‏±1/1023، ولا تغيير في `NpuEnhancer`/النموذج/`SrPolicy`/مسار HDR. الإعدادات > ألوان المشغّل (pref `enhance/out10`، يسري من الفيلم القادم). المُظلِّلات تُختبر في `engine-tests/glsl-output10.js` (وتثبّت أن مُظلِّلات 8-bit لم تتغيّر). على الهاتف: قارن مشهداً مظلماً بالمفتاح مطفأً/مشغَّلاً وزمن الإطار، و`dumpsys SurfaceFlinger | grep -i 1010102` (هل الطبقة على HWC). **الكلفة غير مقيسة:** مسار GPU 26 عيّنة بدل 14 في المناطق المسطّحة (والافتراضي مشغَّل)، ومرور العصبي الأخير 17 عيّنة على 2560×1440 داخل بوابة الميزانية؛ قارن في الاختبار الذاتي بالمفتاح مطفأً/مشغَّلاً: زمن إطار GPU وسطر `[player] SR … out` (SD888 أولاً)، وإن اقترب من 1000/fps ‎+15%‎ فاجعل الافتراضي false (`getBoolean(PREF_OUT10, true)` في MediaGlue وPlayerActivity) أو قلّل العيّنات.

## أخطاء/مصائد
- Termux لا يستعمل NPU (SELinux `/dev/fastrpc-cdsp`) ← استعمل تطبيق SR Bench.
- التطبيق يحتاج `<uses-native-library android:name="libcdsprpc.so" android:required="false"/>` (targetSdk 31+) وإلا يعمل كل شيء على CPU بلا خطأ (موجود في manifest المتصفح وSR Bench).
- HTP v79 يدمج Conv+PReLU (v68 لا) — نموذج الطالب QAT يجب أن يُنمذج الاثنين.
- محاكي HTP على الحاسوب: `pip install onnxruntime-qnn` (+`htp_arch=79`)؛ المعايرة بـ`--crop 3` (الهيستوغرام يستنزف الذاكرة)؛ QAT محلياً `QAT_CROP=64`.
- sandbox: Hugging Face CDN وBig Buck Bunny محجوبة؛ `repo1.maven.org` محدود (استعمل مرآة googleapis).
- حُذف 2026-12-07 (مرفوض أو مستبدَل؛ المحتوى في `caf3d93^`): `bias_correct.py`، `bias_apply.py`، `htp_bias.py`، `adaround.py`، `texture_eval.py`، `phone/` (Termux)، `ladder/kaggle/`، workflows `sr-qat-sweep.yml`/`sr-qat-report.yml`؛ أرقام النسخة الكاملة ما زالت تذكرها.

## قواعد البحث
Grep أولاً؛ لا ملف >300 سطر كاملاً؛ العمل الواسع لوكيل Explore.
