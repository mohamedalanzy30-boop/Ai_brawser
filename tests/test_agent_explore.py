"""النسخة ٤ من تصميم المرحلة ٢: **قيمةُ الكشف** — ما يُتوقَّع أن يجده التسلسلُ المتخيَّل من طعامٍ لم يُرَ (`memory.Reveal` و`PlannerSpec.explore`).

السببُ المقيس (ملاحظات التطوير): القيمةُ المتعلَّمة لا تحمل إشارةَ استكشاف، فيجوع العاملُ حين لا يعرف طعاماً قريباً: عاملٌ بنموذجٍ دقيق لا يتحرّك إلا ٣٤–٣٧٪ من الدورات وتُرى خريطتُه
خاليةً من أيّ طعامٍ معروف في ٤٦–٥٧٪ من الدورات الجائعة (طاقة < ٠٫٤٥)؛ وبإضافة هذا الحدّ على العامل نفسِه هبط الجوعُ الشديد من ٠٫٢٨/٠٫٥٠ إلى ٠٫٠٧/٠٫٠٧ (١٢ ألف دورة، بذرتان).

ما يُحرَس هنا: يُعَدّ كلُّ خانةٍ مرّةً واحدة على طول التسلسل، ولا يُعَدّ ما يُرى الآن، وحدودُ الشبكة، واعتقادُ الخريطة هو ما يُجمَع؛ وفي المخطِّط: يُفضَّل الاتجاهُ إلى منطقةٍ محتملةِ الطعام
حين يجوع، ولا أثرَ حين يشبع أو يُعطَّل الحدّ (`explore = 0` يعيد الدرجات حرفاً).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from zubair.brain.agent.memory import SpatialMemory
from zubair.brain.agent.planner import Planner
from zubair.brain.agent.senses import CH_FOOD, SENSE_DIM, RawSense
from zubair.brain.agent.spec import DriveSpec, MemorySpec, PlannerSpec

SIZE, RADIUS = 20, 3


def _frame(pos: tuple[int, int]) -> RawSense:
    side = 2 * RADIUS + 1
    return RawSense(np.zeros((side, side, 5), dtype=np.float32), np.ones((side, side), dtype=np.float32), np.zeros(4, dtype=np.float32), False, pos, SIZE)


def _memory(**over) -> SpatialMemory:
    return SpatialMemory(replace(MemorySpec(), **over), SIZE)


def _believe(memory: SpatialMemory, cells: dict[tuple[int, int], float]) -> None:
    """يضع اعتقاداً في خاناتٍ لم تُرَ الآن (بعد مشاهدةٍ أخرى بعيدة)."""
    memory.observe(_frame((0, 0)))
    for (x, y), value in cells.items():
        memory.last_t[x, y] = 0
        memory.belief[CH_FOOD, x, y] = value
    memory._eff = None
    memory._table = None


def test_الكشف_يعدّ_كلّ_خانةٍ_مرّةً_واحدة_على_طول_التسلسل() -> None:
    m = _memory()
    m.observe(_frame((0, 0)))
    m.last_t[:] = 0
    m.belief[CH_FOOD] = 0.5
    m._eff = None
    reveal = m.reveal(2, RADIUS)
    first = reveal.gain(np.array([[10.0, 10.0], [10.0, 10.0]]))
    assert first == pytest.approx([49 * 0.25, 49 * 0.25]), "b(1 − b) = ٠٫٢٥ لكلّ خانةٍ باعتقاد ٠٫٥"
    again = reveal.gain(np.array([[10.0, 10.0], [11.0, 10.0]]))
    assert again == pytest.approx([0.0, 7 * 0.25]), "العودةُ إلى الموضع نفسه لا تكشف شيئاً والخطوةُ جانباً تكشف الشريطَ الجديد (٧ خانات)"
    back = reveal.gain(np.array([[10.0, 10.0], [10.0, 10.0]]))
    assert back == pytest.approx([0.0, 0.0])


def test_لا_كشف_في_ما_يُرى_الآن_ولا_خارج_الشبكة_والمجموعُ_تباينُ_اعتقاد_الطعام() -> None:
    m = _memory()
    m.observe(_frame((10, 10)))  # يرى الآن نافذتَه كلَّها: اعتقادُها معلوم (٠)
    m.belief[CH_FOOD, 9, 9] = 1.0  # اعتقادٌ في خانةٍ مرئيّة: لا يُجمَع
    m._eff = None
    assert m.reveal(1, RADIUS).gain(np.array([[10.0, 10.0]])) == pytest.approx([0.0])
    _believe(m, {(15, 10): 0.4, (16, 12): 0.1})
    belief = m.effective()[0].reshape(SIZE, SIZE).astype(np.float64)
    seen_now = m.last_t == m.t
    expected = float((belief * (1.0 - belief) * ~seen_now)[12:19, 7:14].sum())
    assert expected > 0.4 * 0.6 + 0.1 * 0.9 - 1e-9
    assert m.reveal(1, RADIUS).gain(np.array([[15.0, 10.0]]))[0] == pytest.approx(expected, rel=1e-6), "المجموعُ تباينُ اعتقاد الطعام b(1 − b) في النافذة كلِّها ما عدا ما يُرى الآن"
    # نافذةٌ تخرج من الشبكة تعدّ الصالحَ منها وحده
    corner = m.reveal(1, RADIUS).gain(np.array([[0.0, 0.0]]))[0]
    assert corner == pytest.approx(float((belief * (1.0 - belief) * ~seen_now)[0:4, 0:4].sum()), rel=1e-6)
    assert np.isfinite(m.reveal(1, RADIUS).gain(np.array([[19.0, 19.0]]))).all()


def test_الطعامُ_المتذكَّر_باعتقادٍ_١_ليس_كشفاً_فلا_يحوم_العاملُ_حوله_جامعاً_المكافأة() -> None:
    known, empty = _memory(), _memory()
    _believe(known, {(15, 10): 1.0})
    _believe(empty, {(15, 10): 0.0})
    g_known = known.reveal(1, RADIUS).gain(np.array([[15.0, 10.0]]))[0]
    g_empty = empty.reveal(1, RADIUS).gain(np.array([[15.0, 10.0]]))[0]
    assert g_known == pytest.approx(g_empty, abs=1e-9), "خانةٌ فيها طعامٌ معروفٌ تساوي خانةً معروفةَ الخلوّ: لا مجهولَ فيها"
    half = _memory()
    _believe(half, {(15, 10): 0.5})
    assert half.reveal(1, RADIUS).gain(np.array([[15.0, 10.0]]))[0] == pytest.approx(g_empty + 0.25, abs=1e-6), "والمجهولُ الأقصى عند ٠٫٥"


def _toy_planner(explore: float) -> tuple[Planner, SpatialMemory, DriveSpec]:
    """عالمُ لعبة: فعلان — ٠ غرباً و١ شرقاً (خلية = ٢/١٩ في الموضع المطبَّع)، والقيمةُ صفر؛ وذاكرةٌ فيها طعامٌ محتملٌ شرقاً (اعتقاد ٠٫٢ في كلّ خانة) وخانات الغرب فارغةٌ مرئيّةٌ سابقاً."""
    drive = DriveSpec(np.zeros(4), np.ones(4), np.array([1.0, 0.8, 0.5, 0.6]), -np.ones(4), np.ones(4))
    m = _memory()
    m.observe(_frame((0, 0)))
    m.last_t[:] = 0
    m.belief[CH_FOOD] = 0.0
    m.belief[CH_FOOD, 12:20, :] = 0.2
    m._eff = None
    step_size = 2.0 / 19.0

    def step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        nxt = sense.copy()
        nxt[:, 0] += np.where(actions == 1, step_size, np.where(actions == 0, -step_size, 0.0)).astype(np.float32)
        return nxt, dev.copy()

    spec = PlannerSpec(
        sequences=4, horizon=4, epsilon=0.0, epsilon_start=0.0, epsilon_decay=0, warm=0, mutate=0.0, mix=0.0, first=0.0, method="shoot", rounds=1, explore=explore,
    )
    planner = Planner(spec, 0.95, drive, step, lambda s, d: np.zeros(len(s)), 2, seed=1)
    planner.reveal_factory = lambda n: m.reveal(n, RADIUS)
    planner.meal = 0.4375
    return planner, m, drive


def _sense_at(x_cells: float) -> np.ndarray:
    sense = np.zeros(SENSE_DIM, dtype=np.float32)
    sense[0] = 2.0 * x_cells / (SIZE - 1) - 1.0
    sense[1] = 0.0
    return sense


def test_يُفضِّل_المخطِّطُ_التسلسلَ_إلى_منطقةٍ_محتملة_الطعام_حين_يجوع() -> None:
    planner, _, _ = _toy_planner(explore=1.0)
    east, west = np.ones((1, 4), dtype=np.int64), np.zeros((1, 4), dtype=np.int64)
    hungry = np.array([-0.6, 0.0, 0.0, 0.0], dtype=np.float32)
    scores = planner._score(np.vstack([east, west]), _sense_at(9.0), hungry)
    assert scores[0] > scores[1] + 0.05, scores
    assert planner.plan(_sense_at(9.0), hungry, np.vstack([east, west])) == 1


def test_لا_أثرَ_حين_يشبع_أو_حين_يُعطَّل_الحدّ_ودرجاتُه_حرفاً_كما_كانت() -> None:
    sated = np.array([0.5, 0.0, 0.0, 0.0], dtype=np.float32)
    hungry = np.array([-0.6, 0.0, 0.0, 0.0], dtype=np.float32)
    seqs = np.vstack([np.ones((1, 4), dtype=np.int64), np.zeros((1, 4), dtype=np.int64)])
    on, _, _ = _toy_planner(explore=1.0)
    scores = on._score(seqs, _sense_at(9.0), sated)
    assert scores[0] == pytest.approx(scores[1], abs=1e-9), "الوجبةُ لا تفيد شبعان (ترفعه فوق اتّزانه) فلا قيمةَ للكشف"
    off, _, _ = _toy_planner(explore=0.0)
    plain, _, _ = _toy_planner(explore=0.0)
    plain.reveal_factory = None
    assert np.array_equal(off._score(seqs, _sense_at(9.0), hungry), plain._score(seqs, _sense_at(9.0), hungry)), "explore = 0 ← الدرجات حرفاً"
    assert off._score(seqs, _sense_at(9.0), hungry)[0] == pytest.approx(off._score(seqs, _sense_at(9.0), hungry)[1])


def test_معاملُ_الكشف_يضرب_الحدّ_خطّياً_والعودةُ_إلى_المكان_لا_تُعيد_العدّ() -> None:
    hungry = np.array([-0.6, 0.0, 0.0, 0.0], dtype=np.float32)
    seqs = np.array([[1, 1, 1, 1], [1, 0, 1, 0]], dtype=np.int64)
    one, _, _ = _toy_planner(explore=1.0)
    two, _, _ = _toy_planner(explore=2.0)
    zero, _, _ = _toy_planner(explore=0.0)
    s0, s1, s2 = (p._score(seqs, _sense_at(9.0), hungry) for p in (zero, one, two))
    assert (s2 - s0) == pytest.approx(2 * (s1 - s0))
    assert (s1 - s0)[0] > (s1 - s0)[1], "الذهاب شرقاً أربع خطوات يكشف أكثر من الذهاب والإياب (الخانات نفسُها مرّتين)"


def test_العامل_يقرأ_قيمة_الوجبة_من_نموذجه_لا_من_رقمٍ_مكتوب() -> None:
    from zubair.brain.agent.agent import Agent
    from zubair.brain.agent.senses import Geometry
    from zubair.lab.bridge import drive_spec
    from zubair.lab.settings import load_phase2
    from zubair.world.settings import load_settings

    p2, st = load_phase2(), load_settings()
    agent = Agent(p2.agent, drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=2)
    assert agent._meal_gain() == pytest.approx(0.0, abs=0.05), "نموذجٌ لم يتعلّم شيئاً"
    # يتعلّم أن الأكلَ على طعامٍ يرفع انحرافَ الطاقة ٠٫٤٣٧٥
    from tests.test_agent_needs_head import _train
    rows = _taught_rows(agent)
    _train(agent.model, rows, 1200, 4)
    agent.steps = 40  # مضاعفُ ٢٠: يُجدَّد القياس
    assert agent._meal_gain() == pytest.approx(0.4375, abs=0.03)


def _taught_rows(agent):
    rng = np.random.default_rng(0)
    model = agent.model
    rows = []
    for _ in range(600):
        sense = np.zeros(SENSE_DIM, dtype=np.float32)
        sense[0:2] = rng.uniform(-0.8, 0.8, 2)
        on_food = rng.random() < 0.3
        sense[2] = 1.0 if on_food else 0.0
        sense[3:5] = sense[0:2]
        from zubair.brain.agent.senses import I_ON_FOOD

        sense[I_ON_FOOD] = 1.0 if on_food else 0.0
        dev = np.zeros(4, dtype=np.float32)
        dev[0] = rng.uniform(-0.9, 0.0)
        action = int(rng.integers(7))
        after = dev.copy()
        after[0] += -0.0025 - (0.005 if action < 4 else 0.0) + (0.4375 if action == 4 and on_food else 0.0)
        x = model.inputs(sense, dev, action)
        y, mask = model.target(sense, dev, sense, after)
        rows.append((x, y, mask, on_food, action, 0.0))
    return rows


def test_تخزينُ_المشتقّة_في_التخيّل_لا_يغيّر_قيمةً_واحدة() -> None:
    """الخطوةُ التالية تعيد استعمالَ المشتقّة (قبل الملء) التي حُسبت للخطوة السابقة: القيمُ حرفاً كما لو اشتُقّت من جديد."""
    from zubair.brain.agent.agent import Agent
    from zubair.brain.agent.senses import Geometry
    from zubair.lab.bridge import drive_spec
    from zubair.lab.settings import load_phase2
    from zubair.world.settings import load_settings

    p2, st = load_phase2(), load_settings()
    rng = np.random.default_rng(3)
    sense0 = np.zeros((6, SENSE_DIM), dtype=np.float32)
    sense0[:, 0:2] = rng.uniform(-0.6, 0.6, (6, 2))
    sense0[:, 2] = rng.random(6) < 0.5
    sense0[:, 3:5] = rng.uniform(-0.6, 0.6, (6, 2))
    dev0 = rng.uniform(-0.5, 0.2, (6, 4)).astype(np.float32)
    runs = []
    for cached in (True, False):
        agent = Agent(p2.agent, drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=9)
        agent.memory.observe(_frame((5, 5)))
        s, d = sense0.copy(), dev0.copy()
        out = []
        for k in range(5):
            if not cached:
                agent._imag_state = None
            s, d = agent._imagine(s, d, np.full(6, k % 4))
            np.clip(s, -2.5, 2.5, out=s)
            out.append((s.copy(), d.copy()))
        runs.append(out)
    for (a, b), (c, e) in zip(*runs, strict=True):
        assert np.array_equal(a, c) and np.array_equal(b, e)


def test_إزالاتُ_النسخة_٤_تُطفئ_مكوّناً_واحداً_فقط_ولا_تدخل_المتغيّرات_الافتراضية() -> None:
    from zubair.lab.phase2 import ABLATIONS, VARIANTS, variant_spec
    from zubair.lab.settings import load_phase2

    base = load_phase2().agent
    assert not set(ABLATIONS) & set(VARIANTS)
    gone = {
        "noexplore": lambda a: a.planner.explore == 0.0 and replace(a, planner=base.planner) == base,
        "nohead": lambda a: a.model.needs_head == "mlp" and replace(a, model=base.model) == base,
        "norelief": lambda a: a.model.relief_input is False and replace(a, model=base.model) == base,
        "noprospect": lambda a: a.memory.prospect is False and replace(a, memory=base.memory) == base,
        "noadapt": lambda a: a.model.head_fast == 1.0 and replace(a, model=base.model) == base,
        "nocensor": lambda a: a.model.head_censor == "all" and replace(a, model=base.model) == base,
    }
    assert set(gone) == set(ABLATIONS)
    for name, check in gone.items():
        assert check(variant_spec(base, name)), name
    # والخطّةُ الحاليّة تُشعل كلَّ مكوّنات النسخة ٤ ليكون لكلّ إزالةٍ أثر
    assert base.planner.explore > 0 and base.model.needs_head == "ridge" and base.model.relief_input and base.memory.prospect and base.memory.relax == "markov"
    assert base.model.head_fast < base.model.head_forget and base.model.head_censor == "side"


def test_وجبةٌ_معروفةٌ_قريبةٌ_تُقلّل_قيمةَ_الكشف_بقدر_أفقها() -> None:
    from zubair.brain.agent.senses import I_PROSPECT

    hungry = np.array([-0.6, 0.0, 0.0, 0.0], dtype=np.float32)
    seqs = np.array([[1, 1, 1, 1], [0, 0, 0, 0]], dtype=np.int64)
    planner, _, _ = _toy_planner(explore=1.0)
    free, near, off = _sense_at(9.0), _sense_at(9.0), _sense_at(9.0)
    near[I_PROSPECT] = 0.9
    zero, _, _ = _toy_planner(explore=0.0)
    base = zero._score(seqs, off, hungry)
    gain_free = planner._score(seqs, free, hungry) - base
    gain_near = planner._score(seqs, near, hungry) - base
    assert gain_free[0] > 0.05
    assert gain_near == pytest.approx(gain_free * (1.0 - 0.9**2)), "الوزنُ 1 − أفق²: أحسنُ طعامٍ معروفٍ يسدّ ٨١٪ من حاجة الكشف"
