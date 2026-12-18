# الأمان

## الإبلاغ عن ثغرة
لا تفتح بلاغاً عاماً فيه تفاصيل الثغرة. استعمل البلاغ الخاص في GitHub: تبويب **Security** ← **Report a vulnerability**. إن لم تجد الزر، افتح بلاغاً عاماً بعنوان «طلب قناة خاصة للإبلاغ عن ثغرة» بلا أي تفاصيل، ويُتَّفق معك على طريقة خاصة.

اكتب في البلاغ:
- رقم البناء والقناة والـcommit من الإعدادات ← حول ← «البناء».
- الهاتف ونسخة أندرويد ونسخة WebView.
- خطوات تعيد المشكلة، وما يستطيعه المهاجم بها.

يُرَدّ على كل بلاغ. ما يثبت يُصلَح في نسخة جديدة، ويُذكر في `CHANGELOG.md`، ويُشكر صاحبه باسمه إن أراد. لا مكافآت مالية.

## النسخ المدعومة
آخر نسخة `latest` من صفحة الإصدارات في هذا المستودع فقط. نسخ `preview` للتجربة، والنسخ الأقدم لا تُصلَح: حدِّث أولاً. الهواتف المدعومة Galaxy S25 Ultra وهواتف Snapdragon 888.

## النطاق
داخل النطاق: المتصفح والمشغّل وSR Bench، والسكربتات التي يحقنها في الصفحات (`android/app/src/main/assets`)، وسير العمل في `.github` وما يُنشر منه.

خارج النطاق: ثغرات أندرويد أو WebView نفسها (أبلغ Google)، والمواقع التي تزورها، وقوائم الحظر الخارجية (أبلغ أصحابها)، وهجوم يحتاج روت أو هاتفاً مفتوحاً بيد المهاجم.

## حدود معروفة
التفاصيل في [نموذج التهديد](docs/threat-model.md). أهمها الآن:
- نسخة `latest` موقَّعة بمفتاح debug منشور في هذا المستودع، فلا تثبّت «تحديثاً» من أي مكان غير صفحة الإصدارات هنا. التحويل إلى مفتاح الإصدار هو الخطوة 6.3 في `PLAN.md`.
- حارس WebRTC (منع تسرّب عنوان IP مع الوسيط) لم يُجرَّب على هاتف بعد.

## English
Please do not report security issues in public issues. Use GitHub's private reporting (Security tab, "Report a vulnerability"). If that button is missing, open an issue titled "Private channel for a security report" with no details. Only the latest `latest` release is supported. Known limits, including the public debug signing key of `latest`, are listed in [docs/threat-model.md](docs/threat-model.md) (in Arabic).
