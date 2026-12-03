"""————— النموّ العصبيّ (`core/neurogenesis.py` و`core/net.py`): شبكاتُه تكبر بقدر حاجتها وطورها —————

طلبُ الأب: «تكبير الشبكات بخلايا وطبقاتٍ أكثر حسب ما يحتاج الدماغ وتطوره». وأخطرُ ما يُحرَس ثلاثة: أن النموَّ نفسَه **لا
يغيّر حسابَ الشبكة** (إلا تقريبَ آخر خانة)، وأنها **لا تنمو بلا حاجةٍ ولا قبل طورها**، وأن ما لم ينفع **يُقصّ** فترجع إلى حجمها.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core import glia
from zubair.brain.core import neurogenesis as ng
from zubair.brain.core.net import GROWTH_WINDOW, MAX_RESIDUALS, MAX_WIDTH_FACTOR, Mlp, Residual
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.tensor import Rng


def _net() -> Mlp:
    return Mlp([26, 24, 9], ["tanh", "none"], Rng(3))


X = np.linspace(-1, 1, 26).astype(np.float32)

#: النموُّ مطابقٌ رياضياً، والجمعُ بالعائمة يتغيّر ترتيبُه بطول المتّجه على بعض المعالجات: قِيس فرقٌ صفر على numpy ١٫٢٦ و٢٫٥
#: هنا، وسقط التطابقُ الحرفيّ على خادم CI (٣٫١٤) — فالمقارنةُ إلى آخر خانةٍ لا أكثر، ويُقال الفرقُ إن تجاوزها
ROUNDING = 1e-5


def _same(before: np.ndarray, after: np.ndarray) -> None:
    gap = float(np.abs(np.asarray(after) - np.asarray(before)).max())
    assert gap <= ROUNDING, f"النموّ غيّر الحساب بأكثر من تقريب آخر خانة: {gap:.2e}"


# ————— النموُّ لا يغيّر الحساب —————


def test_زيادةُ_خلايا_الطبقة_الخفيّة_لا_تغيّر_الخرجَ_ومخارجُ_الجديد_أصفار() -> None:
    net = _net()
    before = net.forward(X).copy()
    assert net.widen(6, Rng(9)) == 6 and net.hidden == 30
    _same(before, net.forward(X))
    out_w = net.layers[-1].w.reshape(30, 9)
    in_w = net.layers[0].w.reshape(26, 30)
    assert not out_w[24:].any(), "مخارجُ الخلايا الجديدة يجب أن تولد أصفاراً"
    assert np.abs(in_w[:, 24:]).sum() > 0, "ومداخلُها عشوائيةٌ صغيرة كي تتعلّم"


def test_الطبقةُ_المضافة_تمرّر_ما_يصلها_كما_هو_ثم_تتعلّم() -> None:
    net = _net()
    before = net.forward(X).copy()
    assert net.deepen(Rng(11)) and net.residuals == 1
    assert isinstance(net.layers[1], Residual)
    _same(before, net.forward(X))
    target = np.arange(9, dtype=np.float32) / 10
    grad = np.zeros(9, dtype=np.float32)
    first = float(np.abs(net.forward(X) - target).max())
    for _ in range(80):
        grad[:] = net.forward(X) - target
        net.backward(grad)
        net.step_plain(0.05)
    assert float(np.abs(net.forward(X) - target).max()) < first / 10
    assert np.abs(net.layers[1].v.w).sum() > 0, "فرعُ الطبقة المضافة تعلّم"


@pytest.mark.parametrize("how", ["طبقةٌ", "خلايا"])
def test_ما_نما_يتدرّب_بـAdam_لا_بالسهل_وحده(how: str) -> None:
    """الصدغيُّ والمهادُ يتدرّبان بـ`step` (Adam) لا بـ`step_plain` — ومن نمت شبكتُه بعدهما يجب أن يبقى يتعلّم. كانت
    `Residual.step` تمرّر `weight_decay` إلى `Dense.step` بعد أن حُذف وسيطُه (`132b7e8`، 2026-10-13: «الدوالّ الميتة»)
    فيرمي `TypeError` عند أوّل خطوة — وما قبله كلُّه يتدرّب بالسهل فلم يُرَ."""
    net = _net()
    assert net.deepen(Rng(11)) if how == "طبقةٌ" else net.widen(6, Rng(9))
    target = np.arange(9, dtype=np.float32) / 10
    first = float(np.abs(net.forward(X) - target).max())
    for _ in range(60):
        net.backward(net.forward(X) - target)
        net.step(0.02)
    last = float(np.abs(net.forward(X) - target).max())
    assert last < first / 2, f"لم يتعلّم بـAdam بعد النموّ: {first:.3f} ← {last:.3f}"


def test_للنموّ_سقف_والخلايا_قبل_الطبقات() -> None:
    net = _net()
    while net.widen(10):
        pass
    assert net.hidden == 24 * MAX_WIDTH_FACTOR and not net.can_widen()
    for _ in range(MAX_RESIDUALS + 2):
        net.deepen()
    assert net.residuals == MAX_RESIDUALS and not net.can_deepen() and not net.can_widen()
    single = Mlp([26, 64], ["tanh"], Rng(1))
    assert not single.growable and single.widen(4) == 0 and not single.deepen(), "شبكةٌ بلا طبقةٍ خفيّة لا تنمو"


# ————— الحفظ: الشبكةُ النامية تُقرأ بحجمها —————


def test_الشبكةُ_النامية_تُحفَظ_وتُقرأ_بحجمها_في_شبكةٍ_وُلدت_صغيرة() -> None:
    net = _net()
    net.widen(6, Rng(2))
    net.deepen(Rng(4))
    net.growth.observe(0.3)
    saved = json.loads(json.dumps(net.save()))
    fresh = _net()
    fresh.load(saved)
    assert fresh.shape() == net.shape() and np.allclose(fresh.forward(X), net.forward(X))
    assert fresh.growth.updates == 1 and math.isclose(fresh.growth.err, 0.3)


@pytest.mark.parametrize(
    "spoil",
    [
        lambda s: s["layers"][0].__setitem__("in_dim", 30),
        lambda s: s["layers"][-1].__setitem__("out_dim", 4),
        lambda s: s["layers"][0].__setitem__("w", [float("nan")] * 26 * 30),
        lambda s: s["layers"].insert(1, {"kind": "residual", "u": {}, "v": {}}),
    ],
)
def test_وما_لا_تقدر_الشبكةُ_أن_تنمو_إليه_أو_فيه_عطبٌ_لا_يُحمَّل_منه_حرف(spoil) -> None:
    net = _net()
    net.widen(6, Rng(2))
    saved = json.loads(json.dumps(net.save()))
    spoil(saved)
    fresh = _net()
    before = fresh.forward(X).copy()
    fresh.load(saved)
    assert fresh.shape() == "26 ← 24 ← 9" and np.array_equal(before, fresh.forward(X))


def test_خلايا_فوق_السقف_لا_تُقرأ() -> None:
    big = Mlp([26, 24 * MAX_WIDTH_FACTOR + 8, 9], ["tanh", "none"], Rng(1))
    fresh = _net()
    fresh.load(json.loads(json.dumps(big.save())))
    assert fresh.hidden == 24


# ————— متى يحتاج —————


def test_الخطأُ_الثابت_يُعدّ_كفّاً_عن_التحسّن_والهابط_لا() -> None:
    flat = _net().growth
    for _ in range(GROWTH_WINDOW * 3):
        flat.observe(0.4)
    assert flat.plateaus >= 2
    falling = _net().growth
    for i in range(GROWTH_WINDOW * 3):
        falling.observe(0.5 * (0.995**i))
    assert falling.plateaus == 0


def _hungry(net: Mlp, err: float = 0.3) -> None:
    g = net.growth
    g.err, g.since_event, g.plateaus, g.updates = err, ng.MIN_UPDATES + 1, ng.PLATEAU_WINDOWS, 1000


def test_لا_ينمو_بلا_حاجةٍ_ولا_قبل_طوره() -> None:
    net = _net()
    assert "يتعلّم بعدُ" in (ng.needs_growth(net, lessons=10_000) or "")
    _hungry(net)
    assert "ينتظر طوره" in (ng.needs_growth(net, lessons=ng.STAGE_BASE - 1) or "")
    assert ng.needs_growth(net, lessons=ng.STAGE_BASE) is None
    net.growth.err = ng.ERR_FLOOR / 2
    assert "صغير" in (ng.needs_growth(net, lessons=10_000) or "")
    _hungry(net)
    net.growth.plateaus = ng.PLATEAU_WINDOWS - 1
    assert "يتحسّن" in (ng.needs_growth(net, lessons=10_000) or "")
    assert [ng.stage_lessons(k) for k in range(4)] == [30, 60, 120, 240], "كلُّ نموٍّ بعده يحتاج ضعفَ الدروس"


# ————— في الدماغ: النموُّ في النوم، وفترةُ الاختبار —————


async def _brain() -> Zubair:
    child = await newborn(heritage=True)
    child._lessons = 100
    return child


async def test_في_النوم_تنمو_الشبكةُ_المحتاجة_ويقول_ذلك_ولا_يتغيّر_حسابُها() -> None:
    child = await _brain()
    net = child.basal_ganglia._net
    state = np.linspace(-0.5, 0.5, net.layers[0].in_dim).astype(np.float32)
    before = net.forward(state).copy()
    _hungry(net)
    result = await child.sleep(1)
    assert net.hidden == 30
    _same(before, net.forward(state))
    assert result.grew and "العُقد القاعدية" in result.grew[0]
    assert child.neuro.history[-1].kind == "widen" and net.growth.probation is not None
    orbito = child.orbitofrontal._net
    assert orbito.hidden == 8, "والمداريةُ لم تحتج فلم تنمُ"


async def test_ما_لم_ينفع_في_فترة_اختباره_يُقصّ_وما_نفع_يبقى() -> None:
    child = await _brain()
    net = child.basal_ganglia._net
    _hungry(net)
    ng.develop(child)
    assert net.hidden == 30
    net.growth.since_event = ng.PROBATION_UPDATES
    net.growth.err = 0.3  # لم يهبط
    events = ng.develop(child)
    assert (
        events[0].kind == "pruned" and net.hidden == 24 and net.growth.pruned == 1 and net.growth.events == 0
    )
    assert f"{ng.MIN_UPDATES * 2}" in (ng.needs_growth(net, child.lessons) or ""), "وبعد القصّ صبرٌ أطول"

    _hungry(net)
    net.growth.since_event = ng.MIN_UPDATES * 2 + 1
    ng.develop(child)
    net.growth.since_event = ng.PROBATION_UPDATES
    net.growth.err = 0.3 * (1 - ng.PROBATION_GAIN) - 0.01
    events = ng.develop(child)
    assert events[0].kind == "integrated" and net.hidden == 30 and net.growth.probation is None


async def test_الدماغُ_النامي_يُحفَظ_ويُستعاد_ويراه_الحارس_ويُنسَخ() -> None:
    storage = MemoryStorage()
    child = await newborn(storage=storage, heritage=True)
    net = child.basal_ganglia._net
    net.widen(6, Rng(5))
    net.deepen(Rng(6))
    await child.save()
    again = await Zubair.create(storage=storage, seed=0xABC123, heritage=True)
    assert again.basal_ganglia._net.shape() == net.shape()
    names = {name for name, _ in glia.iter_nets(child.lobe_table())}
    assert "basalGanglia._net[1].u" in names and "basalGanglia._net[1].v" in names
    assert glia.quick_weight_check(child.lobe_table()) == []
    twin = await glia.clone_of(child)
    assert twin.basal_ganglia._net.shape() == net.shape()
    old = json.loads(child.serialize())
    del old["lobes"]["neurogenesis"]
    fresh = await newborn(heritage=False)
    assert fresh._restore(old) and fresh.neuro.history == []


async def test_جوابُه_بعد_النموّ_هو_جوابُه_قبله_حرفاً() -> None:
    child = await newborn(heritage=True)
    plain = await glia.clone_of(child)
    grown = await glia.clone_of(child)
    for net in (grown.basal_ganglia._net, grown.orbitofrontal._net):
        net.widen(6, Rng(7))
        net.deepen(Rng(8))
    for question in ("شو القطة؟", "كيف الشمس؟", "شو الزقفوط؟", "الفيل حيوان"):
        a, b = await plain.hear(question), await grown.hear(question)
        assert (a.text, a.strategy) == (b.text, b.strategy), question


async def test_سجلُّ_النموّ_في_اللقطة_ويُقرأ_بتسامح() -> None:
    child = await _brain()
    _hungry(child.basal_ganglia._net)
    ng.develop(child, now_ms=5.0)
    saved = json.loads(json.dumps(child.neuro.save()))
    state = ng.NeuroState()
    state.load(saved)
    assert len(state.history) == 1 and state.history[0].kind == "widen" and state.history[0].at_ms == 5.0
    state.load(
        {
            "history": [
                {"at_ms": "لا"},
                5,
                {"at_ms": 1, "net": "x", "kind": "widen", "before": "a", "after": "b", "why": "c"},
            ]
        }
    )
    assert len(state.history) == 1
    rows = ng.table(child)
    assert {r["key"] for r in rows} == {"basalGanglia", "orbitofrontal"}
