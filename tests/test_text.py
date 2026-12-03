"""————— اختبار الحاسّة ومنطقة شكل الكلمة —————

كل اختبار هنا يقيس وظيفة لا وجود دالّة: التطبيع يُقاس بأن صورتين لكلمة واحدة
تصيران سلسلة واحدة، وشكل الكلمة يُقاس برقمَي تشابه مرتَّبين، والمعجم يُقاس بعدّاد
يرتفع وحجم لا ينمو بالتكرار، والاستعادة تُقاس بتطابق التمثيل عدداً عدداً بعد أن
يمرّ على JSON.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence

import numpy as np

from zubair.brain.core.tensor import cosine, vec
from zubair.brain.core.text import (
    Lexicon,
    hash_char_features,
    normalize_arabic,
    tokenize,
    tokenize_surface,
)
from zubair.brain.core.types import DIMS


def features(word: str, dim: int = DIMS.word) -> np.ndarray:
    """ملامح كلمة في بُعد المعجم — مختصر يتكرّر في كل اختبارات الشكل."""
    return hash_char_features(word, vec(dim))


def similarity(a: str, b: str, dim: int = DIMS.word) -> float:
    return cosine(features(a, dim), features(b, dim))


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


# ————— التطبيع —————


def test_التطبيع_يوحّد_صور_الكلمة_الواحدة() -> None:
    # الألفات: أب يكتب على جوال لا يضع الهمزات نصف الوقت
    assert normalize_arabic("أسد") == "اسد"
    assert normalize_arabic("آسد") == "اسد"
    assert normalize_arabic("إسد") == "اسد"
    assert normalize_arabic("ٱسد") == "اسد"
    assert normalize_arabic("أسد") == normalize_arabic("اسد")

    # التاء المربوطة والياء المقصورة
    assert normalize_arabic("مدرسة") == normalize_arabic("مدرسه")
    assert normalize_arabic("مدرسة") == "مدرسه"
    assert normalize_arabic("على") == normalize_arabic("علي")

    # المدّ العاطفي: «سلاااام» و«سلاام» انفعال واحد لا كلمتان
    assert normalize_arabic("سلاااام") == normalize_arabic("سلاام")
    assert normalize_arabic("سلاااام") == "سلاام"
    assert normalize_arabic("حلوووو") == "حلوو"
    # ولا يُقلَّص إلى حرف واحد: «مد» و«مدّ» يجب أن يبقيا مختلفين
    assert normalize_arabic("مدّ") == "مد"

    # التشكيل والتطويل
    assert normalize_arabic("سَلَامٌ عَلَيْكُمْ") == "سلام عليكم"
    assert normalize_arabic("قِطَّة") == "قطه"
    assert normalize_arabic("ســلام") == "سلام"

    # الأرقام: تُوحَّد ولا تُقلَّص، فـ«333» عدد لا مدّ
    assert normalize_arabic("٢٠٢٤") == "2024"
    assert normalize_arabic("۵") == "5"
    assert normalize_arabic("3333") == "3333"
    assert normalize_arabic("٣٣٣٣") == "3333"

    # المسافات والحدود
    assert normalize_arabic("  مرحبا   بك ") == "مرحبا بك"
    assert normalize_arabic("") == ""

    # ثبات: التطبيع المكرّر لا يغيّر شيئاً، وهذا شرط أن تكون مفاتيح المعجم مستقرّة
    for sample in ("أسد", "مدرسة", "سلاااام", "سَلَامٌ عَلَيْكُمْ", "٢٠٢٤"):
        once = normalize_arabic(sample)
        assert normalize_arabic(once) == once


# ————— التجزئة —————


def test_الترميز_يعالج_جملة_فيها_ترقيم_وأرقام_هندية() -> None:
    assert tokenize("ما هذا؟ عندي ٣ تفاحات، وكتاب واحد.") == [
        "ما", "هذا", "عندي", "3", "تفاحات", "وكتاب", "واحد",
    ]
    assert tokenize("قال لي: «القطة حيوان» — ثم صمت!") == [
        "قال", "لي", "القطه", "حيوان", "ثم", "صمت",
    ]
    assert tokenize("ابن-عمي 'كتاب' (جديد)") == ["ابن", "عمي", "كتاب", "جديد"]
    assert tokenize("الساعة ١٢:٣٠ صباحاً") == ["الساعه", "12", "30", "صباحا"]

    # أدوات الاستفهام وحروف الجرّ محفوظة: هي حاملة القصد، وحذفها يمحو السؤال
    assert tokenize("من أين أنت؟") == ["من", "اين", "انت"]
    assert tokenize("هل هذا لي أم لك؟") == ["هل", "هذا", "لي", "ام", "لك"]

    # ترقيم محض لا يُنتج رموزاً فارغة
    assert tokenize("؟؟؟ !!!") == []
    assert tokenize("   ") == []
    assert tokenize("") == []


def test_أداةُ_الاستفهام_تُفصَل_عن_ضميرٍ_لصق_بها() -> None:
    """«ماهو الوقت» كما يكتبها الأب على جواله — وهي كلمتان في العربية.

    وتركُها ملتصقةً لا يُفسد التجزئة وحدها: قِيس على جملة الأب هذه بعينها فلم
    تُقرأ سؤالاً أصلاً (ليست «ماهو» أداةً في أي قائمة)، فقُرئت جملةً اسمية
    تعليمية — فحفظ «ماهو ← وقت» وقال «أخذتها».
    """
    assert tokenize("ماهو الوقت") == ["ما", "هو", "الوقت"]
    assert tokenize("شوهي القطة؟") == ["شو", "هي", "القطه"]
    assert tokenize("وينهم؟") == ["وين", "هم"]

    # وما يلتبس بكلمةٍ قائمة لا يُقصّ: «منهم» جارٌّ ومجرور، و«ماهية» اسم
    assert tokenize("خرجت منهم") == ["خرجت", "منهم"]
    assert tokenize("ماهية الشيء") == ["ماهيه", "الشيء"]
    assert tokenize("هو ماهر") == ["هو", "ماهر"]

    # والصورةُ الأصلية تُقصّ كما يُقصّ المطبَّع، وإلا انقطع قرنُ الصورة بمفتاحها
    # فتكلّم بالمطبَّع: «الزرافه» وأبوه كتب «الزرافة»
    assert tokenize_surface("ماهي الزرافة؟") == ["ما", "هي", "الزرافة"]


# ————— شكل الكلمة —————


def test_ملامح_الحروف_تُقرّب_الجذر_الواحد() -> None:
    root = similarity("يكتب", "كاتب")
    stranger = similarity("يكتب", "برتقال")

    # الرقمان مقيسان لا مفترضان
    assert root > 0.4, f"شبه الجذر الواحد ضعيف: {root:.3f}"
    assert root > stranger + 0.2, (
        f"الترتيب انقلب: يكتب/كاتب={root:.3f} ويكتب/برتقال={stranger:.3f}"
    )

    # القياس على مجموعتين لا على زوج واحد: الهاش في ٤٨ بُعداً يُصيب زوجاً
    # بالمصادفة، فالحكم على المتوسط
    root_pairs = [
        ("يكتب", "كاتب"), ("كتب", "مكتوب"), ("يلعب", "لاعب"),
        ("مدرسه", "يدرس"), ("يشرب", "شارب"),
    ]
    stranger_pairs = [
        ("يكتب", "برتقال"), ("يكتب", "شمس"), ("كاتب", "قمر"), ("يلعب", "تفاحه"),
        ("مدرسه", "سياره"), ("يشرب", "جبل"), ("كتب", "زهره"),
    ]
    root_mean = mean([similarity(a, b) for a, b in root_pairs])
    stranger_mean = mean([similarity(a, b) for a, b in stranger_pairs])
    assert root_mean > stranger_mean + 0.25, (
        f"الفصل بين المجموعتين ضعيف: أقارب={root_mean:.3f} وغرباء={stranger_mean:.3f}"
    )

    # وفي ٦٤ بُعداً يجب أن يبقى الترتيب نفسه. (كان الرقمُ `DIMS.char_features`: حقلٌ لا يقرؤه الإنتاج —
    # ملامحُ الحروف تُحسَب بطول ما يُعطاه `hash_char_features` وهو `DIMS.word` — فحُذف وبقي القياسُ.)
    wide = 64
    root_wide = mean([similarity(a, b, wide) for a, b in root_pairs])
    stranger_wide = mean([similarity(a, b, wide) for a, b in stranger_pairs])
    assert root_wide > stranger_wide + 0.25, (
        f"الفصل في ٦٤ بُعداً ضعيف: {root_wide:.3f} مقابل {stranger_wide:.3f}"
    )


def test_ملامح_الحروف_ثابتة_ومسوّاة_الطول() -> None:
    a = features("كتاب")
    b = features("كتاب")
    assert np.array_equal(a, b)
    assert cosine(a, features("كتاب")) == 1

    # الطول واحد كي لا يصير التشابه دالّة على طول الكلمة
    length = math.sqrt(float((a.astype(np.float64) ** 2).sum()))
    assert abs(length - 1) < 1e-5, f"الطول ليس واحداً: {length}"

    # الكلمة الفارغة والأبعاد الصغيرة والمتجه الصفري: لا استثناء ولا NaN
    assert np.all(features("") == 0)
    tiny = hash_char_features("كتاب", vec(4))
    assert bool(np.isfinite(tiny).all())
    assert hash_char_features("كتاب", vec(0)).size == 0
    # التطبيع يسبق التجزيء: «كتاب» و«كِتَاب» شكل واحد
    assert cosine(features("كتاب"), features("كِتَاب")) == 1


# ————— المعجم —————


def test_المعجم_ينمو_بالكلمة_الجديدة_ولا_ينمو_بتكرارها() -> None:
    lexicon = Lexicon()
    assert lexicon.size == 0

    first = lexicon.perceive("القطة حيوان لطيف", True)
    assert first.tokens == ["القطه", "حيوان", "لطيف"]
    assert lexicon.size == 3
    assert first.unknown == ["القطه", "حيوان", "لطيف"]
    assert all(i >= 0 for i in first.ids)
    assert lexicon.count_of("القطة") == 1

    size_after_first = lexicon.size
    second = lexicon.perceive("القطة حيوان لطيف", True)
    # لا نموّ بالتكرار: نفس الأرقام ونفس الحجم
    assert lexicon.size == size_after_first
    assert second.ids == first.ids
    assert second.unknown == []
    # والعدّاد يرتفع: هذا هو الرقم الذي يُثبت أنه «سمعها مرّتين»
    assert lexicon.count_of("القطة") == 2
    assert lexicon.count_of("القطه") == 2
    assert lexicon.count_of("لطيف") == 2
    assert lexicon.count_of("برتقال") == 0

    # كلمة واحدة جديدة تزيد الحجم واحداً لا أكثر
    lexicon.perceive("القطة تشرب", True)
    assert lexicon.size == size_after_first + 1
    assert lexicon.count_of("القطة") == 3

    # `learn` المتكرّر لا يخلق صفّاً ثانياً
    assert lexicon.learn("حيوان") == lexicon.id_of("حيوان")
    assert lexicon.size == size_after_first + 1

    # الرقم والكلمة عكس بعضهما، وما خرج عن المدى يعيد None لا استثناء
    assert lexicon.word_of(lexicon.id_of("حيوان")) == "حيوان"
    assert lexicon.word_of(9999) is None
    assert lexicon.word_of(-1) is None
    assert lexicon.id_of("كلمة لم تُقل") == -1
    assert lexicon.id_of("") == -1

    # كلمة يعرفها يجب أن تُوجد ولو وصلت ملتصقة بترقيم أو محفوفة بمسافات
    assert lexicon.id_of("  حيوان!  ") == lexicon.id_of("حيوان")
    assert lexicon.id_of("«القطة»") == lexicon.id_of("القطه")
    assert lexicon.count_of("حيوان؟") == lexicon.count_of("حيوان")

    # ما ليس كلمة لا يشغل صفّاً في المعجم
    size_before = lexicon.size
    assert lexicon.learn("؟") == -1
    assert lexicon.learn("   ") == -1
    assert lexicon.learn("") == -1
    assert lexicon.size == size_before


def test_learn_new_false_لا_يسرّب_شيئاً_إلى_المعجم() -> None:
    lexicon = Lexicon()
    lexicon.perceive("القطة حيوان", True)
    size_before = lexicon.size
    count_before = lexicon.count_of("حيوان")

    evaluation = lexicon.perceive("الكلب حيوان", False)
    assert lexicon.size == size_before, "التقييم نمّى المعجم فصار يقيس الحفظ"
    assert lexicon.count_of("حيوان") == count_before, "التقييم رفع العدّاد"
    assert lexicon.count_of("الكلب") == 0
    assert evaluation.unknown == ["الكلب"]
    assert evaluation.ids == [-1, lexicon.id_of("حيوان")]

    # المجهول يُمثَّل بشكل حروفه: هذا كل ما يملكه عنه
    unknown_vec = evaluation.token_vecs[0]
    assert unknown_vec.size == DIMS.word
    assert cosine(unknown_vec, features("الكلب")) > 0.999

    # والمعروف يُمثَّل بتمثيله المتعلَّم
    known_vec = evaluation.token_vecs[1]
    row = lexicon.embedding.get(lexicon.id_of("حيوان"))
    assert cosine(known_vec, row) > 0.999
    # نسخة لا الصفّ نفسه: فصٌّ متهوّر لا يجوز أن يُتلف ذاكرة كلمة
    known_vec[0] = 12345
    assert row[0] != 12345

    # حصيلة الحروف متوسط لا مجموع
    two = lexicon.perceive("برتقال وزيتون", False)
    assert len(two.unknown) == 2
    expected = vec(DIMS.word)
    for word in two.unknown:
        expected += features(word) / len(two.unknown)
    assert cosine(two.char_bag, expected) > 0.999


def test_علامة_الاستفهام_وأدواتها_تُميّز_السؤال_من_الخبر() -> None:
    lexicon = Lexicon()

    def asks(text: str) -> bool:
        return lexicon.perceive(text, False).is_question

    for question in (
        "شو هذا؟", "شو هذا", "ما معنى قطة", "ماذا تفعل", "مين علّمك", "كيف حالك",
        "ليش زعلان", "لماذا صمت", "هل تعرفني", "أين أبي", "وين رحت", "متى تنام",
        "كم عمرك", "من علّمك هذا", "this is a question?",
    ):
        assert asks(question), f"«{question}» سؤال"

    # خبر محض
    assert not asks("القطة حيوان")
    assert not asks("أحسنت يا زبير")
    # «من» و«ما» و«كم» بعد الرمز الأول جرٌّ ونفيٌ وخبرٌ لا استفهام: بلا هذا القيد
    # يصير أكثر كلام الأب سؤالاً فيجيب زبير حيث كان يجب أن يتعلّم
    assert not asks("خرجت من البيت")
    assert not asks("أعطيتك كم قلم")
    assert not asks("أنا ما بعرف")


def test_top_words_يُظهر_أكثر_ما_يقوله_الأب_بترتيب_ثابت() -> None:
    lexicon = Lexicon()
    lexicon.perceive("القطة حيوان", True)
    lexicon.perceive("القطة تشرب حليب", True)
    lexicon.perceive("القطة نائمة", True)
    lexicon.perceive("حليب بارد", True)

    top = lexicon.top_words(3)
    assert len(top) == 3
    assert top[0] == ("القطه", 3)
    assert top[1] == ("حليب", 2)
    # التساوي يُفكّ بالأقدم تعلّماً: «حيوان» قبل «تشرب»
    assert top[2] == ("حيوان", 1)

    assert lexicon.top_words(0) == []
    assert len(lexicon.top_words(100)) == lexicon.size

    # كلمة تُعلَّم بلا أن تُسمع في جملة ليست من كلامه
    lexicon.learn("عصفور")
    assert all(count > 0 for _, count in lexicon.top_words(100))
    assert len(lexicon.top_words(100)) == lexicon.size - 1


def test_التمثيل_الابتدائي_يحمل_تخميناً_صرفياً() -> None:
    lexicon = Lexicon()
    for word in ("يكتب", "كاتب", "برتقال"):
        lexicon.learn(word)

    def row(word: str) -> np.ndarray:
        return lexicon.embedding.get(lexicon.id_of(word))

    near = cosine(row("يكتب"), row("كاتب"))
    far = cosine(row("يكتب"), row("برتقال"))
    assert near > far + 0.2, (
        f"التمثيل الابتدائي بلا بنية صرفية: قريب={near:.3f} بعيد={far:.3f}"
    )
    # ومع ذلك ليس تمثيلاً واحداً: كلمتان متشابهتان شكلاً تبقيان مميَّزتين
    assert near < 0.999


# ————— الحفظ والاستعادة —————


def test_save_load_يعيد_المعجم_كما_كان_بعد_مروره_على_JSON() -> None:
    original = Lexicon()
    original.perceive("القطة حيوان لطيف", True)
    original.perceive("القطة تشرب حليب", True)
    original.perceive("حليب بارد", True)

    state = original.save()
    # يجب أن تكون الحالة JSON عادية لا مصفوفات: هذا شرط عقد التوصيل
    round_tripped = json.loads(json.dumps(state, ensure_ascii=False))

    restored = Lexicon()
    restored.load(round_tripped)

    assert restored.size == original.size
    assert list(restored.words()) == list(original.words())

    for word in original.words():
        id_ = original.id_of(word)
        assert restored.id_of(word) == id_, f"تغيّر رقم «{word}» بعد الاستعادة"
        assert restored.word_of(id_) == word
        assert restored.count_of(word) == original.count_of(word), f"تغيّر عدّاد «{word}»"
        # التمثيل عدداً عدداً: تقارب ليس كافياً هنا، فالحفظ يجب أن يكون أميناً
        assert np.array_equal(
            restored.embedding.get(id_), original.embedding.get(id_)
        ), f"تغيّر تمثيل «{word}»"

    assert restored.top_words(5) == original.top_words(5)

    # ومعجم مستعاد يعمل: كلمة معروفة تُدرَك معروفة، وجديدة تنمو من حيث توقّف
    percept = restored.perceive("القطة حيوان", True)
    assert percept.ids == [original.id_of("القطه"), original.id_of("حيوان")]
    assert restored.count_of("القطة") == original.count_of("القطة") + 1
    grown = restored.learn("عصفور")
    assert grown == original.size
    assert restored.word_of(grown) == "عصفور"


# ————— الميراثُ ليس كلاماً سمعه من أبيه —————
#
# كانت جملُ الميراث تمرّ على `perceive` كما يمرّ كلامُ الأب، فترفع عدّادَه. قِيس على وليدٍ لم يسمع من أبيه حرفاً: ٧٨٦ كلمةً كلُّها
# «سمعها منه» (`مدينه` ٢٩ مرّة)، و`top_words` («أكثرُ ما يقوله الأب») ألفاظُ الميراث، و١٧ فجوةً من ٧٧ وُسمت «ما تكرّر على لسانك».


async def test_الميراث_يُعَدّ_في_عدّاده_لا_في_ما_سمعه_من_أبيه() -> None:
    from conftest import newborn

    from zubair.brain.core.hunger import HEARD_FROM_YOU, gaps_of

    child = await newborn(heritage=True)
    lexicon = child.lexicon
    assert lexicon.size > 700, "الفرض: ورث مفرداتِه"
    assert lexicon.top_words(5) == [], "لم يقل أبوه شيئاً بعد — فلا «أكثرُ ما يقوله»"
    assert all(lexicon.count_of(word) == 0 for word in lexicon.words()), "ولا كلمةَ «سمعها من أبيه»"
    assert lexicon.inherited_count_of("مدينة") > 0, "وعدُّها في الميراث محفوظٌ في عدّاده"
    heard = [gap.shown for gap in gaps_of(child, child.appetite, limit=0) if gap.why == HEARD_FROM_YOU]
    assert heard == [], f"فجواتٌ «تكرّرت على لسانك» ولم يقل شيئاً: {heard}"

    # وما يقوله الأبُ يُعَدّ له كما كان
    inherited = lexicon.inherited_count_of("مدينة")
    await child.hear("المدينة كبيرة", 1_700_000_000_000.0)
    await child.hear("المدينة جميلة", 1_700_000_100_000.0)
    assert lexicon.count_of("المدينة") == 2
    assert lexicon.inherited_count_of("مدينة") == inherited, "وكلامُه لا يمسّ عدّادَ الميراث"


def test_ودماغٌ_محفوظٌ_قبل_عدّاد_الميراث_يُقرأ_بلا_أن_يُنقَص_منه_شيء() -> None:
    """دماغُ الأب الحقيقي محفوظٌ بعدّادٍ واحدٍ مختلط: يُقرأ كما هو (`counts` لا يُطرَح منها تخمينٌ لما ورثه)، والميراثُ أصفار."""
    original = Lexicon()
    original.perceive("القطة حيوان", True)
    original.perceive("القطة نائمة", True)
    original.perceive("مدينة دمشق", True, inherited=True)
    state = json.loads(json.dumps(original.save(), ensure_ascii=False))

    restored = Lexicon()
    restored.load(state)
    assert restored.inherited_count_of("مدينة") == 1 and restored.count_of("مدينة") == 0, "والمفتاحُ الجديد يُحفَظ ويُستعاد"

    old = dict(state)
    del old["inherited"]
    old["counts"] = [5, 3, 1, 4, 2][: len(old["words"])]
    before = Lexicon()
    before.load(old)
    assert before.size == original.size
    assert [before.count_of(word) for word in before.words()] == old["counts"], "عدّادُه كما حُفظ تماماً"
    assert all(before.inherited_count_of(word) == 0 for word in before.words())
    again = before.save()
    assert again["counts"] == old["counts"] and again["inherited"] == [0] * before.size, "ويُكتب كما قُرئ"


def test_load_لا_يثق_بمدخله_ولا_يرمي_استثناءً_بحال() -> None:
    seed = Lexicon()
    seed.perceive("القطة حيوان", True)
    good = seed.save()
    known_id = seed.id_of("القطه")

    zeros = [0.0] * DIMS.word
    # كل واحدة من هذه حالة عطبة قد تصل من ملف قديم على جهاز الأب
    broken: list[object] = [
        None,
        "نصّ لا كائن",
        42,
        [],
        {},
        {"dim": 999, "words": [], "counts": [], "embedding": {"dim": 999, "rows": []}},
        {"dim": DIMS.word, "words": "ليست مصفوفة", "counts": [], "embedding": good["embedding"]},
        {"dim": DIMS.word, "words": ["القطه"], "counts": [1]},
        {"dim": DIMS.word, "words": ["القطه"], "counts": [1], "embedding": None},
        # كلمات أكثر من التمثيلات: لا نعرف أي صفّ لأي كلمة
        {
            "dim": DIMS.word,
            "words": ["القطه", "حيوان"],
            "counts": [1, 1],
            "embedding": good["embedding"],
        },
        # صفّ بطول خاطئ
        {
            "dim": DIMS.word,
            "words": ["القطه"],
            "counts": [1],
            "embedding": {"dim": DIMS.word, "rows": [[1, 2, 3]]},
        },
        # كلمات ليست نصوصاً
        {
            "dim": DIMS.word,
            "words": [7],
            "counts": [1],
            "embedding": {"dim": DIMS.word, "rows": [zeros]},
        },
    ]

    for state in broken:
        lexicon = Lexicon()
        lexicon.load(good)
        lexicon.load(state)  # لا يرمي
        # الحالة العطبة تُتجاهل بصمت ويُبقى على ما كان: لا معجم نصف محمَّل
        assert lexicon.size == seed.size, f"حالة عطبة أفسدت المعجم: {state}"
        assert lexicon.id_of("القطه") == known_id
        assert lexicon.count_of("القطه") == 1
        # ويبقى صالحاً للعمل بعدها
        lexicon.perceive("القطة تشرب", True)

    # قيم غير عددية داخل التمثيل تُنظَّف ولا تُسرّب NaN إلى بقية الدماغ
    row_values = [0.5] * DIMS.word
    row_values[0] = math.nan
    row_values[1] = math.inf
    dirty = {
        "dim": DIMS.word,
        "words": ["القطه"],
        "counts": [-5],
        "embedding": {"dim": DIMS.word, "rows": [row_values]},
    }
    cleaned = Lexicon()
    cleaned.load(dirty)
    assert cleaned.size == 1
    row = cleaned.embedding.get(0)
    assert bool(np.isfinite(row).all()), "NaN تسرّب إلى تمثيل كلمة"
    assert row[0] == 0
    assert row[1] == 0
    # عدّاد سالب لا معنى له فيُصفَّر
    assert cleaned.count_of("القطه") == 0
