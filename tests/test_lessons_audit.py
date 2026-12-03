"""مراجعةُ ما علّمه الأب على مصدرين (`zubair/tools/lessons.py`، 2026-10-25) — بمصادر مصطنَعة لا تلمس الشبكة.

القاعدةُ المحروسة: **لا يُصحَّح وحده إلا ما اتّفق مصدران مستقلّان على خلافه وكان جنسُهما ينافي جنسَ الأب**؛ وكلُّ ما سواه
قائمةٌ لا تُمَسّ إلا بـ`--drop`. والكتابةُ جراحية: الأصلُ لا يُمسّ، وفي النسخة لا يتغيّر إلا صفُّ الحقيقة المحجورة والمحجور.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
from pathlib import Path

import pytest
from conftest import newborn

from zubair.brain.lobes.parietal import fact_key
from zubair.tools.lessons import (
    Lesson,
    Witness,
    audit,
    corrected_copy,
    father_lessons,
    main,
    replay,
    with_memories,
)


def _source(table: dict[str, tuple[str, str]], label: str, calls: list[str] | None = None):
    async def ask(word: str) -> Witness | None:
        if calls is not None:
            calls.append(word)
        hit = table.get(fact_key(word))
        return Witness(label, hit[0], hit[1]) if hit else None

    return ask


ENC = {
    "قطه": ("حيوان", "القطة حيوان أليف من الثدييات"),
    "حصان": ("حيوان", "الحصان حيوان ثديي من ذوات الحوافر"),
    "خبنتر": ("حيوان", "الخبنتر حيوان صغير"),
}
MODEL = {
    "قطه": ("حيوان", "القطة هي حيوان أليف."),
    "خبنتر": ("حيوان", "الخبنتر هو حيوان."),
}


async def _father(*lines: str):
    child = await newborn(heritage=True)
    for line in lines:
        await child.hear(line)
    return child, json.loads(child.serialize())


def _by(lessons, subject: str, obj: str) -> Lesson:
    return next(x for x in lessons if x.subject == fact_key(subject) and x.object == fact_key(obj))


async def _audit(child, raw, enc=ENC, model=MODEL, *, enc_calls=None, model_calls=None, template=None):
    lessons = with_memories(child, father_lessons(raw))
    return lessons, await audit(
        child,
        lessons,
        encyclopedia=_source(enc, "ويكيبيديا", enc_calls) if enc is not None else None,
        model=_source(model, "نموذج ويب", model_calls) if model is not None else None,
        template=template,
    )


def _status(findings, lesson: Lesson) -> str:
    return next(f.status for f in findings if f.lesson.id == lesson.id)


def test_دروسُ_الأب_تُقرأ_من_الملف_بمحمولها_وجملته() -> None:
    async def go() -> None:
        child, raw = await _father("القطة نبات", "الحصان حيوان")
        lessons = with_memories(child, father_lessons(raw))
        cat = _by(lessons, "القطة", "نبات")
        assert cat.slot == "main" and cat.relation == "جنس"
        assert any("القطة نبات" in said for _, said in cat.said)
        assert _by(lessons, "الحصان", "حيوان")
        # والميراثُ ليس درساً من الأب
        assert not any(x.subject == fact_key("الكلب") for x in lessons)

    asyncio.run(go())


def test_يُصحَّح_ما_اتّفق_مصدران_مستقلّان_على_خلافه_وجنسُهما_ينافيه() -> None:
    async def go() -> None:
        child, raw = await _father("القطة نبات")
        lessons, findings = await _audit(child, raw)
        cat = _by(lessons, "القطة", "نبات")
        found = next(f for f in findings if f.lesson.id == cat.id)
        assert found.status == "corrected" and fact_key(found.consensus) == fact_key("حيوان")

        before = copy.deepcopy(raw)
        fixed, done = corrected_copy(raw, child, findings, frozenset(), 1.0)
        assert raw == before, "الأصلُ لا يُمسّ"
        assert any("حُفظ" in line for line in done)
        rows = [e for e in fixed["lobes"]["parietal"]["facts"] if e["subject"] == fact_key("القطة")]
        genus = [e for e in rows if (e.get("relation") or "جنس") == "جنس"]
        assert [(e["object"], e["taught_by"]) for e in genus] == [(fact_key("حيوان"), "المقروء")]
        q = fixed["lobes"]["glia"]["quarantine"][-1]
        assert (q["subject"], q["object"], q["source"]) == (fact_key("القطة"), fact_key("نبات"), "أبوه")

        # وتُفتَح النسخةُ فيقول الصوابَ ظنّاً لا يقيناً، ولا يقول ما حُجر
        reopened = await newborn()
        await reopened.adopt(json.dumps(fixed, ensure_ascii=False))
        said = (await reopened.hear("شو القطة؟")).text
        assert "حيوان" in said and "نبات" not in said
        assert "أتوقع" in said.replace("ّ", ""), said

    asyncio.run(go())


def test_ما_سوى_الصفّ_المحجور_يبقى_كما_كان_بايتاً_بايتاً() -> None:
    async def go() -> None:
        child, raw = await _father("القطة نبات", "الحصان حيوان", "الشمس حارة")
        _, findings = await _audit(child, raw)
        fixed, _ = corrected_copy(raw, child, findings, frozenset(), 1.0)
        untouched = lambda d: {k: v for k, v in d["lobes"].items() if k not in {"parietal", "glia"}}  # noqa: E731
        assert untouched(fixed) == untouched(raw)
        assert {k: v for k, v in fixed.items() if k != "lobes"} == {k: v for k, v in raw.items() if k != "lobes"}
        others = lambda d: [e for e in d["lobes"]["parietal"]["facts"] if e["subject"] != fact_key("القطة")]  # noqa: E731
        assert others(fixed) == others(raw)

    asyncio.run(go())


def test_الموسوعةُ_وحدها_لا_تُصحِّح_شيئاً() -> None:
    async def go() -> None:
        child, raw = await _father("القطة نبات")
        lessons, findings = await _audit(child, raw, model=None)
        cat = _by(lessons, "القطة", "نبات")
        assert _status(findings, cat) == "review"
        fixed, _ = corrected_copy(raw, child, findings, frozenset(), 1.0)
        assert fixed["lobes"]["parietal"]["facts"] == raw["lobes"]["parietal"]["facts"]

    asyncio.run(go())


def test_إن_وافقك_النموذجُ_أو_اختلف_المصدران_بقي_درسُك_للمراجعة() -> None:
    async def go() -> None:
        child, raw = await _father("القطة نبات")
        cat_key = fact_key("القطة")
        agrees = {cat_key: ("نبات", "القطة هي نبات.")}
        lessons, findings = await _audit(child, raw, model=agrees)
        assert _status(findings, _by(lessons, "القطة", "نبات")) == "review"
        other = {cat_key: ("حجر", "القطة هي حجر.")}
        lessons, findings = await _audit(child, raw, model=other)
        found = next(f for f in findings if f.lesson.subject == cat_key)
        assert found.status == "review" and "اختلفا" in found.why

    asyncio.run(go())


def test_تنافٍ_غيرُ_مثبَت_فيما_يعرف_لا_يُصحِّح() -> None:
    async def go() -> None:
        # «درنوب» لا يعرفه جنساً: فلا يُثبَت أنه ينافي «حيوان» ولو قاله المصدران
        child, raw = await _father("الخبنتر درنوب")
        _, findings = await _audit(child, raw)
        found = next(f for f in findings if f.lesson.subject == fact_key("الخبنتر"))
        assert found.status == "review" and "غيرُ مثبَت" in found.why

    asyncio.run(go())


def test_الجنسُ_الأدقّ_من_صنف_المصدرين_نفسِه_يوافقهما_ولا_يُبدَّل() -> None:
    async def go() -> None:
        # سلسلةُ «جنس» في الميراث مسطّحة: «طائر» ليس تحته «حيوان»، فكان `relate_genera` يقول إنهما متنافيان —
        # ولو صُحِّح به لأُبدل «النسر طائر» بـ«النسر حيوان». وصنفُهما في `KINDS` واحد.
        child, raw = await _father("النسر طائر")
        both = {fact_key("النسر"): ("حيوان", "النسر حيوان من الجوارح")}
        assert child.relate_genera("طائر", "حيوان") == "incompatible"
        lessons, findings = await _audit(child, raw, enc=both, model=both)
        assert _status(findings, _by(lessons, "النسر", "طائر")) == "agrees"

    asyncio.run(go())


def test_ما_توافقه_الموسوعة_يبقى_ولا_يُسأل_عنه_النموذج() -> None:
    async def go() -> None:
        child, raw = await _father("الحصان حيوان")
        calls: list[str] = []
        lessons, findings = await _audit(child, raw, model_calls=calls)
        assert _status(findings, _by(lessons, "الحصان", "حيوان")) == "agrees"
        assert calls == []

    asyncio.run(go())


def test_ما_ليس_جنساً_لا_يُفحص_على_الموسوعة() -> None:
    async def go() -> None:
        child, raw = await _father("القطة صغيرة")
        calls: list[str] = []
        lessons, findings = await _audit(child, raw, enc_calls=calls)
        small = _by(lessons, "القطة", "صغيرة")
        assert small.relation == "صفة" and _status(findings, small) == "unchecked"
        assert calls == []

    asyncio.run(go())


def test_لفظُ_الوظيفة_طرفاً_يُعرَض_للمراجعة_ولا_يُحجَر_وحده() -> None:
    async def go() -> None:
        child = await newborn(heritage=True)
        junk = Lesson(1, "وانا", "جنس", "كمان", "main", 0.6)
        findings = await audit(child, [junk], encyclopedia=None, model=None, template=None)
        assert findings[0].status == "review" and "لفظ" in findings[0].why

    asyncio.run(go())


@pytest.fixture(scope="module")
def template():
    return asyncio.run(newborn(heritage=True))


def test_جملةٌ_لا_يحفظ_منها_النحوُ_اليوم_ما_حُفظ_تُعرَض_للمراجعة(template) -> None:
    async def go() -> None:
        # «حدثني عن نفسك» حُفظت قديماً `حدثني ← نفسك` (CLAUDE.md، نموذجه الذاتي)؛ والنحو اليوم لا يحفظها
        old = Lesson(1, "حدثني", "جنس", "نفسك", "main", 0.6, said=(("", "حدثني عن نفسك"),))
        kept, _ = await replay(template, old)
        assert not kept
        child = await newborn(heritage=True)
        findings = await audit(child, [old], encyclopedia=None, model=None, template=template)
        assert findings[0].status == "review" and "النحو" in findings[0].why
        # والشاهدُ الموجب: درسٌ سليم يحفظه النحو اليوم من جملته
        good = Lesson(2, fact_key("القطة"), "جنس", fact_key("حيوان"), "main", 0.6, said=(("", "القطة حيوان"),))
        assert (await replay(template, good))[0]

    asyncio.run(go())


def test_بلا_شبكة_لا_يُصحَّح_شيء_وما_يُراجَع_يُحجَر_بـdrop_وحده() -> None:
    async def go() -> None:
        child, raw = await _father("القطة نبات")
        lessons, findings = await _audit(child, raw, model=None)
        cat = _by(lessons, "القطة", "نبات")
        fixed, _ = corrected_copy(raw, child, findings, frozenset({cat.id}), 1.0)
        assert not [e for e in fixed["lobes"]["parietal"]["facts"] if e["subject"] == cat.subject and e["object"] == cat.object]
        q = fixed["lobes"]["glia"]["quarantine"][-1]
        assert q["object"] == cat.object and "حذفه الأبُ" in q["why"]

    asyncio.run(go())


def test_حجرُ_الغالب_يرفع_بديلَه_وحجرُ_البديل_يُبقي_الغالب() -> None:
    entry = {
        "subject": "حوت", "object": "سمكه", "confidence": 0.6, "taught_by": "أبوه", "last_seen_tick": 1,
        "alt_object": "حيوان", "alt_confidence": 0.6, "alt_taught_by": "أبوه", "alt_tick": 2, "relation": "جنس",
    }
    raw = {"ticks": 3, "lobes": {"parietal": {"facts": [copy.deepcopy(entry)]}}}
    lessons = father_lessons(raw)
    assert [(x.object, x.slot) for x in lessons] == [("سمكه", "main"), ("حيوان", "alt")]

    async def go() -> None:
        child = await newborn(heritage=True)
        from zubair.tools.lessons import Finding

        main_drop = [Finding(lessons[0], "review", "")]
        fixed, _ = corrected_copy(raw, child, main_drop, frozenset({lessons[0].id}), 1.0)
        row = fixed["lobes"]["parietal"]["facts"][0]
        assert (row["object"], row["alt_object"], row["last_seen_tick"]) == ("حيوان", None, 2)
        alt_drop = [Finding(lessons[1], "review", "")]
        fixed, _ = corrected_copy(raw, child, alt_drop, frozenset({lessons[1].id}), 1.0)
        row = fixed["lobes"]["parietal"]["facts"][0]
        assert (row["object"], row["alt_object"]) == ("سمكه", None)

    asyncio.run(go())


def test_الأمرُ_في_الطرفية_يكتب_التقرير_ولا_يمسّ_الأصل(tmp_path: Path) -> None:
    async def build() -> str:
        child, _ = await _father("القطة نبات", "الحصان حيوان")
        return child.serialize()

    brain = tmp_path / "zubair.brain.v1.json"
    brain.write_text(asyncio.run(build()), encoding="utf-8")
    digest = hashlib.sha256(brain.read_bytes()).hexdigest()

    assert main(["--brain", str(brain), "--offline"]) == 0
    assert (tmp_path / "zubair.brain.v1.lessons.md").exists()
    assert not (tmp_path / "zubair.brain.v1.corrected.json").exists()
    report = json.loads((tmp_path / "zubair.brain.v1.lessons.json").read_text(encoding="utf-8"))
    assert report and all(item["status"] != "corrected" for item in report)

    assert main(["--brain", str(brain), "--offline", "--apply"]) == 0
    corrected = json.loads((tmp_path / "zubair.brain.v1.corrected.json").read_text(encoding="utf-8"))
    assert corrected["lobes"]["parietal"]["facts"] == json.loads(brain.read_text(encoding="utf-8"))["lobes"]["parietal"]["facts"]
    assert hashlib.sha256(brain.read_bytes()).hexdigest() == digest
