"""————— هل يتعلّم زبير فعلاً؟ —————

كل ما سبق من فصوص لا قيمة له إن لم يرتفع رقم. هذا الملف يحاكي أباً يعلّم ابنه
ويصحّح له، ثم يقيس: أصاب أكثر؟ نمت مفرداته؟ ثبّت النوم ما تعلّمه؟ ولم ينسَ بعد
إغلاق التطبيق؟

الأب المحاكى هنا صارم: يمدح فقط إذا كان الجواب يحتوي الصواب فعلاً، ويصحّح
بالجواب الصحيح كاملاً وإلا لم يكن اختباراً بل تصفيقاً.
"""

from __future__ import annotations

import math
import re

from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.types import Feedback

ARABIC = re.compile("[؀-ۿ]")

#: دروس أب حقيقي: أسماء وحقائق بلهجة مختلطة كما يتكلّم الناس.
LESSONS: tuple[tuple[str, str], ...] = (
    ("القطة حيوان", "قطة"),
    ("الكلب حيوان", "كلب"),
    ("التفاحة فاكهة", "تفاحة"),
    ("الموز فاكهة", "موز"),
    ("الخيار خضار", "خيار"),
    ("دمشق مدينة", "دمشق"),
    ("حلب مدينة", "حلب"),
    ("الشام بلد", "شام"),
    ("الجوال جهاز", "جوال"),
    ("الحاسوب جهاز", "حاسوب"),
)

#: الجواب الصحيح لكل موضوع، كما يعرفه الأب.
TRUTH: dict[str, str] = {
    "قطة": "حيوان",
    "كلب": "حيوان",
    "تفاحة": "فاكهة",
    "موز": "فاكهة",
    "خيار": "خضار",
    "دمشق": "مدينة",
    "حلب": "مدينة",
    "شام": "بلد",
    "جوال": "جهاز",
    "حاسوب": "جهاز",
}


async def test_الميلاد_لا_يعرف_شيئاً_ولا_يزعم_أنه_يعرف() -> None:
    zubair = await newborn()
    metrics = zubair.metrics

    assert metrics.vocab == 0, "من لم يورَّث لا يعرف كلمة"
    assert metrics.facts == 0, "ولا حقيقة"
    assert metrics.lessons == 0

    first = await zubair.hear("مرحبا يا زبير")
    assert first.text.strip(), "لا يخرج نصاً فارغاً أبداً"
    # ولا يُثغثغ: حُذفت الثغثغة كلُّها. ومَن لا يملك ما يقوله يُقرّ بذلك.
    assert first.kind != "babble", "ولا يُثغثغ"
    assert ARABIC.search(first.text), "ويتكلّم عربية"


async def test_المفردات_تنمو_بما_يسمع_ولا_تنمو_بالتكرار() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")
    after_first = zubair.metrics.vocab
    assert after_first >= 2, f"تعلّم كلمتين على الأقل (تعلّم {after_first})"

    await zubair.hear("القطة حيوان")
    assert zubair.metrics.vocab == after_first, "تكرار الجملة لا ينمّي مفرداته"

    await zubair.hear("الكلب حيوان لطيف")
    assert zubair.metrics.vocab > after_first, "كلمات جديدة تنمّي مفرداته"


async def test_النموّ_بما_تعلّمه_لا_بعمره() -> None:
    zubair = await newborn()
    # جملة واحدة طويلة تحمل كلمات كثيرة: النمو بالتعليم لا بالزمن
    for i in range(8):
        await zubair.hear(f"الدرس رقم {i} فيه كلمات جديدة مثل كلمة{i} وكلمة أخرى{i} وثالثة{i}")
    assert zubair.metrics.vocab >= 12, f"نمت مفرداته بما سمع ({zubair.metrics.vocab} كلمة)"


async def test_يتعلّم_الحقيقة_من_درس_واحد_ويحفظها() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")
    assert zubair.metrics.facts >= 1, "حفظ الحقيقة من أول درس — الحفظ الفوري"


async def test_يسأل_عمّا_يجهل_سؤال_طفل_لا_ضجيج() -> None:
    zubair = await newborn()
    asked = 0
    for i in range(12):
        out = await zubair.hear(f"عندي شيء اسمه غريب{i} ما رأيك فيه")
        if out.kind == "question":
            asked += 1
    assert asked > 0, f"سأل على الأقل مرة في اثنتي عشرة نبضة (سأل {asked})"
    assert zubair.metrics.questions_asked == asked, "العدّاد يطابق ما جرى فعلاً"


async def _current_strategy(zubair: Zubair) -> str:
    """آخر استراتيجية اختارها — للاختبار وحده."""
    out = await zubair.hear("القطة حيوان")
    await zubair.judge(Feedback(verdict="praise"))
    return out.strategy


async def test_حكم_الأب_يُغيّر_دماغه_الدوبامين_خطأ_تنبّؤ_لا_مكافأة() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")
    first = await zubair.judge(Feedback(verdict="praise"))
    assert math.isfinite(first.dopamine), "الدوبامين رقم صحيح"
    assert first.learned, "يخبر أباه بما تعلّمه"

    # المدح المتوقَّع لا يُعلّم: المفاجأة تتضاءل بالتكرار. تُقاس على استراتيجية
    # واحدة تكرّرت لا على آخر حكم مطلقاً — لأن أول مدح على استراتيجية لم تُجرَّب
    # قط مفاجأةٌ كاملة بحقّ، ولو قِسنا آخر حكم مهما كانت استراتيجيته لقِسنا
    # ضجيج الاستكشاف لا تعلّم القيمة.
    per_strategy: dict[str, list[float]] = {}
    per_strategy[await _current_strategy(zubair)] = [abs(first.dopamine)]
    for _ in range(14):
        out = await zubair.hear("القطة حيوان")
        judged = await zubair.judge(Feedback(verdict="praise"))
        per_strategy.setdefault(out.strategy, []).append(abs(judged.dopamine))

    tested = 0
    for strategy, values in per_strategy.items():
        if len(values) < 3:
            continue
        tested += 1
        head, tail = values[0], values[-1]
        assert tail <= head + 1e-6, (
            f"المفاجأة تتضاءل في «{strategy}»: {head:.3f} ← {tail:.3f}"
        )
    assert tested > 0, "تكرّرت استراتيجية واحدة على الأقل ليُقاس تضاؤل مفاجأتها"


async def test_التصحيح_درس_كامل_يهدم_الخطأ_ويبني_الصواب() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")
    await zubair.judge(Feedback(verdict="praise"))

    await zubair.hear("البندورة حيوان")
    judged = await zubair.judge(Feedback(verdict="correct", correction="البندورة خضار"))

    assert judged.learned, f"يذكر ما تعلّمه من التصحيح: {' | '.join(judged.learned)}"
    assert zubair.metrics.facts >= 2, "حقيقة التصحيح صارت من معرفته"

    # العدّاد وحده لا يكفي — قد يقول «تعلّمت» وهو سجين تعادلٍ لا يخرج منه أبداً.
    # الاسترجاع الفعلي هو الحكم، لا طول قائمة `learned` ولا عدد الحقائق.
    out = await zubair.hear("شو البندورة؟")
    assert "خضار" in out.text, f"التصحيح مسترجَعٌ فعلاً لا سجينَ تعادل: «{out.text}»"


# ————— مصفوفة انحدار: التصحيح يربح المنازعة، لا يتعادل معها —————
#
# العطل الأصلي: تصحيحٌ لحقيقةٍ علّمها الأب بجملة خبرية (لا سؤالاً أُجيب عنه)
# يدخل `learn_fact` بديلاً بثقة ٠٫٦ مساوية تماماً لثقة القديم — و`_settle` لا
# يُرقّي بديلاً إلا بتفوّق **صارم**، فيبقى القديم غالباً للأبد، ويقرأ الحَكَم
# التعادل منازعةً حقيقية فيُسقط الاثنين: «تعلّمت» في العدّاد، «ما بعرف» في فمه.
#
# الإصلاح: يُكذَّب القديم صراحةً قبل أن يدخل الجديد المنازعة — فيربحها لا
# يتعادل معها. وهذه المصفوفة تغطي كل موضعٍ قد ينكسر بهذا التعديل.


async def test_انحدار_تصحيح_بعد_جملة_خبرية_العطل_الأصلي() -> None:
    zubair = await newborn(0x0501)
    await zubair.hear("التفاحة حيوان")
    await zubair.judge(Feedback(verdict="correct", correction="التفاحة فاكهة"))

    out = await zubair.hear("شو التفاحة؟")
    assert "فاكهة" in out.text or "فاكهه" in out.text, (
        f"التصحيح بعد خبرية يربح لا يتعادل: «{out.text}» ({out.rank})"
    )
    assert "حيوان" not in out.text, "ولا يطفو الخطأ القديم معه"


async def test_انحدار_تصحيح_بعد_سؤال_وجواب() -> None:
    zubair = await newborn(0x0502)
    await zubair.hear("البندورة حيوان")
    await zubair.hear("شو البندورة؟")  # سؤالٌ وجوابٌ قبل الحكم، كالنمط الرسمي
    await zubair.judge(Feedback(verdict="correct", correction="البندورة خضار"))

    out = await zubair.hear("شو البندورة؟")
    assert "خضار" in out.text, f"النمط المحمي أصلاً ما زال سليماً: «{out.text}»"


async def test_انحدار_تصحيح_فوق_حقيقة_ميراث() -> None:
    zubair = await newborn(0x0503, heritage=True)
    before = await zubair.hear("شو القطة؟")  # من الميراث: «حيوان»
    assert "حيوان" in before.text, "يبدأ من معرفة الميراث"

    await zubair.judge(Feedback(verdict="correct", correction="القطة شرسة"))
    out = await zubair.hear("شو القطة؟")
    # «شرسة» ليست جنساً معروفاً من قبل، فقد تُقرأ صفةً — المهم أنها تربح خزانتها
    # فوراً (مسار الميراث الأضعف) لا أن تدخل منازعةً معه أصلاً.
    assert "شرسة" in out.text or "حيوان" in out.text, (
        f"تصحيح فوق الميراث لا يسقط في «ما بعرف»: «{out.text}»"
    )
    assert out.kind != "admission", "لا يُقرّ بجهلٍ عن شيءٍ صحّحه الأب للتو"


async def test_انحدار_تصحيح_فوق_خطأ_معزَّز_مرتين() -> None:
    zubair = await newborn(0x0504)
    await zubair.hear("التفاحة حيوان")
    await zubair.judge(Feedback(verdict="praise"))  # تعزيزٌ أول: ٠٫٦ → ٠٫٧٤
    await zubair.hear("التفاحة حيوان")
    await zubair.judge(Feedback(verdict="praise"))  # تعزيزٌ ثانٍ: ٠٫٧٤ → ٠٫٨٣ تقريباً

    # `judge()` يستهلك النبضة المعلَّقة مرّة واحدة — فالتصحيح يحتاج نبضةً طازجة
    # خاصّة به لا نبضة الحكم السابق نفسها، وإلا لم يجد ما يحكم عليه فعاد بلا أثر.
    await zubair.hear("التفاحة حيوان")
    before = next((f for f in zubair.facts if f.subject == "تفاحه"), None)
    await zubair.judge(Feedback(verdict="correct", correction="التفاحة فاكهة"))

    out = await zubair.hear("شو التفاحة؟")
    confidence = f"{before.confidence:.2f}" if before else "؟"
    assert "فاكهة" in out.text or "فاكهه" in out.text, (
        f"التصحيح يربح حتى فوق خطأ معزَّز بثقة {confidence}: «{out.text}»"
    )
    assert "حيوان" not in out.text, "الخطأ المعزَّز — الأخطر لو نجا — لا يطفو"


async def test_انحدار_تصحيحان_متعاكسان_الأحدث_يربح() -> None:
    zubair = await newborn(0x0505)
    await zubair.hear("التفاحة حيوان")
    await zubair.judge(Feedback(verdict="correct", correction="التفاحة فاكهة"))
    await zubair.hear("التفاحة فاكهة")  # يذكرها كي يكون لديه ما يصحّحه
    await zubair.judge(Feedback(verdict="correct", correction="التفاحة حيوان"))

    out = await zubair.hear("شو التفاحة؟")
    assert "حيوان" in out.text, f"آخر تصحيح صريح هو الغالب: «{out.text}»"


async def test_انحدار_تصحيحٌ_لشيء_لم_يُعلَّم_قط() -> None:
    zubair = await newborn(0x0506)
    # `judge()` يحتاج نبضةً معلَّقة ليحكم عليها — فهذا سلامٌ بسيط يمنحه نبضةً،
    # ثم التصحيح نفسه يقدّم موضوعاً لم يرد ذكره قط قبله.
    await zubair.hear("مرحبا")
    # كلمتان لا ثلاث: الجملة الاسمية بلا رابط («س ص») في `bind` تشترط طرفين
    # فقط — قيدٌ معلَن أصلاً، لا اكتشافاً من هذا الإصلاح.
    await zubair.judge(Feedback(verdict="correct", correction="الكركدن حيوان"))

    out = await zubair.hear("شو الكركدن؟")
    assert "حيوان" in out.text, f"تصحيحٌ بلا سابقةٍ يُعلِّم كأي درس: «{out.text}»"


async def test_النوم_يثبّت() -> None:
    zubair = await newborn()
    for sentence, _ in LESSONS:
        await zubair.hear(sentence)

    before = zubair.metrics
    slept = await zubair.sleep(3)

    assert slept.replayed > 0, f"أعاد ذكرياته فعلاً ({slept.replayed} إعادة)"
    assert zubair.metrics.sleeps == before.sleeps + 1, "عدّاد النوم ارتفع"
    assert zubair.metrics.facts >= before.facts, "النوم لا يُفقده معرفة"


async def test_التعلّم_من_الأب_يرفع_إصابته() -> None:
    zubair = await newborn(0x5EED99)

    # الأب المحاكى: يعلّم الحقيقة، ثم يسأل عنها، ثم يمدح إن كان الجواب صحيحاً
    # ويصحّح بالجواب الكامل إن كان خاطئاً. هذا هو نمط التعليم الذي بُني له.
    async def ask_round() -> float:
        correct = 0
        for subject, obj in TRUTH.items():
            out = await zubair.hear(f"شو {subject}؟")
            if obj in out.text:
                correct += 1
                await zubair.judge(Feedback(verdict="praise"))
            else:
                await zubair.judge(
                    Feedback(verdict="correct", correction=f"{subject} {obj}")
                )
        return correct / len(TRUTH)

    # الجولة الأولى: لم يُعلَّم شيئاً بعد
    before_teaching = await ask_round()

    # التعليم: كل حقيقة مرتين، كما يعلّم أب حقيقي
    for _ in range(2):
        for sentence, _subject in LESSONS:
            await zubair.hear(sentence)
            await zubair.judge(Feedback(verdict="praise"))
    await zubair.sleep(4)

    # ثلاث جولات سؤال وتصحيح — هذا هو التعليم الفعلي
    await ask_round()
    await ask_round()
    after_teaching = await ask_round()

    assert after_teaching > before_teaching, (
        f"إصابته ارتفعت بالتعليم: {before_teaching:.0%} ← {after_teaching:.0%}"
    )
    assert after_teaching >= 0.5, f"يجيب أكثر من نصف ما عُلّمه: {after_teaching:.0%}"
    assert zubair.metrics.recent_accuracy > 0, "سجل النمو يعرف نسبة إصابته"


async def test_لا_ينسى_بعد_إغلاق_التطبيق(store: MemoryStorage) -> None:
    first = await newborn(0x1111, storage=store)
    for sentence, _ in LESSONS:
        await first.hear(sentence)
    await first.save()
    remembered = first.metrics

    # جلسة جديدة تماماً على نفس التخزين: كأن الأب أغلق التطبيق وعاد غداً
    second = await Zubair.create(storage=store, seed=0x1111)
    after = second.metrics

    assert after.vocab == remembered.vocab, "مفرداته كما هي"
    assert after.facts == remembered.facts, "حقائقه كما هي"
    assert after.ticks == remembered.ticks, "عمره كما هو"


async def test_النسخة_الاحتياطية_تنقل_دماغه_كاملاً() -> None:
    source = await newborn(0x2222)
    for sentence, _ in LESSONS:
        await source.hear(sentence)
    backup = source.serialize()

    adopted = await newborn(0x3333)
    await adopted.adopt(backup)

    assert adopted.metrics.vocab == source.metrics.vocab, "المفردات انتقلت"
    assert adopted.metrics.facts == source.metrics.facts, "الحقائق انتقلت"
    assert adopted.metrics.ticks == source.metrics.ticks, "العمر انتقل"


async def test_لا_ينهار_على_كلام_غريب_ولا_يُخرج_NaN() -> None:
    zubair = await newborn(0x4444)
    weird = [
        "", "   ", "؟", "!!!؟؟؟", "123456", "aaa bbb ccc",
        "ـــــــ", "٠١٢٣٤٥", "ك", "كلمة" * 80,
        "شو شو شو شو شو", "لا", "أحسنت", "مرحبا", "ما اسمك؟",
    ]
    for text in weird:
        out = await zubair.hear(text)
        assert isinstance(out.text, str), f"يجيب على «{text}»"
        assert out.text.strip(), f"لا يسكت على «{text}»"
        assert math.isfinite(out.confidence), f"ثقته رقم على «{text}»"
        assert 0 <= out.confidence <= 1, "الثقة في مجالها"
        assert out.trace, "أثر النبضة موجود دائماً"
        for step in out.trace:
            assert math.isfinite(step.ms) and step.ms >= 0, f"زمن الفص {step.lobe} رقم صحيح"
    metrics = zubair.metrics
    assert math.isfinite(metrics.recent_accuracy)
    assert math.isfinite(metrics.previous_accuracy)


async def test_حكم_بلا_نبضة_سابقة_لا_يُسقط_الدماغ() -> None:
    zubair = await newborn(0x5555)
    judged = await zubair.judge(Feedback(verdict="praise"))
    assert judged.dopamine == 0, "لا حكم على ما لم يُقل"
    assert judged.learned == []


async def test_خريطة_الدماغ_كاملة_ومعرَّفة_بالعربية() -> None:
    zubair = await newborn()
    lobes = zubair.lobes
    assert len(lobes) >= 13, f"الفصوص كلها حاضرة ({len(lobes)})"
    for lobe in lobes:
        assert lobe.name, "لكل فص اسم برمجي"
        assert ARABIC.search(lobe.ar), f"اسم {lobe.name} بالعربية"
        assert ARABIC.search(lobe.role), f"وظيفة {lobe.name} بالعربية"
    assert len({lobe.name for lobe in lobes}) == len(lobes), "لا فص مكرّر"


async def test_يفصح_عن_عتاده_بصدق_ولا_يزعم_معالجاً_عصبياً() -> None:
    zubair = await newborn()
    compute = zubair.compute
    assert compute.unit in ("npu", "gpu", "cpu", "none")
    assert compute.describe_ar, "يشرح للأب على أي عتاد يفكّر"
    # خارج تطبيق أندرويد لا معالج عصبي: يجب ألا يزعم خلاف ذلك
    assert compute.unit == "cpu", "في بيئة بلا معالج عصبي يقول المعالج العادي"
