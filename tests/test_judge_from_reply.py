"""حكمُك من كلامك التالي: يفعل في دماغه ما يفعله زرّ «أحسنت» و«خطأ»، ويقول لماذا.

القارئ نفسُه (`core/verdict.py`) له اختباراتُه في `test_verdict.py`. وهنا ما
يفعله الدماغ بما قُرئ: يُنفَّذ الحكمُ فعلاً، ويُستهلك مرّة، ويسكت حيث لا حكم.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from conftest import newborn

from zubair.brain.core.types import Feedback


async def test_لا_جوابَ_معلَّق_لا_حكم() -> None:
    zubair = await newborn()
    assert await zubair.judge_from_reply("أحسنت") is None


async def test_مدحٌ_من_كلامك_يُنفَّذ_ويقول_لماذا() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")

    judged = await zubair.judge_from_reply("أحسنت يا زبير")

    assert judged is not None
    verdict, result = judged
    assert verdict == "praise"
    assert "أحسنت يا زبير" in result.learned[0], "يقول ما قرأ منه الحكم"
    assert len(result.learned) > 1, "وما تعلّمه بعد ذلك كما يفعل الزرّ"
    assert zubair.metrics.recent_accuracy == 1.0, "الحكم دخل سجلّ أحكام أبيه فعلاً"


async def test_تصحيحٌ_بصواب_يُتعلَّم_كما_لو_كُتب_في_حقل_الصواب() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")
    await zubair.judge(Feedback(verdict="praise"))
    await zubair.hear("البندورة حيوان")

    judged = await zubair.judge_from_reply("لا، البندورة خضار")

    assert judged is not None
    verdict, result = judged
    assert verdict == "correct"
    assert "البندورة خضار" in result.learned[0], "يقول ما فهمه صواباً"
    assert any("تعلّم من تصحيحك" in line for line in result.learned)

    out = await zubair.hear("شو البندورة؟")
    assert "خضار" in out.text, f"الصواب مسترجَعٌ فعلاً: «{out.text}»"


async def test_تخطئةٌ_بلا_صواب_تقول_إنه_لم_يتعلّم_بديلاً() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")

    judged = await zubair.judge_from_reply("غلط")

    assert judged is not None
    verdict, result = judged
    assert verdict == "correct"
    assert "لم يتعلّم بديلاً" in result.learned[0]


async def test_الحكم_يُستهلك_مرّة_واحدة() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")

    assert await zubair.judge_from_reply("أحسنت") is not None
    assert await zubair.judge_from_reply("أحسنت") is None, "لا حكمَ ثانٍ على الجواب نفسه"


async def test_ما_ليس_حكماً_يمرّ_ولا_يمسّ_الحكم_المعلَّق() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")

    assert await zubair.judge_from_reply("الحوت ليس سمكة") is None
    assert await zubair.judge_from_reply("صح؟") is None

    # والجوابُ الأخير ما زال ينتظر حكمه، بزرٍّ قديم أو بجملةٍ لاحقة
    result = await zubair.judge(Feedback(verdict="praise"))
    assert result.learned


async def test_جوابٌ_عن_سؤالٍ_سأله_لا_يُحكَم_به_عليه() -> None:
    zubair = await newborn()
    await zubair.hear("القطة حيوان")
    assert zubair._pending is not None
    zubair._pending = replace(zubair._pending, strategy="ASK_QUESTION")

    assert await zubair.judge_from_reply("لا، القطة حيوان") is None


# ————— وفي الحوار: وسمُ الحكم على فقاعة الجواب المحكوم عليه —————


async def test_وسمُ_الحكم_يقع_على_فقاعة_الجواب_المحكوم_لا_على_آخر_ما_قاله(monkeypatch: pytest.MonkeyPatch) -> None:
    """بين جوابه وحكمك قد يبادر هو بكلام (`_live_once`)، أو يراجع درساً على الموسوعة (`_verify_lesson`)، أو يردّ على أمر.

    وكان «أحسنت» وما تعلّمه منها يُلصَقان تحت **آخر** فقاعةٍ منه — مبادرةٍ لم تُحكَم — والجوابُ المحكومُ عليه بلا وسم.
    والحكمُ في دماغه يقع على الجواب المعلَّق بنبضته (`PendingJudgement.tick`)، فبها يُلحَق وسمُه.
    """
    import httpx

    from zubair.brain import brain as brain_module
    from zubair.brain.core.web import WebResult
    from zubair.web import app as web

    async def offline(topic: str) -> WebResult:
        return WebResult("", "", "لا اتصال هنا", offline=True)

    monkeypatch.setattr(brain_module, "fetch_topic", offline)  # مراجعةُ الدرس على الموسوعة لا تلمس الشبكة
    saved = (web.STATE.child, web.STATE.storage, web.STATE.session)
    web.STATE.child = await newborn(heritage=True)
    web.STATE.session = web.Session()
    try:
        transport = httpx.ASGITransport(app=web.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://zubair") as client:

            async def say(text: str) -> None:
                reply = await client.post("/api/say", data={"text": text})
                assert reply.status_code == 200, reply.text

            await say("القطة حيوان")
            await say("شو القطة؟")
            turns = web.STATE.session.turns
            answer = turns[-1]
            assert answer.role == "child" and "حيوان" in answer.text, answer.text
            # ثم بادر هو بكلامٍ قبل أن تحكم — كما يُلحِق `_live_once` ما قاله بمبادرته
            initiative = web.Turn(role="child", text="ما الكائن؟", kind="initiative")
            turns.append(initiative)

            await say("أحسنت")
            assert answer.verdict == "praise", "الحكمُ على جوابه المحكوم عليه"
            assert answer.learned and "أحسنت" in answer.learned[0], answer.learned
            assert initiative.verdict is None and not initiative.learned, "والمبادرةُ لم يحكم عليها أحد"
    finally:
        web.STATE.child, web.STATE.storage, web.STATE.session = saved
