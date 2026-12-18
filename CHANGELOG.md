# سجل التغييرات

كل نسخة `latest` تضيف هنا قسماً: رقمها وتاريخها والـcommit الذي بُنيت منه، ثم طلبات السحب المدموجة منذ النسخة السابقة. القائمة يطبعها `tools/release_notes.sh`، وهي نفسها التي تظهر في صفحة الإصدار. العناوين منقولة كما كُتبت في طلبات السحب.

## لم يُنشر بعد

- #33 (مسودة):
  - SR Bench يأخذ نموذج الـQAT من المستودع، لأن ملفات التشغيل القديم انتهت (1.7).
  - ناتج النموذج 8-bit يتحوّل إلى صورة على كرت الشاشة بدل المعالج، بفحص عند كل فيلم ورجوع للمعالج إن لم يطابق، ومفتاح للمقارنة في الإعدادات (2.1، ينتظر القياس على الهاتف).
  - نموذج الـNPU يبقى مفتوحاً بين الأفلام عشر دقائق بدل فتحه من جديد (4 ثوانٍ) في كل فيلم، ويُغلق عند ضيق الذاكرة، والذاكرة في سطر كل فيلم (2.7، ينتظر القياس على الهاتف).
  - المشغّل يعرف نماذج سلّم النماذج وحجم 1280x720، فيستعملها إن وصلت في حزمة، وفيديو 720p يصير عصبياً حين يوجد نموذجه (3.5، لا نموذج سلّم في الـAPK).
  - حزمة نماذج صغيرة للـAPK العادي: CI يبنيها من الطلاب المختارين بعد قياسهم وينشرها مع الإصدار، والإعدادات تعرض «نماذج إضافية للمعالج العصبي» للتنزيل عبر Wi-Fi (3.6، لا طالب في القائمة بعد).
  - تصدير بياناتك واستيرادها (الإعدادات > بياناتك): المفضلة والسجل وإعدادات المواقع و«أكمل المشاهدة» والإعدادات في ملف واحد تختار مكانه. الاستيراد يضيف ولا يحذف، ويرفض أي عنوان غير http/https، والملف لا يمنح إذن كاميرا أو ميكروفون أو موقع (المرحلة 4).
  - علامات خاصة: ملف تعريف WebView مستقل لكل جولة يُحذف مع آخر علامة خاصة، ولا سجل ولا صور صفحات ولا جلسة ولا «أكمل المشاهدة» ولا أذونات محفوظة، والمشغّل والتنزيل منها بملفات تعريف الارتباط الخاصة بها فقط. على WebView لا يدعم ذلك تظهر رسالة ولا تُفتح علامة (المرحلة 4).
  - «المتصفح الافتراضي» في الإعدادات > عام وفي ورقة الترحيب: يطلب من أندرويد أن تُفتح الروابط في AI Browser، ويقول النتيجة، وإن رُفض يعرض شاشة التطبيقات الافتراضية (المرحلة 4).
  - اختبار إتاحة آلي: كل زر في كل شاشة له اسم يقرؤه TalkBack (المرحلة 4).
  - المشغّل يشغّل DASH (بلا DRM)، وزر «مسار الصوت» يظهر حين يكون للفيلم أكثر من لغة أو مسار، ورقم خطأ HTTP في السجل وفي رسالة الخطأ (المرحلة 4).
  - طلبات service workers تمرّ بقوائم الحجب وحاجز الوسيط نفسها كطلبات الصفحة، في العلامات العادية والخاصة، ولا تصل ملفات التطبيق (5.2).
  - الجسر بين الصفحات والتطبيق لا يقبل إلا نداءات سكربتات التطبيق نفسه، بسرّ لكل شاشة: سكربت موقع أو إعلان في إطار لا يفتح المشغّل ولا يغيّر السطوع أو الصوت ولا يفتح المشاركة ولا يكتب «أكمل المشاهدة» (5.4).
  - المواقع لا تقرأ من ملفات التطبيق إلا شعار صفحة البداية وملفات المحرك الثلاثة؛ أي ملف آخر 404 (5.5).
  - حدّ لتحديث قوائم الحجب: 30 MB لكل مصدر ومليون نطاق للمجموع، والمصدر الأكبر يُترك. إشعار مرة لكل نسخة WebView قديمة بما لا يعمل عليها، مع زر المتجر. نوافذ تسجيل الدخول المنبثقة تتبع قاعدة الموقع في كوكيز الطرف الثالث (5.6).
  - «مسح عند الخروج» بأربعة مفاتيح: الكوكيز وبيانات المواقع، والسجل، وعلامات التبويب، و«أكمل المشاهدة» (5.7).
  - مفاتيح الاختبار من adb لا تُفتح إلا من باب لا يدخله تطبيق آخر: كان أي تطبيق يستطيع تشغيل المتصفح بلا حارسَي النقر وWebRTC. ومعها SECURITY.md ونموذج التهديد وفحص CodeQL لسكربتات الصفحات وأدوات Python وسير العمل (Kotlin ينتظر دعم CodeQL لنسخته) (5.8).
- #32:
  - رقم البناء والقناة والـcommit في الإعدادات > حول (1.4).
  - بوابة الإصدار: `latest` من main فقط وبعد نجاح كل الفحوص، والفروع تذهب إلى `preview` (1.3).
  - سلسلة التوريد (1.6): أدوات GitHub مثبّتة بالـcommit، وGradle من الـwrapper بـSHA-256، ومهلة لكل وظيفة، وSHA-256 لكل مكتبة.
  - اختبارات السجل وحفظ الملفات وقرارات الصفحة، وهذا الملف، وملاحظات الإصدار من طلبات السحب (1.8).
  - تشغيل SR Bench في CI يدوياً فقط (1.7، النصف الأول).
  - اختبار WebView حقيقي في المحاكي: الحارسان في الصفحة وفي كل نوع إطار ونافذة منبثقة، وحجب الإعلان، ويفشل عمداً بلا الحارسين (1.5).
  - الحارسان يغطيان بأنفسهما الإطارات الفارغة والنوافذ المنبثقة ونوافذ الموقع الأخرى (اختبار المحاكي كشف أن WebView لا يحقن فيها)، مع كلفة صغيرة على إدراج العناصر (1.5).

## 0.2.89 · 2026-12-18 · `latest` (تشغيل 89، main عند `46af964`)

كان على الهاتف قبلها 0.2.75، تشغيل 75 من فرع #28 عند `55d34bc` (2026-12-08). المدموج منذ ذلك:

- #31 Phase 0 (0.2 to 0.4) + 1.1 and 1.2: honest exit report, site errors by site, phone report, per-run summary
- #30 Plan + phase 0.1: merge #28 (10-bit output) and #29 (enhancement in the player)
- #29 نقل تحسين الفيديو من الصفحة إلى المشغّل الأصلي
- #28 Player 10-bit output + click-hijack ad guard (جزء منه كان في 0.2.75)

## قبل ذلك

لا رقم بناء مسجّلاً لهذه. الترتيب حسب تاريخ الدمج في main.

### 2026-12-08

- #27 Consolidate #26 with the remaining fixes of #1, #2, #3, #10 and #25
- #26 Clean-up, brand, crash detection, start page, page menu and full site support
- #25 docs: تلخيص CLAUDE.md لتقليل استهلاك السياق
- #23 Native player: film not trailer; crash report; stale page repair; smaller APK

### 2026-12-01

- #22 Debug APK: v1+v2+v3 signing, apksigner check before publishing
- #21 Phase 4: model ladder scripts (unshuffle 720p, lite 480-540p)
- #20 Phase 5: tabs, bookmarks, site rules, permissions, data saver
- #19 Phase 3A: frame bridge measurement
- #18 Phase 2: device profile, heat governor, NPU packs
- #17 المرحلة 1: وحدات media-engine/shield/data/ui، SR Bench على media-engine، release بـ R8، اختبار ذاتي
- #16 Fix 'App not installed': versionCode above the old repository's builds
- #15 Version 0.2: history thumbnails, chosen-video AI, glass only, new drivers, white-video and clear-on-exit fixes
- #14 Latest toolchain and drivers: QNN 2.52, Java 25/21, newest GitHub Actions, Python 3.14
- #13 Glass-only design (classic removed) and history/sheet design fixes
- #12 Only the video the user chooses wakes the AI (ignore muted previews)
- #11 السجل كصفحات مصغّرة مثل كروم

### 2026-11-30

- #9 All finished updates in one build (SR/NPU, privacy, liquid glass, toolchain, problems log)
- #8 Video SR: tools to measure and remove the 4x4 pattern of quantized x4v3 (phone bench)
- #7 Problems log for buttons and actions (only failures, not every tap)
- #6 Toolchain update (AGP 9.5, Kotlin 2.4, Android 17 SDK) and NPU support for Snapdragon 888 + 8 Elite
- #5 Liquid glass look for the browser (classic kept as an option)
- #4 Privacy protection: stop sites and trackers collecting and selling data
