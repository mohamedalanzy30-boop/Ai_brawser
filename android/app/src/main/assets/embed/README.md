# نموذج التضمين — أصلٌ مبنيّ لا مصدر

`model.onnx` و`vocab.txt` هنا **غير متتبَّعين في git** (١٢٩ م.ب.، أصلٌ ثنائي
مبنيّ من نموذجٍ منشور — لا شيفرة). يُنشئهما أمرٌ واحد:

```bash
pip install -e ".[embed-tools]"   # torch — مرّةً واحدة، حاسوبٌ فقط
zubair embed-model build
```

المصدر: `sentence-transformers/distiluse-base-multilingual-cased-v2` (WordPiece)،
مصدَّرٌ إلى ONNX ومكمَّمٌ int8. لماذا هذا النموذج بعينه — انظر صدر
`zubair/tools/embed_model.py`.

يقرأهما `android/app/src/main/java/com/zubair/embed/TextEmbedder.kt` — فلا بدّ
من تشغيل الأمر أعلاه مرّةً قبل بناء تطبيق أندرويد، وإلا سقط `TextEmbedder.available()`
إلى `false` بهدوء (لا يُسقط الدماغ — انظر توثيق الملف).
