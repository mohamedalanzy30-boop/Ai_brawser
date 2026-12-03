"""المرحلة ١ — اللدونة: حكمُ الأب يصل الشبكات التي وُعد أنها تتعلّم منه، فيزيد عدّادُها وتتغيّر أوزانُها (2026-10-16).

قِيس في التشخيص (`docs/mechanisms-phase0.md`) أن عدّادات الدروس صفرٌ في دماغ الأب، فكان السؤال: أمقطوعٌ الطريق؟ ولا انقطاع —
أحكامُه الـ٢٩٠ سبقت وصولَ هذه الشبكات إلى جواله. فهذا الملفُّ يحرس الطريقَ نفسَه، ويقول صراحةً ما يتعلّم ولا يغيّر شيئاً.
"""

from __future__ import annotations

import copy
import json

from zubair.brain.exam.run import born_with_heritage

SUBJECTS = ("القطة", "الكلب", "التفاحة", "الموز", "الفيل", "الأسد", "الوردة", "البحر", "الشمس", "القمر", "الحصان", "السمك")
START = 1.7e12
STEP = 20_000.0


def _snap(lobe) -> str:
    return json.dumps(lobe.save(), sort_keys=True, ensure_ascii=False, default=str)


async def _ten_verdicts(z) -> tuple[int, int]:
    """عشرةُ أحكامٍ على عشرة أجوبةٍ جازمة، مدحٌ وتصحيحٌ بالتناوب. يعيد (عددَ الأحكام، وكم منها على ردٍّ غيرِ مفروض)."""
    clock, given, free = START, 0, 0
    for subject in SUBJECTS:
        clock += STEP
        out = await z.hear(f"شو {subject}؟", at=clock)
        if out.kind != "answer":
            continue
        free += not z._pending.forced
        reply = "أحسنت" if given % 2 == 0 else "لا غلط"
        assert await z.judge_from_reply(reply) is not None
        clock += STEP
        await z.hear(reply, at=clock)
        given += 1
        if given == 10:
            break
    return given, free


async def test_عشرةُ_أحكامٍ_تزيد_عدّادَ_كلِّ_شبكةٍ_تتعلّم_منها_عشرةً_وتغيّر_أوزانَها() -> None:
    z = await born_with_heritage(0x51)
    before = {name: _snap(lobe) for name, lobe in (("cingulate", z.cingulate), ("accumbens", z.nucleus_accumbens), ("certainty", z.certainty))}
    counts = (z.cingulate.lesson_count, z.nucleus_accumbens.lesson_count, z.certainty.save()["lessons"])
    given, _ = await _ten_verdicts(z)
    assert given == 10
    assert z.cingulate.lesson_count - counts[0] == 10, "الحزام: كلُّ حكمٍ درس"
    assert z.nucleus_accumbens.lesson_count - counts[1] == 10, "نواة المتكأ: كلُّ حكمٍ درس"
    assert z.certainty.save()["lessons"] - counts[2] == 10, "رتبة اليقين: كلُّ حكمٍ على جوابٍ جازم درس"
    for name, lobe in (("cingulate", z.cingulate), ("accumbens", z.nucleus_accumbens), ("certainty", z.certainty)):
        assert _snap(lobe) != before[name], f"{name}: الأوزانُ بعد الأحكام غيرُها قبلها"


async def test_المداريةُ_تتعلّم_من_الردّ_غير_المفروض_وحده() -> None:
    """في الأسئلة العشرة عن جنسٍ يعرفه يفرض القانونُ الاستراتيجية، فلا يُحسب لها اختيارٌ ولا تتعلّم — بقصد (`brain.py` قرب
    `orbitofrontal.update`). وعدّادُها يساوي ما لم يُفرض."""
    z = await born_with_heritage(0x52)
    before = z.orbitofrontal.save()["lessons"]
    _, free = await _ten_verdicts(z)
    assert z.orbitofrontal.save()["lessons"] - before == free


async def test_المداريةُ_لا_تغيّر_سلوكاً_ولو_فسدت_أوزانُها() -> None:
    """**تتعلّم ولا تغيّر شيئاً** — قِيل ذلك صراحةً بدل إصلاحٍ شكلي (طلبُ صاحب المشروع في المرحلة ١). خرجُها يُقرأ في الأثر
    وحده. ومن ربطها بالاختيار يومًا فهذا الاختبار يسقط، فيُحدَّث معه CLAUDE.md."""
    import numpy as np

    base = await born_with_heritage(0x53)
    spoiled = copy.deepcopy(base)
    noise = np.random.default_rng(7)
    for layer in spoiled.orbitofrontal._net.layers:
        layer.w[:] = noise.normal(0.0, 3.0, size=len(layer.w))
        layer.b[:] = noise.normal(0.0, 3.0, size=len(layer.b))
    assert _snap(spoiled.orbitofrontal) != _snap(base.orbitofrontal)
    assert spoiled.orbitofrontal.expected("ANSWER_MEMORY") != base.orbitofrontal.expected("ANSWER_MEMORY")
    dialogue = ("مرحبا", "شو الزقفوط؟", "الزقفوط نبات", "شو الزقفوط؟", "أحسنت", "كيف القمر؟", "لا غلط", "كيفك؟", "ليش الثلج بارد؟")
    clock = START
    for line in dialogue:
        clock += STEP
        for z in (base, spoiled):
            await z.judge_from_reply(line)
        a, b = await base.hear(line, at=clock), await spoiled.hear(line, at=clock)
        assert (a.kind, a.strategy, a.text) == (b.kind, b.strategy, b.text), line


async def test_نوعُ_الكلام_يتعلّم_بقدر_ما_يُصحَّح_خطؤه() -> None:
    """يتعلّم من «هذا سؤال» حين كان قرارُه غيرَه (`Correction.changed`) — وتصحيحُ ما صار يعرفه لا يُحسب درساً."""
    z = await born_with_heritage(0x54)
    before = z.speech_acts.lessons
    changed = 0
    clock = START
    for k in range(10):
        clock += STEP
        z.speech_act(f"اكتب قصيدة عن البحر {k}", at=clock)
        correction = z.correct_speech_act("هذا سؤال", at=clock + 1000)
        assert correction is not None
        changed += correction.changed
    assert z.speech_acts.lessons - before == changed
    assert 1 <= changed < 10, "تعلّم من أوّلها ثم صار يقرؤها سؤالاً"
