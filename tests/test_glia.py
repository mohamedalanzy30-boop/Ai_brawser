"""————— الدبقيّات: الحارسُ الذي يقف لينظّف (`core/glia.py`) —————

طلبُ الأب: «نظامٌ ذكي يقف لكي ينظّف الدماغ من الأخطاء». وأخطرُ ما يُحرَس هنا ثلاثة: أن يُحجَر ما ثبت فسادُه فعلاً
(صنفُ «ثاني/تحويل» المقيس)، وألّا يُمَسّ ما علّمه الأبُ أو ورثه بحرف، وأن يبقى الرجوعُ إلى نقطةٍ سليمة محتفظاً بدروس الأب
التي بعدها. وكلُّ دماغٍ هنا وليدٌ بميراثه — لا دماغَ محفوظاً يُقرأ.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core import glia
from zubair.brain.core.heritage import HERITAGE_SOURCE
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.reading import READ_SOURCE
from zubair.brain.core.will import ALONE, NEAR, REVIEW, TALKING, Choice, Will, reviewed_outcome


async def _brain() -> tuple:
    storage = MemoryStorage()
    child = await newborn(storage=storage, heritage=True)
    return child, storage


# ————— ما يُحجَر وما لا يُمَسّ —————


async def test_مقروءٌ_بجنسٍ_لا_يسنده_إلا_مقروءٌ_يُحجَر_وما_علّمه_أبوه_وما_ورثه_يبقى() -> None:
    child, storage = await _brain()
    await child.hear("الزرافة حيوان")
    heritage_before = sum(1 for f in child.parietal.facts if f.taught_by == HERITAGE_SOURCE)
    # صنفُ الحادثة المقيسة: «ثاني» و«تحويل» قراءةٌ خاطئة لجملةٍ عابرة، ثم صارا «جنساً يعرفه» فأسندا مقروءاً بعدهما
    child.parietal.learn_fact("وهران", "ثاني", 10, READ_SOURCE, "جنس")
    child.parietal.learn_fact("الشيعة", "ثاني", 11, READ_SOURCE, "جنس")
    child.parietal.learn_fact("إستونيا", "تحويل", 12, READ_SOURCE, "جنس")
    # ومقروءٌ صالح: جنسٌ يسنده الميراث
    child.parietal.learn_fact("الدلفين", "حيوان", 13, READ_SOURCE, "جنس")

    findings = glia.fact_findings(child)
    flagged = {(f.subject, f.object) for f in findings}
    assert {("وهران", "ثاني"), ("شيعه", "ثاني"), ("استونيا", "تحويل")} <= flagged
    assert all(f.why == glia.WHY_GENUS for f in findings if f.object in ("ثاني", "تحويل"))
    assert ("الدلفين", "حيوان") not in flagged and ("دلفين", "حيوان") not in flagged

    report = await glia.review(child, storage, clean=True, exam=False)
    assert report.quarantined == 3 and len(child.glia.quarantine) == 3
    assert child.parietal.lookup("وهران") is None and child.parietal.lookup("إستونيا") is None
    assert child.parietal.lookup("الدلفين") is not None, "المقروءُ الصالح باقٍ"
    giraffe = child.parietal.lookup("الزرافة")
    assert giraffe is not None and giraffe.object == "حيوان" and giraffe.taught_by == "أبوه"
    assert sum(1 for f in child.parietal.facts if f.taught_by == HERITAGE_SOURCE) == heritage_before
    assert report.checkpointed, "خرج أخضر فكُتبت نقطةٌ سليمة"
    assert await storage.read(glia.GLIA_LKG_KEY) and await storage.read(glia.GLIA_BEFORE_KEY)
    assert "حجرتُ 3" in report.said_ar


async def test_مقروءٌ_بجنسٍ_جديد_شهد_عليه_مصدرٌ_آخر_أو_أجازه_الأبُ_لا_يُحجَر() -> None:
    """قِيس في رعي عشرين جولةً على ثلاثة أدمغة: حجر الحارسُ ٧ من ٩ — منها ما قُبل عند الدخول لأن مصدرين من نوعين
    شهدا عليه (`autonomous_accepts`: `witnessed`). والشهادةُ لم تكن تُحفَظ مع الحقيقة، فصارت تُحفَظ ويقرؤها الحارس."""
    from zubair.brain.core.credibility import FATHER_WITNESS

    child, storage = await _brain()
    child.parietal.learn_fact("الخيار", "خضروات", 10, READ_SOURCE, "جنس")
    child.parietal.learn_fact("المحامي", "مهنه", 11, READ_SOURCE, "جنس")
    child.parietal.learn_fact("وهران", "ثاني", 12, READ_SOURCE, "جنس")
    for word in ("الخيار", "المحامي", "وهران"):
        child.credibility.claimed("ويكيبيديا", child.parietal.key_of(word))
    child.credibility.corroborated(child.parietal.key_of("الخيار"), ("نموذج",))
    child.credibility.corroborated(child.parietal.key_of("المحامي"), (FATHER_WITNESS,))
    flagged = {f.subject for f in glia.fact_findings(child) if f.why == glia.WHY_GENUS}
    assert child.parietal.key_of("وهران") in flagged
    assert child.parietal.key_of("الخيار") not in flagged and child.parietal.key_of("المحامي") not in flagged
    # والشهادةُ في اللقطة، وحقيقةٌ جديدة عن الموضوع نفسه لا ترث شهادةَ القديمة
    await child.save()
    again = await Zubair.create(storage=storage, seed=0xABC123, heritage=True)
    assert again.credibility.witnesses_of(child.parietal.key_of("الخيار")) == ("نموذج",)
    child.credibility.claimed("ويكيبيديا", child.parietal.key_of("الخيار"))
    assert child.credibility.witnesses_of(child.parietal.key_of("الخيار")) == ()


async def test_ما_يحفظه_بإذن_الأب_أو_بشاهدٍ_يُسجَّل_شاهدُه_وما_يحفظه_وحده_بلا_شاهد_لا() -> None:
    from zubair.brain.brain import SelfSearch
    from zubair.brain.core.credibility import FATHER_WITNESS
    from zubair.brain.core.reading import ReadFact

    child, _ = await _brain()

    def found(subject: str, obj: str, agreed: tuple[str, ...] = ()) -> SelfSearch:
        fact = ReadFact(subject, obj, "جنس", f"{subject} {obj} معروف", "جديد", None, None, True)
        return SelfSearch(word=subject, said="", fact=fact, source="ويكيبيديا", agreed_by=agreed)

    await child.learn(found("الخيار", "خضروات", ("نموذج",)), encountered=True)
    # «الطرطوش» لا «المحامي»: الأساسُ الفصيح يعرف «المحامي مهنة»، وما يعرفه لا يُحفَظ من كتابٍ فلا شاهدَ يُسجَّل
    await child.learn(found("الطرطوش", "مهنه"), approved=True)
    await child.learn(found("الكمان", "اداه"), encountered=True)
    assert child.credibility.witnesses_of(child.parietal.key_of("الخيار")) == ("نموذج",)
    assert child.credibility.witnesses_of(child.parietal.key_of("الطرطوش")) == (FATHER_WITNESS,)
    assert child.credibility.witnesses_of(child.parietal.key_of("الكمان")) == ()


async def test_مصدرٌ_كثُرت_أخطاؤه_تُحجَر_حقائقُه_ولو_كان_جنسُها_معروفاً() -> None:
    child, storage = await _brain()
    key = child.parietal.key_of("الكركدن")
    child.parietal.learn_fact("الكركدن", "حيوان", 10, READ_SOURCE, "جنس")
    child.credibility.claimed("المعرفة", key)
    for _ in range(glia.__dict__.get("MIN_OBSERVATIONS", 6) + 1):
        child.credibility.judged(key, praised=False)
    assert not child.credibility.trusted("المعرفة")
    findings = [f for f in glia.fact_findings(child) if f.subject == key]
    assert findings and findings[0].why == glia.WHY_DISTRUSTED and findings[0].source == "المعرفة"
    report = await glia.review(child, storage, clean=True, exam=False)
    assert report.quarantined == 1 and child.parietal.lookup("الكركدن") is None
    assert any(f.kind == "source" for f in report.findings), "والمصدرُ نفسُه يُذكَر"


async def test_حقيقةٌ_نفاها_الأبُ_ومقروءٌ_يغلب_كلامَه_يُحجَران() -> None:
    child, storage = await _brain()
    child.parietal.learn_fact("البطريق", "يطير", 5, READ_SOURCE, "فعل")
    child.parietal.deny("البطريق", "يطير", "فعل")
    whys = {(f.subject, f.why) for f in glia.fact_findings(child)}
    assert (child.parietal.key_of("البطريق"), glia.WHY_DENIED) in whys
    report = await glia.review(child, storage, clean=True, exam=False)
    assert child.parietal.lookup("البطريق", "فعل") is None and report.quarantined >= 1


async def test_لا_شيءَ_يُنظَّف_فلا_تتغيّر_لقطةُ_الفصوص() -> None:
    child, storage = await _brain()
    before = json.dumps({k: v for k, v in child._snapshot()["lobes"].items() if k != "glia"}, sort_keys=True)
    report = await glia.review(child, storage, clean=True, exam=False)
    after = json.dumps({k: v for k, v in child._snapshot()["lobes"].items() if k != "glia"}, sort_keys=True)
    assert before == after
    assert report.quarantined == 0 and not report.restored_lobes and not report.rolled_back
    assert report.said_ar == "المراجعة: لا خطأ."
    assert child.glia.reviews == 1 and child.glia.last_review_ms > 0


# ————— الأوزان —————


async def test_وزنٌ_غيرُ_منتهٍ_يُكشَف_ويُستعاد_فصُّه_وحده_من_النقطة_السليمة() -> None:
    child, storage = await _brain()
    await glia.review(child, storage, clean=True, exam=False)  # نقطةٌ سليمة
    await child.hear("القطة تموء")  # وتعلّمٌ بعدها يجب ألّا يُمحى باستعادة فصٍّ آخر
    net = child.amygdala._net
    net.w[3] = math.nan
    assert glia.quick_weight_check(child.lobe_table()) == ["amygdala._net"]
    await child.save()
    assert "وزنٌ معطوب" in child.glia.pending, "الحفظُ يرفع المحفِّزَ الصلب"
    report = await glia.review(child, storage, clean=True, exam=False)
    assert report.restored_lobes == ["amygdala"]
    assert np.isfinite(child.amygdala._net.w).all()
    assert not child.glia.pending
    assert child.parietal.lookup("القطة", "فعل") is not None, "فصٌّ آخر لم يُمَسّ"
    assert not report.checkpointed, "لا نقطةَ سليمة من مراجعةٍ وجدت وزناً معطوباً"


async def test_بلا_نقطةٍ_سليمة_يُستعاد_الفصُّ_من_وليدٍ_ويُقال() -> None:
    child, storage = await _brain()
    child.thalamus._net.b[0] = math.inf
    report = await glia.review(child, storage, clean=True, exam=False)
    assert report.restored_lobes == ["thalamus"] and np.isfinite(child.thalamus._net.b).all()
    assert "فصّاً" in report.said_ar


async def test_الفحصُ_يمشي_على_الشبكات_كلِّها_لا_على_قائمة() -> None:
    child, _ = await _brain()
    names = {name for name, _net in glia.iter_nets(child.lobe_table())}
    for expected in (
        "amygdala._net",
        "thalamus._net",
        "thalamus._attention._q",
        "lexicon.embedding",
        "basalGanglia._net[0]",
    ):
        assert expected in names, f"{expected} غائبٌ عن المشي: {sorted(names)[:12]}…"


# ————— الذاكرةُ العرضية —————


async def test_ذكرى_معناها_غيرُ_منتهٍ_تُسقَط_وحدها() -> None:
    child, storage = await _brain()
    await child.hear("البحر واسع")
    await child.hear("الليل طويل")
    count = child.hippocampus.count
    child.hippocampus.all[0].meaning[0] = math.nan
    report = await glia.review(child, storage, clean=True, exam=False)
    assert report.dropped_episodes == 1 and child.hippocampus.count == count - 1
    assert all(np.isfinite(ep.meaning).all() for ep in child.hippocampus.all)


async def test_retract_تُرقّي_البديلَ_وdrop_where_تعدّ() -> None:
    child, _ = await _brain()
    child.parietal.learn_fact("الياقوت", "حجر", 1, "أبوه", "جنس")
    child.parietal.learn_fact("الياقوت", "نبات", 2, READ_SOURCE, "جنس")
    record = next(
        r for r in child.parietal.memory_records() if r.main.subject == child.parietal.key_of("الياقوت")
    )
    assert record.alt is not None
    assert child.parietal.retract("الياقوت", "جنس", "نبات")
    assert child.parietal.lookup("الياقوت").object == "حجر"  # type: ignore[union-attr]
    assert not child.parietal.retract("الياقوت", "جنس", "نبات"), "ما سُحب لا يُسحَب ثانية"
    assert not child.parietal.retract("لا شيء", "جنس", "حجر")
    await child.hear("السماء زرقاء")
    before = child.hippocampus.count
    assert child.hippocampus.drop_where(lambda ep: True) == before and child.hippocampus.count == 0


# ————— الامتحانُ الحيّ والرجوع —————


def test_الجوابُ_المنفيُّ_لا_يُحسَب_إثباتاً() -> None:
    assert glia.says_positive("القطة حيوان", "حيوان")
    assert glia.says_positive("أتوقّع القطة حيوانات", "حيوان")
    assert not glia.says_positive("البطريق ما بيطير", "يطير")
    assert not glia.says_positive("لا، ليس حيواناً", "حيوان")
    assert not glia.says_positive("ما بعرف", "حيوان")


async def test_الامتحانُ_الحيّ_على_نسخةٍ_لا_يمسّ_الحيَّ_ولا_يختلق() -> None:
    child, _ = await _brain()
    await child.hear("الزرافة حيوان")
    await child.hear("العسل حلو")
    before = child.serialize()
    exam = await glia.live_exam(child)
    assert child.serialize() == before, "النسخةُ تُسأل لا الحيّ"
    assert exam.invented == 0 and exam.invented_total == len(glia.INVENTED)
    assert exam.father_total == 2 and exam.father_right == 2, exam.failures
    assert exam.heritage_total == glia.HERITAGE_SAMPLE
    assert exam.heritage_recall is not None and exam.heritage_recall >= 0.5, exam.failures


def test_الانحدارُ_اختلاقٌ_واحد_أو_هبوطُ_إصابته_فيما_علّمه_أبوه() -> None:
    good = glia.LiveExam(father_total=10, father_right=9)
    assert not glia.is_decline(good, {"father_recall": 0.9, "father_total": 10})
    assert glia.is_decline(
        glia.LiveExam(father_total=10, father_right=7), {"father_recall": 0.9, "father_total": 10}
    )
    assert not glia.is_decline(
        glia.LiveExam(father_total=2, father_right=1), {"father_recall": 1.0, "father_total": 2}
    ), "عيّنةٌ صغيرة لا تقول شيئاً"
    assert glia.is_decline(glia.LiveExam(invented_total=6, invented=1), None)
    assert not glia.is_decline(good, None)


async def test_الرجوعُ_إلى_النقطة_السليمة_يُبقي_دروسَ_الأب_التي_بعدها_ويُسقط_المقروءَ() -> None:
    child, storage = await _brain()
    await glia.review(child, storage, clean=True, exam=False)
    lkg_raw = await storage.read(glia.GLIA_LKG_KEY)
    lkg_meta = json.loads(await storage.read(glia.GLIA_LKG_META_KEY) or "{}")
    assert lkg_raw and lkg_meta.get("tick") == child.ticks
    # بعد النقطة: درسٌ من الأب، وحكمٌ، ومقروءٌ
    await child.hear("الزرافة حيوان")
    await child.hear("شو الزرافة؟")
    await child.hear("أحسنت")
    child.parietal.learn_fact("إستونيا", "تحويل", child.ticks, READ_SOURCE, "جنس")
    verdicts_before = list(child._verdicts)
    taught = await glia.rollback_with_reteach(child, lkg_raw, lkg_meta, storage=storage)
    assert taught == 1
    giraffe = child.parietal.lookup("الزرافة")
    assert giraffe is not None and giraffe.object == "حيوان" and giraffe.taught_by == "أبوه"
    assert child.parietal.lookup("إستونيا") is None, "ما قُرئ بعد النقطة سقط بالرجوع"
    assert child._verdicts == verdicts_before, "وأحكامُ الأب بعد النقطة أُلحقت"
    assert any(ep.subject and ep.object for ep in child.hippocampus.all), "والذكرى عادت فيُعيدها النوم"
    assert await storage.read(glia.GLIA_BEFORE_KEY), "وما قبل الرجوع محفوظ"


# ————— الحالةُ المحفوظة والإرادة —————


def test_حالُ_الحارس_تُحفَظ_وتُستعاد_والفاسدُ_يُترَك() -> None:
    state = glia.GliaState()
    state.quarantine.append(glia.Quarantined("وهران", "جنس", "ثاني", glia.WHY_GENUS, "ويكيبيديا", 5.0, 0.6))
    state.reviews, state.fixed, state.last_review_ms = 3, 7, 99.0
    again = glia.GliaState()
    again.load(state.save())
    assert again.save() == state.save()
    again.load("ليس قاموساً")
    assert again.save() == state.save()
    broken = glia.GliaState()
    broken.load(
        {"quarantine": [{"subject": "", "object": "x"}, 5, {"subject": "أ", "object": "ب", "at_ms": "لا"}]}
    )
    assert len(broken.quarantine) == 1 and broken.quarantine[0].at_ms == 0.0


async def test_الحارسُ_في_اللقطة_ويبقى_دماغٌ_قديمٌ_بلا_مفتاحه_سليماً() -> None:
    child, storage = await _brain()
    child.glia.quarantine.append(glia.Quarantined("وهران", "جنس", "ثاني", glia.WHY_GENUS, "", 1.0, 0.6))
    await child.save()
    again = await Zubair.create(storage=storage, seed=0xABC123, heritage=True)
    assert len(again.glia.quarantine) == 1
    old = json.loads(child.serialize())
    del old["lobes"]["glia"]
    fresh = await newborn(heritage=False)
    assert fresh._restore(old) and fresh.glia.quarantine == []


MINUTE = 60_000.0


def test_يراجع_يُتاح_حين_تجيزه_البيئةُ_ولا_ومحدِّثُه_يكتب() -> None:
    will = Will(seed=1)
    plain = will.sense(MINUTE, where=ALONE, hunger=0.1, lessons_since_sleep=0, can_study=False)
    assert REVIEW not in will.options(plain)
    allowed = will.sense(
        2 * MINUTE, where=NEAR, hunger=0.1, lessons_since_sleep=0, can_study=False, can_review=True
    )
    assert REVIEW in will.options(allowed)
    talking = will.sense(
        3 * MINUTE, where=TALKING, hunger=0.1, lessons_since_sleep=0, can_study=False, can_review=True
    )
    assert REVIEW not in will.options(talking)
    assert reviewed_outcome(0, 0).reward < 0 < reviewed_outcome(3, 2).reward
    will.reviewed(5 * MINUTE)
    again = Will(seed=1)
    again.load(will.save())
    assert again._reviewed_ms == 5 * MINUTE


async def test_المحفِّزُ_الصلب_يجعل_المراجعةَ_مستحقّة_وإلا_فبعد_فترتها() -> None:
    child, _ = await _brain()
    now = 1_000_000_000_000.0
    child.glia.last_review_ms = now
    assert not child.needs_review(now + 1000)
    assert child.needs_review(now + glia.REVIEW_GAP_S * 1000 + 1)
    child.glia.pending.add("وزنٌ معطوب")
    assert child.needs_review(now + 1000)


async def test_حين_يختار_أن_يراجع_يفعل_ويتعلّم_من_ثمرته_ويسجّل_ما_غيّر() -> None:
    child, _ = await _brain()
    child.parietal.learn_fact("وهران", "ثاني", 10, READ_SOURCE, "جنس")
    event = await child.will_act(Choice("وحده|-|-", REVIEW, (REVIEW,), None))
    # غيّر شيئاً: يُسجَّل في «ما يدور في رأسه» ولا يُقال (كان «راجعت حالي: …» بمبادرته — مبدأ «لا تمثيل»، 2026-10-18)
    assert event.action == REVIEW and event.said is None and event.thought and "حجرتُ 1" in event.thought
    assert child.glia.reviews == 1 and len(child.glia.quarantine) == 1
    assert child.will.deeds[-1].action == REVIEW


async def test_ومراجعةٌ_لم_تغيّر_شيئاً_فكرةٌ_تدور_ولا_تُقال() -> None:
    child, _ = await _brain()
    event = await child.will_act(Choice("وحده|-|-", REVIEW, (REVIEW,), None))
    assert event.said is None and event.thought == "المراجعة: لا خطأ."
    assert child.glia.reviews == 1 and child.glia.quarantine == []


# ————— التمرينُ على دروس الأب (البند ٤٫٤): قياسٌ لا تدريب —————


async def test_التمرينُ_يسأل_نسخةً_عمّا_علّمه_أبوه_ويعيد_ما_أصاب() -> None:
    child, _ = await _brain()
    await child.hear("الزرافة حيوان")
    await child.hear("البطيخ فاكهة")
    ticks = child.ticks
    drill = await child.rehearse(10)
    assert drill.asked == 2 and drill.right == 2 and drill.recall == 1.0 and drill.misses == []
    assert child.ticks == ticks, "نسخةٌ تُسأل لا الأصل"
    assert drill.to_dict()["asked"] == 2


async def test_مقروءٌ_يخالف_درسَ_الأب_يبقى_تحته_ثم_تحجره_المراجعةُ_ولا_يُمَسّ_الدرس() -> None:
    child, storage = await _brain()
    child.parietal.learn_fact("الياقوت", "حجر", 1, "أبوه", "جنس")
    child.parietal.learn_fact("الياقوت", "نبات", 2, READ_SOURCE, "جنس")
    drill = await child.rehearse(10)
    assert drill.asked == 1 and drill.right == 1, "الجُداريُّ يُبقي كلامَ الأب في الصدارة فيُجاب عنه"
    report = await glia.review(child, storage, clean=True, exam=True)
    assert glia.WHY_CONTRADICTS in {f.why for f in report.findings}
    assert report.quarantined == 1 and child.glia.quarantine[-1].object == "نبات"
    record = next(r for r in child.parietal.memory_records() if r.main.subject == child.parietal.key_of("الياقوت"))
    assert record.main.object == "حجر" and record.main.taught_by == "أبوه" and record.alt is None


async def test_ولو_تصدّر_مقروءٌ_درسَ_الأب_رآه_التمرينُ_من_غطّاه_وتحجره_المراجعة() -> None:
    """حالٌ لا يصنعها `learn_fact` اليوم (كلامُ الأب يتصدّر دائماً) — فتُصنَع بتبديل الصدارة في السجلّ،
    كما قد تجيء من لقطةٍ قديمة. والتمرينُ يرى من غطّى الدرس، والمراجعةُ تحجره فيعود الدرسُ إلى الصدارة."""
    child, storage = await _brain()
    child.parietal.learn_fact("الياقوت", "حجر", 1, "أبوه", "جنس")
    child.parietal.learn_fact("الياقوت", "نبات", 2, READ_SOURCE, "جنس")
    record = next(r for r in child.parietal.memory_records() if r.main.subject == child.parietal.key_of("الياقوت"))
    record.main, record.alt = record.alt, record.main
    child.parietal._view = None
    drill = await child.rehearse(10)
    assert drill.asked == 1
    if drill.misses:
        miss = drill.misses[0]
        assert miss.expected == "حجر" and miss.shadowed_by == "نبات" and drill.misses == [miss]
    report = await glia.review(child, storage, clean=True, exam=True)
    whys = {f.why for f in report.findings}
    assert glia.WHY_OVERRIDES in whys
    if drill.misses:
        assert glia.WHY_SHADOWS in whys and report.exam is not None and report.exam.scores()["shadowed"] == 1
    assert report.quarantined == 1, "الغطاءُ الواحد يُحجَر مرّةً ولو رآه الفحصُ والتمرينُ معاً"
    assert child.parietal.lookup("الياقوت").object == "حجر"  # type: ignore[union-attr]
    assert child.parietal.lookup("الياقوت").taught_by == "أبوه"  # type: ignore[union-attr]


@pytest.mark.parametrize("word", glia.INVENTED)
async def test_الكلماتُ_المختلَقة_ليست_في_ميراثه(word: str) -> None:
    child, _ = await _brain()
    assert child.lexicon.id_of(word) < 0
