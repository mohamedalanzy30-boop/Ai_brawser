"""قرارُ الطلب شبكةٌ تتعلّم (`core/request_net.py`): تولد تحسب سلسلةَ الشروط القديمة حرفاً بحرف، ثم تتعلّم من الاستيضاح.

والسلسلةُ القديمة (`Syntax.request` قبل 2026-09-24) منقولةٌ هنا كما كانت — **مواصفةً** تُقاس عليها الشبكةُ عند
ميلادها على **كلِّ** تركيبٍ ممكنٍ للإشارات، لا على أمثلةٍ منتقاة. ثم يُحرَس أن ما تتعلّمه من الاستيضاح يخصّ الصيغةَ
المستوضَحة ولا يمسّ غيرها، وأنه يبقى بالحفظ.
"""

from __future__ import annotations

import itertools
import json
from typing import get_args

import numpy as np
import pytest

from tests.conftest import newborn
from zubair.brain.core import request_net
from zubair.brain.core.request_net import (
    ASK_KINDS,
    CLARIFY_LEX_RATE,
    INPUTS,
    PRAISE_RATE,
    REQUESTS,
    SIGNALS,
    RequestNet,
)
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import Feedback
from zubair.brain.lobes.syntax import QuestionKind, Syntax

# ————— المواصفة: السلسلةُ القديمة كما كانت في `Syntax.request` —————


def _old_request(s: dict[str, bool], asks: str | None) -> str:
    if s["سؤال_ذات"]:
        return "ذات"
    if s["مشاعر"]:
        return "مشاعر"
    if s["التباس"]:
        return "مُلتبس"
    if asks is not None:
        if s["حاله"]:
            return "حال"
        if s["رأي"]:
            return "رأي"
        if s["غد"]:
            return "مستقبل"
        if s["أمس"]:
            return "أمس"
        if s["جلسة"]:
            return "جلسة"
        if s["مفاضلة"]:
            return "اختيار"
        match asks:
            case "مكان":
                return "مكان"
            case "زمان":
                return "زمان"
            case "شخص":
                return "جنس" if s["ضمير"] else "شخص"
            case "عدد":
                return "عدد"
            case "تصديق":
                return "تصديق"
            case "سبب":
                return "سبب"
            case "اختيار":
                return "اختيار"
            case "كيفية":
                return "صفة"
            case _:
                return "فعل" if s["فعل"] else "جنس"
    if s["تصحيح"]:
        return "تصحيح"
    structural = s["بنية"]
    if s["مدح"] and not structural:
        return "مدح"
    if s["حاله"] and not structural:
        return "حال"
    if s["تحية"]:
        return "تحية"
    if structural:
        return "تعليم"
    return "حديث"


def test_أنواع_الأداة_وطلباتُها_تطابق_النحو() -> None:
    assert get_args(QuestionKind.__value__) == ASK_KINDS
    assert set(REQUESTS) >= {rule[2] for rule in request_net.RULES}


def test_تولد_تحسب_السلسلة_القديمة_على_كل_تركيبٍ_ممكن() -> None:
    """كلُّ تركيبٍ للإشارات الخمس عشرة × (لا أداة أو إحدى الأدوات التسع) — ٣٢٧٬٦٨٠ تركيباً — بأوزان الشبكة نفسها."""
    free = [name for name in SIGNALS if name != "استفهام"]
    net = RequestNet()
    k, f, r = len(request_net.RULES), len(INPUTS), len(REQUESTS)
    fire, first_layer, out = net.net.layers()
    w1, b1 = fire.w.reshape(f, k), fire.b
    w2, b2 = first_layer.w.reshape(k, k), first_layer.b
    w3, b3 = out.w.reshape(k, r), out.b
    index = {name: i for i, name in enumerate(INPUTS)}
    for asks in (None, *ASK_KINDS):
        rows = np.array(list(itertools.product((0.0, 1.0), repeat=len(free))), dtype=np.float32)
        x = np.zeros((rows.shape[0], f), dtype=np.float32)
        for j, name in enumerate(free):
            x[:, index[name]] = rows[:, j]
        if asks is not None:
            x[:, index["استفهام"]] = 1
            x[:, index[f"أداة:{asks}"]] = 1
        fired = np.maximum(x @ w1 + b1, 0)
        first = np.maximum(fired @ w2 + b2, 0)
        logits = first @ w3 + b3
        assert np.all((first == 0) | (first == 1)) and np.all(first.sum(axis=1) == 1), "تطلق قاعدةٌ واحدة لا أكثر"
        got = logits.argmax(axis=1)
        for row, choice in zip(rows, got, strict=True):
            signals = dict(zip(free, (bool(v) for v in row), strict=True))
            assert REQUESTS[choice] == _old_request(signals, asks), (asks, signals)


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("شو القطة؟", "جنس"),
        ("كيف الفيل؟", "صفة"),
        ("القطة حيوان", "تعليم"),
        ("مرحبا", "تحية"),
        ("أحسنت", "مدح"),
        ("ليش الثلج بارد؟", "سبب"),
        ("وين الكنكارو؟", "مكان"),
        ("شو بيعمل الحصان؟", "فعل"),
        ("كيف بتعمل هالشي؟", "مُلتبس"),
    ],
)
def test_والجمل_تُفهم_كما_كانت(said: str, want: str) -> None:
    syntax = Syntax()
    percept = Lexicon().perceive(said, False)
    decision = syntax.decide_request(percept, syntax.parse(percept))
    assert decision.request == decision.prior == want
    assert decision.confidence > 0.99


def _decide(syntax: Syntax, lexicon: Lexicon, said: str):
    percept = lexicon.perceive(said, False)
    return syntax.decide_request(percept, syntax.parse(percept))


def test_يتعلّم_من_الاستيضاح_الصيغةَ_بعينها_لا_غيرها() -> None:
    syntax, lexicon = Syntax(), Lexicon()
    unclear = _decide(syntax, lexicon, "كيف بتعمل هالشي؟")
    others = {s: _decide(syntax, lexicon, s).request for s in ("كيف الفيل؟", "شو القطة؟", "كيف بتعمل الكعكة؟", "مرحبا")}
    syntax.learn_request(unclear, "فعل", lex_rate=CLARIFY_LEX_RATE)
    assert _decide(syntax, lexicon, "كيف بتعمل هالشي؟").request == "مُلتبس", "استيضاحٌ واحد لا يكفي"
    syntax.learn_request(unclear, "فعل", lex_rate=CLARIFY_LEX_RATE)
    learned = _decide(syntax, lexicon, "كيف بتعمل هالشي؟")
    assert learned.request == "فعل" and learned.prior == "مُلتبس", "مرّتان تكفيان، والقاعدةُ نفسُها لم تتغيّر"
    assert {s: _decide(syntax, lexicon, s).request for s in others} == others, "ولا يمسّ صيغةً غيرها"


def test_والمدح_يثبّت_ولا_يقلب() -> None:
    syntax, lexicon = Syntax(), Lexicon()
    before = _decide(syntax, lexicon, "شو القطة؟")
    for _ in range(20):
        syntax.learn_request(before, before.request, lex_rate=PRAISE_RATE)
    after = _decide(syntax, lexicon, "شو القطة؟")
    assert after.request == before.request and after.confidence >= before.confidence


def test_وما_تعلّمه_يُحفَظ_ويُستعاد_وتوقيعٌ_آخر_يُترك() -> None:
    syntax, lexicon = Syntax(), Lexicon()
    unclear = _decide(syntax, lexicon, "كيف بتعمل هالشي؟")
    for _ in range(2):
        syntax.learn_request(unclear, "فعل", lex_rate=CLARIFY_LEX_RATE)
    state = json.loads(json.dumps(syntax.save(), ensure_ascii=False))
    again = Syntax()
    again.load(state)
    assert _decide(again, lexicon, "كيف بتعمل هالشي؟").request == "فعل"
    assert again.request_net.learned_phrases() == syntax.request_net.learned_phrases() > 0
    stale = dict(state)
    stale["request_net"] = {**state["request_net"], "signature": 1}
    fresh = Syntax()
    fresh.load(stale)
    assert _decide(fresh, lexicon, "كيف بتعمل هالشي؟").request == "مُلتبس", "بنيةٌ أخرى لا تُحمَّل أوزانُها"
    for bad in (None, "نص", {"request_net": 5}, {"request_net": {"signature": request_net.SIGNATURE, "lex": {"x": 1}}}):
        Syntax().load(bad)


# ————— في الدماغ —————

CLOCK = 1_000_000.0


async def test_الدماغ_يستوضح_ثم_يتعلّم_ممّن_أعاد_سؤاله() -> None:
    z = await newborn(0xC11, heritage=True)
    t = CLOCK
    for _ in range(2):
        asked = await z.hear("كيف بتعمل هالشي؟", t)
        assert z._unclear is not None, asked.text
        t += 20_000
        clear = await z.hear("شو بيعمل الشي؟", t)
        assert any("تعلّم من استيضاحك" in step.note for step in clear.trace)
        t += 20_000
    out = await z.hear("كيف بتعمل هالشي؟", t)
    assert any("كما تعلّمه من استيضاحك" in step.note for step in out.trace), [s.note for s in out.trace]
    assert z._unclear is None, "فهمها فلم يستوضح"


async def test_ولا_يتعلّم_من_خبرٍ_بعد_الاستيضاح_ولا_بعد_المهلة() -> None:
    z = await newborn(0xC12, heritage=True)
    await z.hear("كيف بتعمل هالشي؟", CLOCK)
    statement = await z.hear("القطة حيوان", CLOCK + 20_000)
    assert not any("تعلّم من استيضاحك" in step.note for step in statement.trace)
    await z.hear("كيف بتعمل هالشي؟", CLOCK + 60_000)
    late = await z.hear("شو بيعمل الشي؟", CLOCK + 60_000 + 10 * 60_000)
    assert not any("تعلّم من استيضاحك" in step.note for step in late.trace)
    assert z.syntax.request_net.learned_phrases() == 0


async def test_والمدح_في_الدماغ_يثبّت_طلبَ_ما_مُدح() -> None:
    z = await newborn(0xC13, heritage=True)
    await z.hear("القطة حيوان", CLOCK)
    await z.hear("شو القطة؟", CLOCK + 20_000)
    lessons = z.syntax.request_net.lessons
    await z.judge(Feedback(verdict="praise"))
    assert z.syntax.request_net.lessons == lessons + 1
    await z.hear("شو القطة؟", CLOCK + 40_000)
    await z.judge(Feedback(verdict="correct"))
    assert z.syntax.request_net.lessons == lessons + 1, "ولا يتعلّم الطلبَ من التصحيح: التصحيحُ عن المضمون"
