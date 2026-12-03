"""رتبةُ اليقين شبكةٌ تتعلّم التواضع (`core/certainty_net.py`): تولد تحسب شروطَ الرتبة، ولا تعلو عليها أبداً."""

from __future__ import annotations

import itertools
import json
from dataclasses import replace

import numpy as np

from zubair.brain.core.certainty_net import OUTPUTS, SIGNALS, CertaintyNet
from zubair.brain.core.review import Claim
from zubair.brain.core.types import Fact


def _old_rank(s: dict[str, bool]) -> str:
    """المواصفة: `review.rank_of` كما كانت قبل 2026-09-24، بإشاراتها."""
    if s["لا_حقيقة"]:
        return "ضعيف"
    if s["رآه"]:
        return "يقين"
    if s["تعميم"]:
        return "راجح" if s["استقراء_أو_دلالي"] else "ضعيف"
    if s["نزاع_قائم"] or s["واهية"]:
        return "ضعيف"
    if s["مقروء"]:
        return "راجح"
    return "راجح" if s["نزاع_انقضى"] else "يقين"


def test_تولد_تحسب_الرتبة_القديمة_على_كل_تركيب() -> None:
    net = CertaintyNet().net
    fire, first_layer, out = net.layers()
    k, f, r = len(net.rules), len(SIGNALS), len(OUTPUTS)
    x = np.array(list(itertools.product((0.0, 1.0), repeat=f)), dtype=np.float32)
    first = np.maximum(np.maximum(x @ fire.w.reshape(f, k) + fire.b, 0) @ first_layer.w.reshape(k, k) + first_layer.b, 0)
    got = (first @ out.w.reshape(k, r) + out.b).argmax(axis=1)
    for row, choice in zip(x, got, strict=True):
        assert OUTPUTS[choice] == _old_rank(dict(zip(SIGNALS, (bool(v) for v in row), strict=True)))


def _claim(subject: str = "زقفوط", source: str = "أبوه", **changes: object) -> Claim:
    fact = Fact(subject=subject, object="حيوان", confidence=0.9, taught_by=source, last_seen_tick=0)
    return replace(Claim(fact=fact, generalized=False, dispute="لا نزاع", seen=False, read=source == "المقروء"), **changes)


def test_يتواضع_فيما_صُحِّح_فيه_ثلاثاً_لا_مرّتين() -> None:
    net = CertaintyNet()
    claim = _claim()
    for expected in ("يقين", "يقين", "يقين"):  # قبل كلّ تصحيح: مرّتان لا تكفيان
        decision = net.rank(claim)
        assert decision.rank == expected and decision.prior == "يقين"
        net.corrected(decision)
    assert net.rank(claim).rank == "راجح"
    assert net.rank(_claim("قطه")).rank == "يقين", "ولا يتواضع في غير ما أخطأ فيه"


def test_والمدح_يعيده_إلى_الشروط_لا_فوقها() -> None:
    net = CertaintyNet()
    claim = _claim()
    for _ in range(3):
        net.corrected(net.rank(claim))
    assert net.rank(claim).rank == "راجح"
    for _ in range(4):
        net.praised(net.rank(claim))
    assert net.rank(claim).rank == "يقين"
    read = _claim("ياقوت", "المقروء")
    for _ in range(20):
        net.praised(net.rank(read))
    assert net.rank(read).rank == "راجح", "المقروءُ لا يبلغ اليقينَ أبداً — عهدٌ لا يمسّه تعلّم"
    general = _claim("فسطاق", generalized=True)
    for _ in range(20):
        net.praised(net.rank(general))
    assert net.rank(general).rank == "ضعيف", "والتعميمُ بشبهٍ حرفيّ لا يُجزَم به"


def test_وما_تعلّمه_يُحفَظ() -> None:
    net = CertaintyNet()
    for _ in range(3):
        net.corrected(net.rank(_claim()))
    again = CertaintyNet()
    again.load(json.loads(json.dumps(net.save())))
    assert again.rank(_claim()).rank == "راجح"
    for bad in (None, 5, {"signature": 1}):
        CertaintyNet().load(bad)
