# المرحلة ٤: سلّم النماذج (تحسين بالذكاء فوق 360p)

نموذجان طالبان يتعلمان من النموذج الحالي (x4v3) ثم يُكمّمان W8A8 بنفس طريقة QAT التي نجحت على الجوال:

| النموذج | الدخل | الفكرة | الزمن على NPU (تقدير فقط) |
|---|---|---|---|
| `unshuf720` | 1280x720 | يطوي الإطار 2x2 إلى 12 قناة، الجسم (64 قناة × 24 طبقة) يشتغل على شبكة 640x360، PixelShuffle(4) يعطي 2560x1440 مباشرة + تكبير ثنائي الخطية للدخل | 18.8 ms |
| `lite` | 854x480 / 960x540 / 1174x660 | نفس x4v3 لكن 12 طبقة بدل 32، 64 قناة، ثم ذيل التطبيق (AvgPool + Resize) إلى 2560x1440 | 24.8 / 24.0 / ≈32 ms |
| `lite_s` (احتياطي) | 854x480 / 960x540 / 1174x660 | 32 قناة × 16 طبقة | 8.5 / 8.2 / ≈11 ms |

التقدير = زمن x4v3 W8A8 المقاس على S25 Ultra لنفس حجم الجسم × نسبة العمليات (MACs). **ليس قياساً**: القياس الحقيقي من SR Bench.
`python models.py` يطبع الجدول كاملاً.

ليش 2x وليس 4x للـ720p؟ الشاشة 2560x1440 = ضعف 720p فقط؛ x4 كان سيصنع 5120x2880 ثم يرميها. الطي يخلي الجسم يشتغل بحجم 360p
(المقاس 24.7 ms) بدون رمي أي بكسل، ونفس آخر طبقة (48 قناة + PixelShuffle(4)) فمقياس مربعات ٤×٤ نفسه ينطبق.

## التشغيل على جهاز فيه GPU (NVIDIA)

```bash
git clone https://github.com/mohamedalanzy30-boop/Ai_brawser && cd Ai_brawser/tools/srq/ladder
python -m venv .venv && source .venv/bin/activate        # ويندوز Git Bash: source .venv/Scripts/activate
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install numpy onnx onnxruntime==1.29.0 onnxscript pillow imageio-ffmpeg
bash run_all.sh /path/to/videos/                          # مجلد فيديوهات (يفضّل 720p و1080p ومعها فيديوهات 480p حقيقية)
```

`run_all.sh` يسوي لكل نموذج: تعلّم من x4v3 (`distill.py`، يحمّل أوزان x4v3 تلقائياً) ← تصدير ONNX بالأحجام الثابتة float وW8A8
(`export.py`) ← QAT بنموذج دمج v79 وv68 (`qat_ladder.py`) ← فحص على الكمبيوتر (`eval.py`) ← `out/ladder-pack.zip`.

- يمكن إيقافه وإعادته: يكمل من `out/<model>/last.pt`.
- الوقت المتوقع (تقدير): RTX 3090/4090 ≈ 1 ساعة لكل نموذج (60000 خطوة)، Colab T4 ≈ 3-4 ساعات. QAT بضع دقائق. أول شي جرّب `STEPS=2000` تتأكد أن كل شي يمشي.
- متغيرات: `MODELS="unshuf720 lite lite_s"`، `STEPS`، `QAT_STEPS`، `BATCH` (قلّله لو الذاكرة ما كفت)، `IMAGES="a.jpg b.png"` للمقارنة جنب بعض.
- محاكي NPU (اختياري، لينكس x86 فقط): `python -m venv .venv-qnn && .venv-qnn/bin/pip install onnxruntime-qnn numpy pillow`،
  و`eval.py` يستخدمه تلقائياً (v79 = S25 Ultra، v68 = 888). بدونه يقيس على ORT CPU ويكتب ذلك.

## التدريب السريع أولاً (`PRESET=quick`)

```bash
PRESET=quick bash run_all.sh /path/to/videos/        # lite_s ثم lite، 40000 خطوة، المعلّم x4plus، إعادة استعمال دفعة المعلّم حتى 8 مرات
```

تدريب واحد لكل نموذج يخدم كل الأحجام (480p و540p و660p): الشبكة التفافية بالكامل، فتُصدَّر بكل حجم ثابت من نفس الأوزان
(والـNPU يحتاج حجماً ثابتاً). المعلّم هو أغلى جزء في الخطوة، فتقليل الخطوات وإعادة استعمال دفعاته يقصّران الوقت بوضوح. القياس الحقيقي
(زمن الإطار مقابل 41.7 ms لـ 24fps و33.3 ms لـ 30fps) على الهاتف فقط؛ إن نجح `quick` يأتي `PRESET=strong` بما يضيفه (720p و150000 خطوة).

## التدريب القوي (أفضل جودة وسرعة ودقة)

```bash
PRESET=strong bash run_all.sh /path/to/videos/
```

| ماذا | ليش |
|---|---|
| **معلّم أقوى: Real-ESRGAN x4plus** (16.7 مليون معامل) بدل x4v3 | الطالب لا يتفوق على معلّمه؛ x4plus هو نموذج الصور في التطبيق، أقوى بكثير من x4v3، وثقيل جداً للفيديو على الجوال فيُستخدم معلّماً فقط. الطالب يبدأ من طبقات x4v3 ثم يتعلم نحو x4plus |
| **الكرت الثاني للمعلّم** (إن وُجد كرتان) | المعلّم أثقل 20 مرة: يشتغل على الكرت الثاني في الخلفية ويملأ مخزناً، والطالب على الأول؛ كل دفعة تُستخدم 8 مرات كحد أقصى مع قلب/تدوير عشوائي |
| **دخل مضغوط مثل فيديو الإنترنت** (70% JPEG بجودة 30-90) | المعلّم يرى نفس الدخل المضغوط، فيتعلم الطالب تنظيف المربعات والتشويش، لا التكبير فقط |
| **خسارة الطيف (FFT)** | تفاصيل وحدّة أدق |
| **فروع RepConv** وقت التدريب | تتدمج في طبقة 3x3 واحدة عند التصدير (مختبر: فرق أقل من 0.000001): **نفس السرعة على الجوال** بتدريب أقوى |
| **الطلاب الثلاثة** | الجوال يختار أسرعهم الناجح: `lite_s` تقديره 8 ms للإطار (ثلث استهلاك x4v3 على المعالج العصبي) |
| **QAT** لمدة 6000 خطوة بمعدل 5e-5 | وصفة sweep C التي نجحت على S25 Ultra (سعة 0.42، PSNR 42.3) |
| **بيانات** | فيديو HDR يتحول لألوان SDR صحيحة؛ الذاكرة تحت `MAX_GB`؛ الملف التالف يُتخطى؛ `EVERY` يأخذ الإطارات من الفيلم كله |

`python test_ladder.py` يفحص الدمج والمعلّم قبل التدريب.

## إدخال النتائج في SR Bench

1. ارفع `out/ladder-pack.zip` إلى إصدار اسمه `sr-ladder` (من صفحة Releases أو: `gh release create sr-ladder out/ladder-pack.zip --prerelease`).
2. GitHub ← Actions ← «SR bench package» ← Run workflow: `ladder_release` = `sr-ladder` (و`ladder_only` مفعّل = قياس قصير).
3. على الجوال: تطبيق SR Bench ← «ابدأ». يطلع لكل طالب: `<name>_mm` و`<name>_qat` (سعة النمط وPSNR مقابل نموذجه العائم)،
   وزمن `<name>-1280x720-a8w8qat.onnx` / `lite-854x480-a8w8qat.onnx` / `lite-960x540-a8w8qat.onnx`.

## شروط القبول (لكل نموذج، أي واحد ما يحققها كلها ما يندمج)

1. الزمن على S25 Ultra ≤ 41.7 ms (24 fps) من SR Bench.
2. سعة النمط ≤ 1.0 وPSNR ≥ 37 dB على الجوال (`_qat`).
3. أوضح بوضوح من مسار GPU الحالي: صور `out/eval/sbs_*.png` (عمود «GPU path» = نسخة numpy من shader التطبيق) ثم تجربة بالعين في التطبيق.

## مقارنة نماذج جاهزة (EfRLFN) بدل تدريب طالب جديد

`efrlfn.py` = نموذج **EfRLFN** (ICLR 2026، MIT، 503,894 معامل، ~116 GMAC لإطار 640x360 مقابل ~279 لـ x4v3؛ بأسماء طبقات الكود الرسمي نفسها، والاختبار يثبّت أن مخرجه يطابق الكود الرسمي ويقرأ نسخة MLX من Hugging Face). `compare_models.py` يقارنه مع النموذج الحالي و4xLSDIRCompactC3 على إطارات أفلامك (دخل 640x360 نظيف ومضغوط، PSNR وSSIM ودرجة الحدّة وصور جنب بعض بحجم المخرج الحقيقي):

```bash
python compare_models.py --data clips/ --out out/compare --model x4v3=realesr-general-x4v3.pth --model efrlfn=EfRLFN-4x-model.pt --model lsdir=4xLSDIRCompactC3.safetensors
```

في Colab: `colab/compare.ipynb` (Run all؛ بلا تدريب). **غير معروف حتى الآن:** جودة EfRLFN مقابل x4v3 على أفلامنا، وهل يقبل HTP نحو 18 tanh و6 كتل ECA بدقة W8A8 وبأي زمن. إن فاز في الصور: `python efrlfn.py export --weights EfRLFN-4x-model.pt --size 640x360 --out efrlfn-640x360.onnx` ثم تكميم W8A8 (معايرة/QAT كما في `qat_ladder.py`) وقياس في SR Bench على S25 Ultra وSD888؛ لا يدخل التطبيق قبل قياس الهاتف.
