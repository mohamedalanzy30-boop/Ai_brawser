# AI Browser (Android، مبني على Min) — ملاحظات (نسخة مختصرة)

Reply to Basil in Arabic. **لا تبنِ ولا تنشر التطبيق (release `latest`) إلا بطلب منه.** الهواتف المدعومة: Galaxy S25 Ultra (Snapdragon 8 Elite، HTP v79) وSnapdragon 888 (HTP v68) فقط.
> **النسخة الكاملة المفصّلة (أرقام القياس والمقارنات) في تاريخ git:** `git show 68b90c9:CLAUDE.md` — اقرأها بـ offset/limit عند الحاجة فقط.

## الوحدات (Gradle في `android/`)
`:browser-core` (التطبيق، المجلد `android/app`) · `:media-engine` (`com.aib.media`: FrameSource/Enhancer `NpuEnhancer`/Presenter/`SrPipeline`/`SrPolicy`، و**`Npu` المكان الوحيد الذي يبني خيارات QNN**، + `HtpMap`, `DeviceProfile(s)`, `Governor`, `ThermalWatch`, `PackCatalog/PackInstaller/Packs`) · `:shield` (HostLists/UrlCleaner/Stealth/`SitePolicy`) · `:data` (ActionLog/Resume/`TabList`/`BookmarkList`/`ExitReport`/`StartGuard`/`Watchdog`) · `:ui` · `:srbench` (SR Bench: يفتح النماذج عبر `Npu` ويشحن مكتبات HTP نفسها، QNN 2.52).

## الأدوات
- **اختبار ذاتي:** الإعدادات > التشخيص > «اختبار الذكاء الاصطناعي» (PlayerActivity بـ`selftest` على `assets/selftest/clip360.mp4`)؛ logcat `AIBSelfTest`، `files/selftest.txt`؛ CI `selftest-emulator` (بلا ORT ← مسار GPU).
- **جسر الإطارات (قياس فقط):** الإعدادات > التشخيص > «قياس جسر الإطارات (تجريبي)»؛ `assets/framebridge.js` → `AIBFrameBridge` → `FrameBridgeProbe.kt`؛ التوثيق `tools/framebridge/README.md`؛ لم يُقَس على هاتف.
- **سلّم النماذج:** `tools/srq/ladder/` (لا يستعمله التطبيق بعد)؛ الحزم `tools/packs/build_packs.py` بـ`-Ppacks=true`؛ الإصدار موقَّع من أسرار `RELEASE_KEYSTORE_*` (مفتاح جديد؛ `latest` يبقى debug حتى يطلب).
- PRs متراكبة تُدمج بالترتيب #17 phase1 → #18 → #19 → #20 → #21. البناء المحلي في sandbox ممكن (SDK من dl.google.com، Gradle 9.9.3، Maven عبر مرآة googleapis).
- **UI harness:** `SEED=1 TAG=x gradle test` في `tools/ui-harness`؛ يتخطى AibApp (stub)، وكل drawable جديد يحتاج سطراً في `stubs/com/aib/browser/R.java`.

## واجهة التطبيق وكشف الأعطال (2026-12-07، PR #26؛ لم يُجرَّب على هاتف)
- الشعار `docs/logo.png` (صورة باسل) → `tools/brand/make_icons.py` → أيقونات adaptive/round/monochrome و`assets/brand/logo.webp`؛ الخلفية كحلي `#0F1525` (`Ui.BG`، `colors.xml`، `Theme.AIB`، splash لـ Android 12+ في `values-v31`)؛ أزرق `#3DA5F0`، بنفسجي الذكاء `#A27BF5`، تدرّج `Ui.BRAND`.
- `AibApp` (Application): ActionLog + معالج الأعطال، `StartGuard` (عطلان خلال 15 ث من الفتح ← بدء آمن: الصفحة الأخيرة نائمة في تبويبها وتُفتح صفحة بداية جديدة)، `ExitReport`، `Watchdog` (الخيط الرئيسي صامت 5 ث ← مدخل FREEZE بمكدّسه). الفتح التالي يُظهر snackbar لمدخلات CRASH/FREEZE (`ActionLog.severeSince`، pref `crashSeen`).
- صفحة البداية `https://appassets.min.local/start` (`StartPage.kt`، تُبنى لكل تحميل عبر shouldInterceptRequest؛ المصغّرات `/thumb/<md5>.jpg` فقط حين يكون Referer صفحة البداية؛ `aib:edit` يفتح شريط العنوان). `History.kt` (السجل + المصغّرات)، `ErrorPage.kt`، `Saver.kt` (تنزيل blob:/data: عبر MediaStore).
- زر ✨ = قائمة الصفحة (`showMenu`، `Ui.actionGrid`)، الضغط المطوّل = الإعدادات. اقتراحات العنوان `updateSuggestions`، البحث في الصفحة `showFind`، `Ui.snack` («تراجع» للتبويب المغلق)، ورقة ترحيب مرة واحدة (pref `welcomed`)، وضع سطح المكتب لكل موقع (`SitePolicy.desktop`، json ‏"dt"، UA كروم سطح المكتب + UserAgentMetadata mobile=false)، `navigator.share` (`SHARE_JS`)، target=_blank ← تبويب جديد، نافذة منبثقة محجوبة من موقع آخر ← «فتح».
- lint نظيف ويعمل في CI (منه: getInsets(Type) كان يعطّل ما تحت Android 11 ← `Ui.bars`/`Ui.consumed`؛ WebViews المنبثقة كانت بلا onRenderProcessGone).

## سلّم النماذج (Phase 4)
- **`PRESET=strong` (2026-12-02):** معلّم Real-ESRGAN x4plus (`net.RRDBNet`، على GPU الثاني عبر `distill.TeacherFeed`، إعادة استعمال ≤8 مع dihedral)، 70% مدخلات JPEG q30-90 (والمعلّم يرى نفسها)، FFT L1 ‏0.05، فروع RepConv (`models.RepConv`، تُدمج في `from_checkpoint`؛ `test_ladder.py` يتحقق)، 150k خطوة، QAT ‏6000 @ 5e-5. مُختبر على CPU (لعبة) فقط.
- **Kaggle متروك:** (حساب `basil64`، `tools/srq/ladder/kaggle/push.sh`) لا GPU ولا إنترنت دون توثيق رقم الهاتف، وباسل يرفض التوثيق (2026-12-03)؛ المجلد حُذف 2026-12-07.
- **Colab (اختيار باسل 2026-12-03):** `tools/srq/ladder/colab/train.ipynb` (T4، PRESET=strong، النقاط والحزمة في Drive `MyDrive/aib-ladder/out`، Run all مجدداً = استئناف؛ `run_all.sh` يتخطى ما فيه `$OUT/<m>/.done`). باسل يشغّله؛ Claude لا يستطيع. HF Jobs (حساب Basil287282، ليس Pro) مدفوع: عُرض ولم يُختر.
- 2026-12-07: أول تشغيل Colab بلا أفلام (Google gtv-videos-bucket ‏"Access denied") ← الدفتر ينزّل أفلام Blender من download.blender.org + مقاطع test-videos.co.uk/samplelib ويتوقف إن لم يجد شيئاً؛ `BRANCH = ccr-7a282fa1-73rfr9`.

## التحسين (Video SR)
نموذج Real-ESRGAN `realesr-general-x4v3` (ONNX من HF `CoderViking/realesr-general-x4v3-onnx`)، ORT 1.29 `onnxruntime-android-qnn` + QNN EP على HTP (`htp_performance_mode=burst`، السياق المترجَم مخزَّن في filesDir)، أحجام ثابتة 640×360/854×480/960×540/1174×660 تُخرج 2560×1440؛ **منذ 2026-12-02 يشحن الـAPK ‏640×360 فقط (W8A8 QAT + A16W8، ‏~24MB)**: البقية ونسخ fp16 لم تمرّ بوابة 55ms على الهاتف، وfp16 يبقى فقط إن فشل التكميمان في CI. التكميم: A16W8 (CI `tools/quantize_qnn.py`) ثم **W8A8 QAT `*-w8a8qat.onnx`** (الأفضل مقاساً: amp 0.42، PSNR 42.3 على الهاتف). بوابة السرعة: >55ms ← لا يُستعمل؛ الميزانية 1000/fps ‎+15%‎ وإيقاف الذكاء بعد ثانية فوق. **مسار الصور (x4plus) منفصل: لا تلمسه.** هدف المربعات 4×4: amp ≤1.0 و PSNR ≥37؛ كل رقم مقبول يُقاس على الهاتف؛ لا تغيير معماري دون سؤال.

## أخطاء/مصائد
- Termux لا يستعمل NPU (SELinux `/dev/fastrpc-cdsp`) ← استعمل تطبيق SR Bench.
- التطبيق يحتاج `<uses-native-library android:name="libcdsprpc.so" android:required="false"/>` (targetSdk 31+) وإلا يعمل كل شيء على CPU بلا خطأ.
- HTP v79 يدمج Conv+PReLU (v68 لا) — نموذج الطالب QAT يجب أن يُنمذج الاثنين.
- محاكي HTP على الحاسوب: `pip install onnxruntime-qnn` (+`htp_arch=79`)؛ المعايرة بـ`--crop 3` (الهيستوغرام يستنزف الذاكرة)؛ QAT محلياً `QAT_CROP=64`.
- sandbox: Hugging Face CDN وBig Buck Bunny محجوبة؛ `repo1.maven.org` محدود (استعمل مرآة googleapis).
- حُذف 2026-12-07 (مرفوض أو مستبدَل؛ في git ‏caf3d93): `bias_correct.py`، `bias_apply.py`، `htp_bias.py`، `adaround.py`، `texture_eval.py`، `phone/` (Termux)، `ladder/kaggle/`، workflows `sr-qat-sweep.yml`/`sr-qat-report.yml`؛ أرقام النسخة الكاملة ما زالت تذكرها.

## قواعد البحث
Grep أولاً؛ لا ملف >300 سطر كاملاً؛ العمل الواسع لوكيل Explore.
