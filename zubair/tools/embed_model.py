"""————— zubair embed-model: بناء نموذج التضمين المحلي —————

أداةُ حاسوبٍ بحتة، لا تمسّ `brain/` في مسار التشغيل: تُصدِّر نموذج تضمينِ
جملةٍ صغيراً متعدّد اللغات إلى ONNX، تُكمّمه int8، وتضعه في
`android/app/src/main/assets/embed/` ليقرأه `TextEmbedder.kt` على الجوال.

**لماذا هذا النموذج بعينه — قِيس لا خُمِّن:**

جُرِّب مرشّحان على أزواج عربية حقيقية (مرادفات ومتباينات معاً) بعد تصديرهما
وتكميمهما فعلياً:

| النموذج | المجزّئ | الحجم بعد التكميم | فارق التمييز |
|---|---|---|---|
| paraphrase-multilingual-MiniLM-L12-v2 | SentencePiece | 112.6 م.ب. | 0.855 |
| **distiluse-base-multilingual-cased-v2** | **WordPiece** | 128.9 م.ب. | 0.796 |

الأول أدقّ قليلاً وأصغر، لكن مجزّئه (SentencePiece بخوارزمية Viterbi) معقّدٌ
تنفيذه يدوياً في Kotlin بلا مكتبةٍ أصلية إضافية. والثاني مجزّؤه WordPiece —
خوارزميةٌ حتمية بسيطة (أطول تطابق جشع) طوبقت حرفاً بحرف مع مُجزّئ HuggingFace
الحقيقي على عيّنة عربية قبل نقلها إلى Kotlin (انظر
`TextEmbedder.kt` وقسم `WordPiece` في صدره). فقارُ الفرق بينهما (0.796 مقابل
0.855) صغيرٌ إلى جانب خطر خوارزمية مجزّئٍ مكتوبة يدوياً بلا تحقّق — فوقع
الاختيار على الثاني.

**التشغيل:**

    pip install -e ".[embed-tools]"   # تورّد torch — مرّةً واحدة، حاسوبٌ فقط
    zubair embed-model build

يكتب `model.onnx` (مكمَّم) و`vocab.txt` في
`android/app/src/main/assets/embed/` — كلاهما في `.gitignore` (أصلٌ مبنيّ لا
كود)، فيحتاج كلُّ من يستنسخ المستودع تشغيل هذا الأمر مرّةً قبل بناء التطبيق.
"""

from __future__ import annotations

import argparse
from pathlib import Path

MODEL_ID = "sentence-transformers/distiluse-base-multilingual-cased-v2"

#: مجلّد التنزيل والتصدير الوسيط — خارج المستودع، فلا يُلتقَط في git بالخطأ
WORK_DIR = Path.home() / ".cache" / "zubair-embed-model"

ASSETS_DIR = Path(__file__).resolve().parents[2] / "android" / "app" / "src" / "main" / "assets" / "embed"


def build(*, work_dir: Path = WORK_DIR, assets_dir: Path = ASSETS_DIR) -> None:
    try:
        from optimum.onnxruntime import ORTModelForFeatureExtraction, ORTQuantizer
        from optimum.onnxruntime.configuration import AutoQuantizationConfig
        from transformers import AutoTokenizer
    except ImportError as error:
        raise RuntimeError(
            'أدوات التحويل غير مثبَّتة: pip install -e ".[embed-tools]"'
        ) from error

    fp32_dir = work_dir / "fp32"
    int8_dir = work_dir / "int8"
    work_dir.mkdir(parents=True, exist_ok=True)

    print(f"يصدَّر {MODEL_ID} إلى ONNX...")
    model = ORTModelForFeatureExtraction.from_pretrained(MODEL_ID, export=True)
    model.save_pretrained(fp32_dir)
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    tokenizer.save_pretrained(fp32_dir)

    fp32_path = next(fp32_dir.glob("*.onnx"))
    print(f"الحجم قبل التكميم: {fp32_path.stat().st_size / 1024 / 1024:.1f} MB")

    print("يُكمَّم إلى int8 (ديناميكي)...")
    quantizer = ORTQuantizer.from_pretrained(fp32_dir, file_name=fp32_path.name)
    qconfig = AutoQuantizationConfig.avx2(is_static=False, per_channel=False)
    quantizer.quantize(save_dir=int8_dir, quantization_config=qconfig)

    int8_path = next(int8_dir.glob("*.onnx"))
    vocab_path = int8_dir / "vocab.txt"
    if not vocab_path.exists():
        tokenizer.save_pretrained(int8_dir)
    print(f"الحجم بعد التكميم: {int8_path.stat().st_size / 1024 / 1024:.1f} MB")

    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "model.onnx").write_bytes(int8_path.read_bytes())
    (assets_dir / "vocab.txt").write_bytes(vocab_path.read_bytes())
    print(f"كُتب إلى: {assets_dir}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zubair embed-model", description="بناء نموذج التضمين المحلي")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("build", help="يصدّر النموذج ويكمّمه ويكتبه في أصول أندرويد")
    args = parser.parse_args(argv)

    if args.action == "build":
        build()
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
