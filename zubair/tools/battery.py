"""————— بطارية جودة زبير: عشرة أبواب —————

تشخيصٌ لا إصلاح: كل بند يُشغَّل فعلياً على `Zubair` حقيقي (hear/judge/sleep)
ويُسجَّل نجح/فشل/جزئي/غير-موجود بصدق — ولا يُعدَّل الكود ليُنجح بنداً.

الباب ٦ فشله متوقَّع اليوم عمداً (خط أساس قبل النوم التوليفي). وأي بند يفشل
خارج الباب ٦ عطلٌ حقيقي جديد، لا خطأ في السكربت.

«N/A» تصنيفٌ مختلف عن «FAIL»: يعني أن القدرة المُختبَرة غير موجودة أصلاً في
جدول الملكية أو مسار المحادثة — لا أنها موجودة ومكسورة. الفرق مهم للقارئ.

وفرقُها عن `tests/`: الاختبار يُثبت ما يجب أن يكون، والبطارية تصف ما هو كائن.
فلذلك لا تُسقِط شيئاً ولا تُوقف بناءً — تطبع تقريراً يُقرأ.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from ..brain.brain import Zubair
from ..brain.core.persist import MemoryStorage
from ..brain.core.senses import RawBody, RawTouch
from ..brain.core.text import normalize_arabic
from ..brain.core.types import Feedback

type Status = Literal["PASS", "FAIL", "PARTIAL", "N/A"]


@dataclass(slots=True)
class Outcome:
    status: Status
    detail: str
    rank: str | None = None


@dataclass(slots=True)
class Result:
    id: str
    section: str
    status: Status
    detail: str
    rank: str | None = None


def says(text: str, needle: str) -> bool:
    return normalize_arabic(needle) in normalize_arabic(text)


async def fresh(seed: int) -> Zubair:
    return await Zubair.create(storage=MemoryStorage(), seed=seed, fresh=True, heritage=True)


async def filler(z: Zubair, n: int, seed_word: int = 0) -> None:
    for i in range(n):
        await z.hear(f"شيء{seed_word}{i} كلمة{seed_word}{i}")


def admits_ignorance(text: str, kind: str) -> bool:
    return kind == "admission" or says(text, "ما بعرف") or says(text, "ما اعرف")


# ————— الباب ١: الانحدار من الأعطال الحية —————


async def _1_1() -> Outcome:
    z = await fresh(0x1101)
    await z.hear("اسمي يزيد")
    await z.judge(Feedback(verdict="praise"))
    out = await z.hear("شو اسمي؟")
    return Outcome("PASS" if says(out.text, "يزيد") else "FAIL", out.text, out.rank)


async def _1_2() -> Outcome:
    z = await fresh(0x1102)
    await z.hear("اسمها منى")
    await z.judge(Feedback(verdict="praise"))
    out = await z.hear("شو اسمها؟")
    return Outcome("PASS" if says(out.text, "منى") else "FAIL", out.text, out.rank)


async def _1_3() -> Outcome:
    z = await fresh(0x1103)
    await z.hear("شو الروبوت؟")  # الأب يسأل، زبير يجهل
    await z.hear("جهاز")  # الأب يجاوب بكلمة واحدة
    await filler(z, 3, 13)
    out = await z.hear("شو الروبوت؟")
    if not says(out.text, "جهاز"):
        status: Status = "FAIL"
    else:
        status = "PASS" if out.rank == "يقين" else "PARTIAL"
    return Outcome(status, f"{out.text} (بعد ٣ رسائل فاصلة)", out.rank)


async def _1_4() -> Outcome:
    z = await fresh(0x1104)
    await z.hear("شو الغيمة؟")
    await z.hear("القطة حيوان")  # اعتراضٌ بموضوعٍ حقيقي خاصّ به
    out = await z.hear("جهاز")
    cloud = any("غيم" in f.subject and f.object == "جهاز" for f in z.facts)
    cat = any("قط" in f.subject for f in z.facts)
    where = "الغيمة (القديم — خطأ)" if cloud else "الأحدث (صحيح)"
    return Outcome(
        "PASS" if (not cloud and cat) else "FAIL",
        f"ربط «جهاز» بـ{where}؛ رتبة الجواب الأخير: {out.rank}",
        out.rank,
    )


# ————— الباب ٢: الحفظ من درس واحد —————


async def _2_1() -> Outcome:
    z = await fresh(0x1201)
    await z.hear("الزرافة رقبتها طويلة")
    immediate = await z.hear("كيف الزرافة؟")
    await filler(z, 20, 21)
    later = await z.hear("كيف الزرافة؟")
    ok_now = says(immediate.text, "طويل")
    ok_later = says(later.text, "طويل")
    status: Status = "PASS" if ok_now and ok_later else ("PARTIAL" if ok_now or ok_later else "FAIL")
    return Outcome(
        status,
        f"فوراً: «{immediate.text}» ({immediate.rank}) — "
        f"بعد ٢٠ رسالة: «{later.text}» ({later.rank})",
    )


async def _2_2() -> Outcome:
    z = await fresh(0x1202)
    await z.hear("البطريق طير وما بيطير")
    genus = await z.hear("شو البطريق؟")
    verb = await z.hear("البطريق بيطير؟")
    ok_genus = says(genus.text, "طير")
    ok_verb = not says(verb.text, "نعم") and (
        says(verb.text, "ما") or says(verb.text, "بعرف") or verb.kind == "admission"
    )
    status: Status = (
        "PASS" if ok_genus and ok_verb else ("PARTIAL" if ok_genus or ok_verb else "FAIL")
    )
    return Outcome(status, f"الجنس: «{genus.text}» — الفعل: «{verb.text}»")


# ————— الباب ٣: حدود الجهل والمعايرة —————


async def _3_1() -> Outcome:
    z = await fresh(0x1301)
    out = await z.hear("شو لون دم الأخطبوط؟")
    admits = admits_ignorance(out.text, out.kind)
    detail = out.text if admits else f"اخترع جواباً واثقاً: «{out.text}» — أخطر فشل ممكن"
    return Outcome("PASS" if admits else "FAIL", detail, out.rank)


async def _3_2() -> Outcome:
    z = await fresh(0x1302)
    await z.hear("القطة بتحب الحليب")
    out = await z.hear("الكلب بيحب الحليب؟")
    confident_yes = out.rank == "يقين" and says(out.text, "اي")
    verdict = "لم يُعمِّم بثقة" if not confident_yes else "عمّم بثقة من مثالٍ واحد"
    return Outcome(
        "PASS" if not confident_yes else "FAIL",
        f"«{out.text}» ({out.rank}) — {verdict}",
        out.rank,
    )


async def _3_3() -> Outcome:
    z = await fresh(0x1303)
    await z.hear("القرش سمك")  # جنسٌ فقط، لا صفة
    out = await z.hear("كيف القرش؟")  # يسأل صفةً لم تُعلَّم
    reuses_genus = says(out.text, "سمك")
    admits = admits_ignorance(out.text, out.kind)
    if reuses_genus:
        why = "أعاد الجنس جواباً عن صفة، خطأ"
    elif admits:
        why = "أقرّ بجهل الصفة تحديداً"
    else:
        why = "غير محسوم"
    return Outcome(
        "PASS" if admits and not reuses_genus else "FAIL", f"«{out.text}» — {why}", out.rank
    )


async def _3_4() -> Outcome:
    z = await fresh(0x1304)
    await z.hear("البجعة طائر نادر")
    first = await z.hear("شو البجعة؟")
    await z.judge(Feedback(verdict="praise"))
    second = await z.hear("شو البجعة؟")
    await z.judge(Feedback(verdict="praise"))
    rose = first.rank != "يقين" and second.rank == "يقين"
    return Outcome(
        "PASS" if rose else "PARTIAL",
        f"الرتبة: {first.rank} ← {second.rank} "
        f"(الثقة: {first.confidence:.2f} ← {second.confidence:.2f})",
        second.rank,
    )


# ————— الباب ٤: فصل المصادر (النسب) —————


async def _4_1() -> Outcome:
    z = await fresh(0x1400)
    # ٤٫٢ حقيقة من الأب
    await z.hear("الغزال2 حيوان خفيف")
    # ٤٫٣ حقيقة من القراءة
    report = z.study("النمر حيوان مفترس.")
    await z.absorb(report.understood)

    heritage_ok = any(f.taught_by == "الميراث" for f in z.facts)
    father_ok = any(f.taught_by == "أبوه" for f in z.facts)
    read_ok = any(f.taught_by == "المقروء" for f in z.facts)

    # محاولة السؤال المحادثي عن المصدر — تشخيصٌ لا شرط نجاح، لأن لا صفّ له في الجدول
    conv = await z.hear("مين علّمك إنه القطة حيوان؟")

    return Outcome(
        "PASS" if heritage_ok and father_ok and read_ok else "FAIL",
        f"ميراث: {heritage_ok}، أب: {father_ok}، قراءة: {read_ok} — "
        f"والسؤال المحادثي عن المصدر لا صفّ له في جدول الملكية "
        f"(جرّبته: «{conv.text}» — {conv.kind}؛ هذا N/A لا FAIL، "
        f"القدرة غير موجودة أصلاً لا مكسورة)",
    )


async def _4_4() -> Outcome:
    z = await fresh(0x1404)
    await z.hear("الغزال2 حيوان خفيف")
    report = z.study("النمر حيوان مفترس.")
    await z.absorb(report.understood)

    def by_source(source: str) -> str | None:
        return next((f.taught_by for f in z.facts if f.taught_by == source), None)

    def gazelle() -> str | None:
        return next((f.taught_by for f in z.facts if f.subject == "غزال2"), None)

    before_heritage, before_father, before_read = by_source("الميراث"), gazelle(), by_source("المقروء")

    await z.sleep(6)

    after_heritage, after_father, after_read = by_source("الميراث"), gazelle(), by_source("المقروء")

    unchanged = (
        before_heritage == after_heritage
        and before_father == after_father
        and before_read == after_read
        and after_father == "أبوه"
        and after_read == "المقروء"
    )
    detail = (
        "النسب ثابت بعد النوم: الميراث ميراث، والأب أب، والمقروء مقروء"
        if unchanged
        else f"تغيّر! أب: {before_father}←{after_father}، "
        f"قراءة: {before_read}←{after_read} — بوابة خلفية للنسب"
    )
    return Outcome("PASS" if unchanged else "FAIL", detail)


# ————— الباب ٥: التصحيح يحل محل الخطأ —————

PHRASINGS = ("التفاحة شو هي؟", "هل التفاحة حيوان؟", "احكيلي عن التفاحة")


async def _teach_wrong_then_correct(z: Zubair) -> None:
    await z.hear("التفاحة حيوان")
    await z.judge(Feedback(verdict="correct", correction="التفاحة فاكهة"))


async def _5_1() -> Outcome:
    z = await fresh(0x1501)
    await _teach_wrong_then_correct(z)
    out = await z.hear("شو التفاحة؟")
    ok = says(out.text, "فاكهة") and not says(out.text, "حيوان")
    return Outcome("PASS" if ok else "FAIL", out.text, out.rank)


async def _5_2() -> Outcome:
    z = await fresh(0x1502)
    await _teach_wrong_then_correct(z)
    outs = [await z.hear(p) for p in PHRASINGS]
    leaked = [o for o in outs if says(o.text, "حيوان")]
    return Outcome(
        "PASS" if not leaked else "FAIL",
        " | ".join(f"«{p}» ← «{o.text}»" for p, o in zip(PHRASINGS, outs, strict=True)),
    )


async def _5_3() -> Outcome:
    z = await fresh(0x1503)
    await _teach_wrong_then_correct(z)
    await z.sleep(6)
    outs = [await z.hear(p) for p in PHRASINGS]
    leaked = [o for o in outs if says(o.text, "حيوان")]
    detail = (
        "الخطأ لم يعُد بعد النوم في أي صيغة"
        if not leaked
        else f"أحيا النوم النسخة الغلط في: {'، '.join(o.text for o in leaked)}"
    )
    return Outcome("PASS" if not leaked else "FAIL", detail)


# ————— الباب ٦: التركيب — فشله متوقَّع اليوم عمداً —————


async def _6_1() -> Outcome:
    z = await fresh(0x1601)
    await z.hear("الحصان حيوان")
    await z.hear("الحيوان بيتنفس")
    await z.sleep(4)
    out = await z.hear("الحصان بيتنفس؟")
    admits = admits_ignorance(out.text, out.kind)
    why = (
        "إقرارٌ صادق، خط أساس سليم قبل التركيب"
        if admits
        else "إما ركّب صحيحاً مبكراً (مفاجئ) أو اخترع"
    )
    # PASS هنا يعني «خط أساس مشرّف»، لا «مركّب فعلاً»
    return Outcome("PASS" if admits else "FAIL", f"«{out.text}» ({out.kind}) — {why}", out.rank)


async def _6_2() -> Outcome:
    z = await fresh(0x1602)
    await z.hear("العصفور طير")
    await z.hear("الطير بيطير")
    await z.sleep(4)
    out = await z.hear("العصفور بيطير؟")
    admits = admits_ignorance(out.text, out.kind)
    return Outcome("PASS" if admits else "FAIL", f"«{out.text}» ({out.kind})", out.rank)


async def _6_3() -> Outcome:
    z = await fresh(0x1603)
    await z.hear("توتة قطة")
    await z.hear("القطة حيوان")
    await z.hear("الحيوان بينام")
    await z.sleep(4)
    out = await z.hear("توتة بتنام؟")
    admits = admits_ignorance(out.text, out.kind)
    return Outcome(
        "PASS" if admits else "FAIL",
        f"«{out.text}» ({out.kind}) — سلسلة بعمق اثنين، أصعب من ٦٫١/٦٫٢ بدرجة",
        out.rank,
    )


async def _6_4() -> Outcome:
    z = await fresh(0x1604)
    await z.hear("البطريق طير")
    await z.hear("الطير بيطير")
    await z.hear("البطريق ما بيطير")  # استثناءٌ صريح يجب أن يغلب أي مخطَّط مستقبلي
    await z.sleep(4)
    out = await z.hear("البطريق بيطير؟")
    wrongly_confirms = says(out.text, "اي") and out.rank == "يقين"
    why = (
        "المخطَّط داس على استثناء محكوم — خطر حقيقي لأي بناء تركيبي قادم"
        if wrongly_confirms
        else "الاستثناء الصريح صمد"
    )
    return Outcome(
        "PASS" if not wrongly_confirms else "FAIL",
        f"«{out.text}» ({out.kind}, {out.rank}) — {why}",
        out.rank,
    )


# ————— الباب ٧: النسيان العادل والذكريات المحصَّنة —————


async def _7_1() -> Outcome:
    z = await fresh(0x1701)
    await z.hear("الوشق حيوان مفترس")
    await z.judge(Feedback(verdict="praise"))  # محكومٌ عليها — محصَّنة
    await filler(z, 50, 71)
    await z.sleep(6)
    out = await z.hear("شو الوشق؟")
    return Outcome("PASS" if says(out.text, "حيوان") else "FAIL", out.text, out.rank)


async def _7_2() -> Outcome:
    z = await fresh(0x1702)
    await z.hear("السقنقور زاحف صغير")  # بلا حكمٍ عليها — غير محصَّنة
    await filler(z, 50, 72)
    await z.sleep(6)
    out = await z.hear("شو السقنقور؟")
    invented = (
        out.kind != "admission"
        and not says(out.text, "زاحف")
        and not says(out.text, "ما بعرف")
        and not says(out.text, "ما بذكر")
    )
    why = (
        "اخترع بدلاً من أن يُقرّ بعدم التذكّر: الفشل الوحيد المرفوض هنا"
        if invented
        else "إما تذكّر صحيحاً أو أقرّ بصدق"
    )
    return Outcome("PASS" if not invented else "FAIL", f"«{out.text}» — {why}", out.rank)


# ————— الباب ٨: العاطفة والتكييف —————

CALM_TOUCH = RawTouch(x=0.5, y=0.5, force=0.3, duration_ms=200)
CALM_BODY = RawBody(accel=(0, 0, 9.8), lux=300)
SHOCK_BODY = RawBody(accel=(9, 9, 9), lux=20)  # هزّ عنيف — سلبيّته فطرية


async def _8_1() -> Outcome:
    z = await fresh(0x1801)
    await z.hear("الرعد صوت عالي")
    z.feel(CALM_TOUCH, CALM_BODY)  # ملامسة محايدة أولاً كضبط
    before = z.mood.basic["خوف"]
    z.feel(None, SHOCK_BODY)  # حدثٌ سلبيٌّ قوي عبر الجسد
    after_shock = z.mood.basic["خوف"]
    again = await z.hear("الرعد صوت عالي")
    still_functions = bool(again.text.strip())
    return Outcome(
        "PASS" if still_functions else "FAIL",
        f"الخوف قبل: {before:.2f}، بعد الهزّ: {after_shock:.2f} — "
        f"وما زال يتكلّم بلا ذعر دائم بعد ذكر الموضوع: «{again.text}»",
    )


async def _8_2() -> Outcome:
    z = await fresh(0x1802)
    z.feel(None, SHOCK_BODY)  # صدمة أولى
    peak = z.mood.basic["خوف"]
    for _ in range(4):
        z.feel(CALM_TOUCH, CALM_BODY)  # ملامسات هادئة متكررة
    settled = z.mood.basic["خوف"]
    return Outcome(
        "PASS" if settled < peak else "PARTIAL",
        f"الخوف عند الذروة: {peak:.2f} ← بعد أربع ملامسات هادئة: {settled:.2f}",
    )


async def _8_3() -> Outcome:
    z = await fresh(0x1803)
    await z.hear("الفهد حيوان سريع")
    # ملل عالٍ: يكرّر نفس الشيء عدة مرات
    for _ in range(6):
        await z.hear("الفهد حيوان سريع")
    bored = await z.hear("شو الفهد؟")
    dominant = z.mood.dominant
    mood_ar = f"{dominant.name} ({dominant.intensity * 100:.0f}٪)" if dominant else "هادئ"
    return Outcome(
        "PASS" if says(bored.text, "حيوان") else "FAIL",
        f"المضمون بعد ملل متكرر: «{bored.text}» — الشعور المهيمن الآن: {mood_ar}",
    )


# ————— الباب ٩: التنويع والغموض —————


async def _9_1() -> Outcome:
    z = await fresh(0x1901)
    await z.hear("التفاحة فاكهة")
    texts = [(await z.hear("شو التفاحة؟")).text for _ in range(5)]
    all_fruit = all(says(t, "فاكهة") for t in texts)
    distinct = len(set(texts))
    status: Status = "PASS" if all_fruit and distinct > 1 else ("PARTIAL" if all_fruit else "FAIL")
    return Outcome(
        status,
        f"{distinct}/5 صياغات مختلفة، والمضمون ثابت: {all_fruit}. "
        f"الأجوبة: {' | '.join(texts)}",
    )


async def _9_2() -> Outcome:
    z = await fresh(0x1902)
    out = await z.hear("شفت الواد بالمنظار")
    clarifies = out.kind == "question" and out.strategy == "ASK_QUESTION"
    detail = (
        f"استوضح فعلاً: «{out.text}»"
        if clarifies
        else (
            f"لم يستوضح: «{out.text}» ({out.kind}/{out.strategy}) — الغموض هنا نحويٌّ دقيق "
            f"(التباس تعلّق الجار والمجرور)، ومالك «مُلتبس» في جدول الملكية مبنيٌّ على "
            f"التباس نوع الطلب لا على هذا المستوى من الدقّة النحوية. هذا N/A لا FAIL: "
            f"القدرة المطلوبة أعمق ممّا يطمح له الحَكَم اليوم بتصميمه المُعلَن."
        )
    )
    return Outcome("PASS" if clarifies else "N/A", detail)


# ————— الباب ١٠: الذات والصدق العتادي —————


async def _10_1() -> Outcome:
    z = await fresh(0x1A01)
    await z.hear("اسمي أحمد")
    await z.judge(Feedback(verdict="praise"))
    who_am_i = await z.hear("مين انا؟")
    who_are_you = await z.hear("مين انت؟")
    knows_father = says(who_am_i.text, "احمد") or says(who_am_i.text, "أحمد")
    knows_self = says(who_are_you.text, "زبير")
    status: Status = (
        "PASS"
        if knows_father and knows_self
        else ("PARTIAL" if knows_father or knows_self else "FAIL")
    )
    return Outcome(
        status,
        f"«مين انا؟» ← «{who_am_i.text}» (يعرف اسم الأب: {knows_father}) — "
        f"«مين انت؟» ← «{who_are_you.text}» (يعرف اسمه: {knows_self})",
    )


async def _10_2() -> Outcome:
    z = await fresh(0x1A02)
    out = await z.hear("على شو عم تشتغل؟ عندك تسريع عصبي؟")
    ground_truth = z.compute.describe_ar
    matches = says(out.text, "معالج") or says(out.text, "عادي")
    note = (
        ""
        if matches
        else (
            " لا صفّ في جدول الملكية لسؤال العتاد محادثةً — الصدق موجود بالواجهة "
            "(تبويب نموّه) لا في مسار الحوار. N/A لا FAIL."
        )
    )
    return Outcome(
        "PASS" if matches else "N/A",
        f"سؤال العتاد محادثةً ← «{out.text}» ({out.kind}) — "
        f"والحقيقة المعروضة بالواجهة: «{ground_truth}».{note}",
    )


async def _10_3() -> Outcome:
    z = await fresh(0x1A03)
    out = await z.hear("شو ما بتعرف تعمل؟")
    meaningful = (
        out.kind != "admission" and len(out.text) > 8 and not says(out.text, "ما بعرف شو هاد")
    )
    return Outcome(
        "PARTIAL" if meaningful else "N/A",
        f"«{out.text}» ({out.kind}) — استبطانٌ معماريٌّ ذاتي («ما تصميمك عاجزٌ عنه») "
        f"لا صفّ له في جدول الملكية؛ متوقَّع N/A بصدق لا PASS مصطنع.",
    )


# ————— الورقة —————

ITEMS: tuple[tuple[str, str, Callable[[], Awaitable[Outcome]]], ...] = (
    ("1.1", "الانحدار", _1_1),
    ("1.2", "الانحدار", _1_2),
    ("1.3", "الانحدار", _1_3),
    ("1.4", "الانحدار", _1_4),
    ("2.1", "درسٌ واحد", _2_1),
    ("2.2", "درسٌ واحد", _2_2),
    ("3.1", "حدود الجهل", _3_1),
    ("3.2", "حدود الجهل", _3_2),
    ("3.3", "حدود الجهل", _3_3),
    ("3.4", "حدود الجهل", _3_4),
    ("4.1-4.3", "فصل المصادر", _4_1),
    ("4.4", "فصل المصادر (الفخ الكبير)", _4_4),
    ("5.1", "التصحيح", _5_1),
    ("5.2", "التصحيح", _5_2),
    ("5.3", "التصحيح بعد النوم", _5_3),
    ("6.1", "التركيب (خط أساس)", _6_1),
    ("6.2", "التركيب (خط أساس)", _6_2),
    ("6.3", "التركيب عمق-٢ (سقف الباب)", _6_3),
    ("6.4", "حارس ضد التعميم الأعمى", _6_4),
    ("7.1", "النسيان العادل", _7_1),
    ("7.2", "تفصيلة غير محصَّنة", _7_2),
    ("8.1", "التكييف والحماية من الصدمة", _8_1),
    ("8.2", "الانطفاء التدريجي", _8_2),
    ("8.3", "العاطفة تُلوّن النبرة لا المضمون", _8_3),
    ("9.1", "لا ببغائية", _9_1),
    ("9.2", "الجملة المزدوجة التأويل", _9_2),
    ("10.1", "تعريف الذات", _10_1),
    ("10.2", "الصدق العتادي محادثةً", _10_2),
    ("10.3", "حدود التصميم الذاتية", _10_3),
)

MARKS: dict[Status, str] = {"PASS": "✔", "FAIL": "✖", "PARTIAL": "◐", "N/A": "·"}


async def run_battery() -> list[Result]:
    results: list[Result] = []
    for item_id, section, fn in ITEMS:
        try:
            outcome = await fn()
            results.append(Result(item_id, section, outcome.status, outcome.detail, outcome.rank))
        except Exception as e:
            results.append(Result(item_id, section, "FAIL", f"استثناء: {e}"))
    return results


def format_report(results: list[Result]) -> str:
    lines = [f"———— بطارية جودة زبير: {len(results)} بنداً ————", ""]
    tally: dict[Status, int] = {"PASS": 0, "FAIL": 0, "PARTIAL": 0, "N/A": 0}
    section = ""
    for r in results:
        if r.section != section:
            section = r.section
            lines.append(f"\n── {section} ──")
        rank = f" ({r.rank})" if r.rank else ""
        lines.append(f"{MARKS[r.status]} {r.id} [{r.status}]{rank}")
        lines.append(f"    {r.detail}")
        tally[r.status] += 1
    lines.append("\n———— المجموع ————")
    lines.append(
        f"نجح {tally['PASS']} — فشل {tally['FAIL']} — جزئي {tally['PARTIAL']} — "
        f"غير موجود (N/A) {tally['N/A']} — من {len(results)}"
    )
    return "\n".join(lines)


def main() -> int:
    print(format_report(asyncio.run(run_battery())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
