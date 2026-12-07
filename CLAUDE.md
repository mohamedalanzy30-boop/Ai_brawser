# AI Browser (Android، مبني على Min) — ملاحظات (نسخة مختصرة)

Reply to Basil in Arabic. **لا تبنِ ولا تنشر التطبيق (release `latest`) إلا بطلب منه.** الهواتف المدعومة: Galaxy S25 Ultra (Snapdragon 8 Elite، HTP v79) وSnapdragon 888 (HTP v68) فقط.
> **النسخة الكاملة المفصّلة (أرقام القياس والمقارنات) في تاريخ git:** `git show 900c4c2:CLAUDE.md` — اقرأها بـ offset/limit عند الحاجة فقط.

## الوحدات (Gradle في `android/`)
`:browser-core` (التطبيق، المجلد `android/app`) · `:media-engine` (`com.aib.media`: FrameSource/Enhancer `NpuEnhancer`/Presenter/`SrPipeline`/`SrPolicy`، و**`Npu` المكان الوحيد الذي يبني خيارات QNN**، + `HtpMap`, `DeviceProfile(s)`, `Governor`, `ThermalWatch`, `PackCatalog/PackInstaller/Packs`) · `:shield` (HostLists/UrlCleaner/Stealth/`SitePolicy`) · `:data` (ActionLog/Resume/`TabList`/`BookmarkList`) · `:ui` · `:srbench` (SR Bench: يفتح النماذج عبر `Npu` ويشحن مكتبات HTP نفسها، QNN 2.52).

## الأدوات
- **اختبار ذاتي:** الإعدادات > عام > «اختبار الذكاء الاصطناعي» (PlayerActivity بـ`selftest` على `assets/selftest/clip360.mp4`)؛ logcat `AIBSelfTest`، `files/selftest.txt`؛ CI `selftest-emulator` (بلا ORT ← مسار GPU).
- **جسر الإطارات (قياس فقط):** `assets/framebridge.js` → `AIBFrameBridge` → `FrameBridgeProbe.kt`؛ التوثيق `tools/framebridge/README.md`؛ لم يُقَس على هاتف.
- **سلّم النماذج:** `tools/srq/ladder/` (لا يستعمله التطبيق بعد)؛ الحزم `tools/packs/build_packs.py` بـ`-Ppacks=true`؛ الإصدار موقَّع من أسرار `RELEASE_KEYSTORE_*` (مفتاح جديد؛ `latest` يبقى debug حتى يطلب).
- PRs متراكبة تُدمج بالترتيب #17 phase1 → #18 → #19 → #20 → #21. البناء المحلي في sandbox ممكن (SDK من dl.google.com، Gradle 9.9.3، Maven عبر مرآة googleapis).

## التحسين (Video SR)
نموذج Real-ESRGAN `realesr-general-x4v3` (ONNX من HF `CoderViking/realesr-general-x4v3-onnx`)، ORT 1.29 `onnxruntime-android-qnn` + QNN EP على HTP (`htp_performance_mode=burst`، السياق المترجَم مخزَّن في filesDir)، أحجام ثابتة 640×360/854×480/960×540/1174×660 تُخرج 2560×1440. التكميم: A16W8 (CI `tools/quantize_qnn.py`) ثم **W8A8 QAT `*-w8a8qat.onnx`** (الأفضل مقاساً: amp 0.42، PSNR 42.3 على الهاتف). بوابة السرعة: >55ms ← لا يُستعمل؛ الميزانية 1000/fps ‎+15%‎ وإيقاف الذكاء بعد ثانية فوق. **مسار الصور (x4plus) منفصل: لا تلمسه.** هدف المربعات 4×4: amp ≤1.0 و PSNR ≥37؛ كل رقم مقبول يُقاس على الهاتف؛ لا تغيير معماري دون سؤال.

## أخطاء/مصائد
- Termux لا يستعمل NPU (SELinux `/dev/fastrpc-cdsp`) ← استعمل تطبيق SR Bench.
- التطبيق يحتاج `<uses-native-library android:name="libcdsprpc.so" android:required="false"/>` (targetSdk 31+) وإلا يعمل كل شيء على CPU بلا خطأ.
- HTP v79 يدمج Conv+PReLU (v68 لا) — نموذج الطالب QAT يجب أن يُنمذج الاثنين.
- محاكي HTP على الحاسوب: `pip install onnxruntime-qnn` (+`htp_arch=79`)؛ المعايرة بـ`--crop 3` (الهيستوغرام يستنزف الذاكرة)؛ QAT محلياً `QAT_CROP=64`.
- sandbox: Hugging Face CDN وBig Buck Bunny محجوبة؛ `repo1.maven.org` محدود (استعمل مرآة googleapis).

## قواعد البحث
Grep أولاً؛ لا ملف >300 سطر كاملاً؛ العمل الواسع لوكيل Explore.
