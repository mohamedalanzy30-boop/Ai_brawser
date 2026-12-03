"""النسخة ٤ من تصميم المرحلة ٢: رأسُ الحاجات الخطّيّ في نموذج العالم (`brain/agent/needs_head.py`).

السببُ المقيس (ملاحظات التطوير): خطأُ الشبكة في تغيّر الطاقة ٠٫٠٠٦–٠٫٠٠٧ وهو بحجم الفرق بين المشي والوقوف، فيتنبّأ بـ«يأكل» بعيداً عن الطعام ربحاً ويختاره المخطِّط. والرأسُ انحدارٌ
خطّيٌّ مُنظَّم يتعلّم من كلّ انتقالٍ مرّة. هنا: يتعلّم بنيةً خطّيةً بدقّة، ولا ينفلت في اتجاهٍ لم يُثَر، وينسى بقدر معاملِه، ويدخل النموذجَ فيتنبّأ بالطاقة أدقَّ من الشبكة، ويُطفأ بخيارٍ (`mlp`).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from zubair.brain.agent.model import WorldModel
from zubair.brain.agent.needs_head import NeedsHead
from zubair.brain.agent.senses import I_ON_FOOD, PRIMARY_DIM, SENSE_DIM, Geometry
from zubair.lab.settings import load_phase2
from zubair.world.settings import load_settings

EAT, REST, NORTH = 4, 5, 0


def test_الرأس_يتعلّم_بنيةً_خطّيةً_بدقّة() -> None:
    rng = np.random.default_rng(0)
    w = rng.normal(size=(12, 3))
    head = NeedsHead(12, 3, forget=1.0, alpha=1e-6, every=1)
    for _ in range(300):
        x = rng.normal(size=12)
        head.update(x, x @ w + 0.25)
    x = rng.normal(size=(20, 12))
    assert np.abs(head.predict(x) - (x @ w + 0.25)).max() < 1e-3


def test_الاتجاهُ_الذي_لم_يُثَر_لا_ينفلت_والتنظيمُ_يُبقيه_صفراً() -> None:
    rng = np.random.default_rng(1)
    head = NeedsHead(6, 1, forget=0.99, alpha=0.1, every=1)
    for _ in range(3000):  # آخرُ ثلاثة مداخل صفرٌ دائماً: لا يُثار شيءٌ فيها
        x = np.concatenate((rng.normal(size=3), np.zeros(3)))
        head.update(x, np.array([x[0] - x[1]]))
    assert np.all(np.isfinite(head.w)) and np.abs(head.w[3:6]).max() < 1e-9
    probe = np.array([0.0, 0.0, 0.0, 5.0, 5.0, 5.0])
    assert abs(float(head.predict(probe)[0])) < 1e-3, "اتجاهٌ لم يُرَ قطّ لا يغيّر التنبّؤ"


def test_النسيانُ_الأُسّيّ_يُلحق_التغيّرَ_ويبقى_الجامدُ_جامداً() -> None:
    rng = np.random.default_rng(2)

    def feed(head: NeedsHead, gain: float, count: int) -> None:
        for _ in range(count):
            x = np.array([1.0, rng.normal()])
            head.update(x, np.array([gain * x[0]]))

    learner = NeedsHead(2, 1, forget=0.995, alpha=0.01, every=1)
    feed(learner, 0.4, 600)
    before = float(learner.predict(np.array([1.0, 0.0]))[0])
    assert before == pytest.approx(0.4, abs=0.01)
    feed(learner, 0.0, 300)  # «انكسرت القاعدة»: يبقى الدخلُ ويصير الأثرُ صفراً
    after = float(learner.predict(np.array([1.0, 0.0]))[0])
    assert after / before < 0.35, (before, after)
    stuck = NeedsHead(2, 1, forget=0.995, alpha=0.01, every=1)
    feed(stuck, 0.4, 600)
    frozen = float(stuck.predict(np.array([1.0, 0.0]))[0])
    assert frozen == pytest.approx(before, abs=0.01), "بلا تحديث لا يتغيّر شيء"


# ————— داخل نموذج العالم —————


def _model(**spec_over) -> WorldModel:
    p2, st = load_phase2(), load_settings()
    geo = Geometry(st.world.size, st.world.vision_day)
    return WorldModel(replace(p2.agent.model, **spec_over), geo, 4, 7, seed=3)


def _transitions(model: WorldModel, n: int, seed: int):
    """انتقالاتٌ بقانون الطاقة: ٠٫٠٠٢٥ ناقصاً ساكناً، ٠٫٠٠٧٥ متحرّكاً، ويرفعها الأكلُ على طعام ٠٫٤٣٧٥ (بالانحراف المطبَّع)."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        sense = np.zeros(SENSE_DIM, dtype=np.float32)
        sense[0:2] = rng.uniform(-0.8, 0.8, 2)
        on_food = rng.random() < 0.15
        sense[2] = 1.0 if on_food else 0.0
        sense[3:5] = sense[0:2]
        sense[I_ON_FOOD] = 1.0 if on_food else 0.0
        dev = np.zeros(4, dtype=np.float32)
        dev[0] = rng.uniform(-0.9, 0.2)
        action = int(rng.integers(7))
        d_energy = -0.0025 - (0.005 if action < 4 else 0.0) + (0.4375 if action == EAT and on_food else 0.0)
        after = dev.copy()
        after[0] += d_energy
        x = model.inputs(sense, dev, action)
        y, mask = model.target(sense, dev, sense, after)
        rows.append((x, y, mask, on_food, action, d_energy))
    return rows


def _train(model: WorldModel, rows, steps: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    for k in range(steps):
        i = int(k % len(rows))  # الانتقالُ الأحدث أولاً كما في الحلقة
        pick = np.concatenate(([i], rng.integers(0, len(rows), 3)))
        model.train(np.stack([rows[j][0] for j in pick]), np.stack([rows[j][1] for j in pick]), np.stack([rows[j][2] for j in pick]))


def test_النموذجُ_بالرأس_يتنبّأ_بالطاقة_أدقَّ_من_الشبكة_ويفرّق_أكلَ_الطعام_عن_أكل_الفراغ() -> None:
    train, test = _transitions(_model(), 1500, 1), _transitions(_model(), 400, 2)
    errors = {}
    for kind in ("ridge", "mlp"):
        model = _model(needs_head=kind)
        _train(model, train, 1500, 5)
        pred = np.stack([model.predict(r[0]) for r in test])[:, PRIMARY_DIM] / model.out_scale[PRIMARY_DIM]
        truth = np.array([r[5] for r in test])
        errors[kind] = float(np.sqrt(np.mean((pred - truth) ** 2)))
        if kind == "ridge":
            off = [i for i, r in enumerate(test) if r[4] == EAT and not r[3]]
            on = [i for i, r in enumerate(test) if r[4] == EAT and r[3]]
            assert np.abs(pred[off] - truth[off]).max() < 0.003, "يأكل بعيداً عن الطعام: لا ربحَ متوهَّماً"
            assert np.abs(pred[on] - 0.4350).max() < 0.01 and len(on) > 3
    assert errors["ridge"] < 0.004 and errors["ridge"] < 0.5 * errors["mlp"], errors


def test_الرأسُ_يُطفأ_بخيارٍ_ولا_يُدرَّب_خرجُ_الشبكة_للحاجات_معه() -> None:
    assert _model(needs_head="mlp").head is None and _model(needs_head="ridge").head is not None
    rows = _transitions(_model(), 60, 3)
    model = _model(needs_head="ridge")
    last = model.net.layers[-1]
    before = last.w.reshape(last.in_dim, last.out_dim)[:, PRIMARY_DIM:].copy(), last.b[PRIMARY_DIM:].copy()
    sens_before = last.w.reshape(last.in_dim, last.out_dim)[:, :PRIMARY_DIM].copy()
    _train(model, rows, 60, 1)
    after = last.w.reshape(last.in_dim, last.out_dim)[:, PRIMARY_DIM:], last.b[PRIMARY_DIM:]
    assert np.array_equal(before[0], after[0]) and np.array_equal(before[1], after[1]), "أعمدةُ الحاجات في الشبكة بلا تدريب"
    assert not np.array_equal(sens_before, last.w.reshape(last.in_dim, last.out_dim)[:, :PRIMARY_DIM]), "والحسُّ يتدرّب"


def test_fresh_False_لا_يحدّث_الرأس_والتجميدُ_يمنع_تعلّمَه() -> None:
    rows = _transitions(_model(), 20, 4)
    model = _model(needs_head="ridge")
    xs, ys, ms = (np.stack([r[k] for r in rows[:4]]) for k in (0, 1, 2))
    model.train(xs, ys, ms, fresh=False)
    assert model.head is not None and model.head.updates == 0
    model.train(xs, ys, ms)
    assert model.head.updates == 1, "الصفُّ الأول وحده — الانتقالُ الأحدث"


def test_الحاجاتُ_المتنبَّأ_بها_في_التخيّل_تأتي_من_الرأس() -> None:
    rows = _transitions(_model(), 800, 6)
    model = _model(needs_head="ridge")
    _train(model, rows, 800, 7)
    on_food = next(r for r in rows if r[3] and r[4] == EAT)
    sense = np.zeros(SENSE_DIM, dtype=np.float32)
    sense[2] = 1.0
    sense[I_ON_FOOD] = 1.0
    dev = np.zeros(4, dtype=np.float32)
    dev[0] = -0.5
    change = model.need_change(np.tile(sense, (2, 1)), np.tile(dev, (2, 1)), np.array([EAT, REST]))
    assert change[0, 0] - change[1, 0] == pytest.approx(0.4375, abs=0.02), "أثرُ الأكل على طعامٍ ناقصاً أثر الراحة"
    _, dev2 = model.step_batch(np.tile(sense, (2, 1)), np.tile(dev, (2, 1)), np.array([EAT, REST]))
    assert dev2[0, 0] - dev2[1, 0] == pytest.approx(0.4375, abs=0.02)
    assert on_food is not None


# ————— إشباعُ الجديد الجاري مدخلاً للنموذج (النسخة ٤) —————


def test_contexts_of_تطابق_context_of_صفّاً_صفّاً() -> None:
    from zubair.brain.agent.senses import (
        I_CREATURE,
        I_FOOD,
        I_FOOD_EVENT,
        I_HEARD,
        I_NEW,
        I_NIGHT,
        I_SCREEN_COUNT,
        context_of,
        contexts_of,
    )

    rng = np.random.default_rng(0)
    feats = np.zeros((300, SENSE_DIM), dtype=np.float32)
    for slot in (I_NIGHT, I_FOOD, I_NEW, I_CREATURE, I_FOOD_EVENT):
        feats[:, slot] = rng.random(300) < 0.5
    feats[:, I_SCREEN_COUNT] = rng.integers(0, 3, 300) / 4.0
    feats[:, I_HEARD : I_HEARD + 4] = (rng.random((300, 4)) < 0.2).astype(np.float32)
    assert [context_of(f) for f in feats] == contexts_of(feats).tolist()


def test_جدولُ_التقدّم_هو_signal_لكلّ_سياق_في_النمطين() -> None:
    from zubair.brain.agent.progress import ProgressTracker

    spec = load_phase2().agent.progress
    for mode in ("progress", "raw"):
        tracker = ProgressTracker(replace(spec, mode=mode, window=5), 64)
        rng = np.random.default_rng(1)
        for _ in range(400):
            ctx = int(rng.integers(0, 8))
            tracker.update(ctx, float(rng.random() * 0.1 * (1.0 - 0.5 * (ctx % 2))))
        table = tracker.table()
        assert table.shape == (64,) and np.allclose(table, [tracker.signal(c) for c in range(64)])
        assert table.max() > 0.0 and table.min() >= 0.0 and table.max() <= 1.0


def test_بإشباعٍ_جارٍ_يتنبّأ_الرأسُ_بتغيّر_الجديد_تماماً_وبلاه_يبقى_ضجيجاً() -> None:
    rng = np.random.default_rng(5)
    errors = {}
    for relief_input in (True, False):
        model = _model(needs_head="ridge", relief_input=relief_input)
        rows = []
        for _ in range(800):
            sense = np.zeros(SENSE_DIM, dtype=np.float32)
            sense[0:2] = rng.uniform(-0.8, 0.8, 2)
            dev = np.zeros(4, dtype=np.float32)
            dev[2] = rng.uniform(0.0, 0.9)
            relief = float(rng.choice([0.0, 0.0, 0.05, 0.2, 0.4]))
            after = dev.copy()
            after[2] += (0.002 - relief) / 0.8
            x = model.inputs(sense, dev, int(rng.integers(7)), relief)
            y, mask = model.target(sense, dev, sense, after)
            rows.append((x, y, mask, relief))
        _train(model, rows[:600], 600, 3)
        pred = np.stack([model.predict(r[0]) for r in rows[600:]])[:, PRIMARY_DIM + 2] / model.out_scale[PRIMARY_DIM + 2]
        truth = np.array([(0.002 - r[3]) / 0.8 for r in rows[600:]])
        errors[relief_input] = float(np.sqrt(np.mean((pred - truth) ** 2)))
    assert errors[True] < 0.002 and errors[False] > 10 * errors[True], errors


def test_العاملُ_يسأل_جدولَ_التقدّم_عن_إشباع_الحالة_المتخيَّلة_ويطابق_إشباعَ_act() -> None:
    from zubair.brain.agent.agent import Agent
    from zubair.brain.agent.senses import I_FOOD, I_NIGHT, context_of
    from zubair.lab.bridge import drive_spec

    p2, st = load_phase2(), load_settings()
    spec = replace(p2.agent, model=replace(p2.agent.model, relief_input=True))
    agent = Agent(spec, drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=1)
    sense = np.zeros((3, SENSE_DIM), dtype=np.float32)
    sense[1, I_FOOD] = 1.0
    sense[2, I_NIGHT] = 1.0
    for ctx, value in ((context_of(sense[0]), 0.1), (context_of(sense[1]), 0.6), (context_of(sense[2]), 0.0)):
        agent.progress._progress[ctx] = value
    relief = agent._relief_of(sense)
    assert relief == pytest.approx(agent.spec.progress.gain * np.array([0.1, 0.6, 0.0]))
    # وفي التخيّل: النموذجُ يتلقّى إشباعَ كلِّ حالةٍ متخيَّلة (ومع إطفاء الخيار لا يتلقّى شيئاً)
    seen = []
    original = agent.model.step_batch

    class _Spy:
        def __getattr__(self, name):
            return getattr(agent.model, name)

        def step_batch(self, s, d, a, r=None, base=None):
            seen.append(None if r is None else np.asarray(r).copy())
            return original(s, d, a, r, base)

    agent.model = _Spy()  # type: ignore[assignment]
    agent._imagine(sense, np.zeros((3, 4), dtype=np.float32), np.array([5, 5, 5]))
    assert seen and np.allclose(seen[0], relief)


def test_ملاحظةٌ_بلغت_فيها_الحاجةُ_أرضيتَها_لا_تُعلّم_الرأسَ_أن_الإشباعَ_لا_يُنقِص() -> None:
    """الإشباعُ الكبير على حاجةٍ في أرضيتها يقصّ التغيّر (الجسدُ يقصّ إلى الأرضية): لو عُلِّم الرأسُ منها لتعلّم أثراً أصغرَ من الحقيقيّ وأخطأ في كلّ ما سواها."""
    rng = np.random.default_rng(8)
    errors = {}
    for censor in (True, False):
        model = _model(needs_head="ridge", relief_input=True)
        rows = []
        for _ in range(900):
            sense = np.zeros(SENSE_DIM, dtype=np.float32)
            sense[0:2] = rng.uniform(-0.8, 0.8, 2)
            dev = np.zeros(4, dtype=np.float32)
            dev[2] = rng.choice([-0.25, rng.uniform(-0.25, 0.9)])  # كثيراً في الأرضية (٠٫٢٥− = مستوى صفر)
            relief = float(rng.choice([0.0, 0.1, 0.3]))
            intended = (0.002 - relief) / 0.8
            after = dev.copy()
            after[2] = max(-0.25, dev[2] + intended)  # قصٌّ إلى الأرضية
            x = model.inputs(sense, dev, int(rng.integers(7)), relief)
            y, mask = model.target(sense, dev, sense, after)
            rows.append((x, y, mask, after[2] <= -0.25 + 1e-6, intended, dev[2]))
        for k in range(700):
            i = k % 700
            cens = np.array([False, False, rows[i][3], False]) if censor else None
            model.train(rows[i][0][None, :], rows[i][1][None, :], rows[i][2][None, :], censored=cens)
        # يُقاس على ما لم يُقصّ: القانونُ الحقيقيّ (٠٫٠٠٢ − الإشباع) ÷ ٠٫٨
        clean = [r for r in rows[700:] if not r[3]]
        pred = np.array([model.predict(r[0])[PRIMARY_DIM + 2] / model.out_scale[PRIMARY_DIM + 2] for r in clean])
        errors[censor] = float(np.sqrt(np.mean((pred - np.array([r[4] for r in clean])) ** 2)))
    assert errors[True] < 0.003 and errors[False] > 3 * errors[True], errors


def test_المفاجأةُ_تقارن_تنبّؤاً_مقصوصاً_بالأرضية_كالجسد_لا_تنبّؤاً_أكبرَ_منها() -> None:
    from zubair.brain.agent.agent import Agent
    from zubair.lab.bridge import drive_spec
    from zubair.lab.run import raw_of
    from zubair.world.body import ACTIONS, Body
    from zubair.world.grid import World

    p2, st = load_phase2(), load_settings()
    agent = Agent(p2.agent, drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=3)
    world, body = World(st, 1), Body(st)
    body.levels["novelty"] = st.needs["novelty"].low  # في أرضيته
    raw = raw_of(world.observe(), st.world.size)
    agent.act(raw, body.snapshot(), explore=False)
    reports = []
    real = agent.model

    class _Spy:
        def __getattr__(self, name):
            return getattr(real, name)

        def predict(self, x):
            out = real.predict(x)
            out[PRIMARY_DIM + 2] -= 5.0 * real.out_scale[PRIMARY_DIM + 2]  # يتنبّأ بنزولٍ هائل في الحاجة للجديد وهي في أرضيتها
            return out

    agent.model = _Spy()  # type: ignore[assignment]
    sensed = world.step(ACTIONS[5])
    reward = body.live(sensed, relief=1.0)  # إشباعٌ كبير: يقصّه الجسدُ إلى الأرضية
    raw = raw_of(world.observe(), st.world.size)
    reports.append(agent.observe(raw, body.snapshot(), reward))
    assert body.levels["novelty"] == st.needs["novelty"].low
    assert reports[0].surprise < 5.0, "تنبّؤٌ بنزولٍ أكبر من الأرضية لا يُحسَب خطأً في المقصوص (كان سيعطي ≈ 25 × 900 ÷ 26)"


def _censored_flag(energy_shift: float, rule: str = "side", need: str = "energy") -> bool:
    """يُشغَّل `observe` مرّةً والطاقةُ في أرضيتها (أقصى عجز)، والنموذجُ يتنبّأ بتغيّرٍ مقداره `energy_shift` في انحراف الطاقة؛ ويُعاد: هل عُدّت ملاحظةُ الطاقة مقصوصةً (تُهمَل في الرأس)؟"""
    from zubair.brain.agent.agent import Agent
    from zubair.lab.bridge import drive_spec
    from zubair.lab.run import raw_of
    from zubair.world.body import ACTIONS, Body
    from zubair.world.grid import World

    p2, st = load_phase2(), load_settings()
    agent = Agent(replace(p2.agent, model=replace(p2.agent.model, head_censor=rule)), drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=3)
    world, body = World(st, 1), Body(st)
    index = list(st.needs).index(need)
    body.levels[need] = st.needs[need].low  # أرضيةُ الحاجة قبل الفعل وبعده (للطاقة: أقصى عجز؛ وللجديد: إفراطُ الإشباع)
    raw = raw_of(world.observe(), st.world.size)
    agent.act(raw, body.snapshot(), explore=False)
    seen = []
    real = agent.model

    class _Spy:
        def __getattr__(self, name):
            return getattr(real, name)

        def predict(self, x):
            out = real.predict(x)
            out[PRIMARY_DIM + index] = energy_shift * real.out_scale[PRIMARY_DIM + index]
            return out

        def train(self, *args, censored=None, **kwargs):
            seen.append(None if censored is None else np.asarray(censored).copy())
            return real.train(*args, censored=censored, **kwargs)

    agent.model = _Spy()  # type: ignore[assignment]
    world.step(ACTIONS[EAT])
    body.levels[need] = st.needs[need].low
    raw = raw_of(world.observe(), st.world.size)
    agent.observe(raw, body.snapshot(), 0.0)
    assert seen and seen[0] is not None
    return bool(seen[0][index])


def test_ملاحظةُ_الأكل_الذي_لا_يُغذّي_على_طاقةٍ_في_أرضيتها_تُعلّم_الرأسَ_لا_تُهمَل() -> None:
    """تنبّؤٌ بإشباعٍ كبير (+٠٫٤) ووقعت الطاقةُ في أرضيتها: ملاحظةٌ تدحض التوقّع فلا تُهمَل. وانجرافُ النزول المعتاد (−٠٫٠١) على أرضيتها متّسقٌ مع القصّ فيُهمَل (كما كان).
    كان الإهمالُ المطلق يوقف تعلّم الطاقة كلَّه بعد أن يبلغ الجائعُ أرضيتَه: قِيس أنّ أثرَ الأكل المتوقَّع بعد كسر الطعام يثبت عند ٠٫٣ ولا يهبط (نسبةُ ٠٫٦٣–١٫٠ لا ≤ ٠٫٥)."""
    assert _censored_flag(+0.4) is False
    assert _censored_flag(-0.01) is True
    assert _censored_flag(+0.4, "all") is True  # مفتاحُ الإطفاء: القاعدةُ القديمة تُهمل كلَّ مقصوص
    # والقاعدةُ على كلّ الحدود لا على أقصى العجز وحده: حصرُها فيه (وإهمالُ كلّ مقصوصٍ عند إفراط الإشباع) رفع النقصَ الشديد على ثلاثين ألف دورة من ٠٫٠٨٤/٠٫١١٣ إلى ٠٫١٤٧/٠٫١٨٧ (بذرتان) —
    # فتنبّؤُ الرأس عند الأرضية (إفراطُ إشباع الجديد) يستفيد من ملاحظاتٍ مقصوصةٍ دحضتْه كما يستفيد الجائع
    assert _censored_flag(+0.4, "side", "novelty") is False


def test_تفاؤلُ_المخطِّط_يخبو_بعدّ_النوافذ_وفي_التخيّل_وحده() -> None:
    from zubair.brain.agent.agent import Agent
    from zubair.brain.agent.progress import ProgressTracker
    from zubair.brain.agent.senses import I_NEW, context_of
    from zubair.lab.bridge import drive_spec

    p2, st = load_phase2(), load_settings()
    spec = replace(p2.agent.progress, optimism=0.5, window=5)
    tracker = ProgressTracker(spec, 64)
    assert tracker.optimistic_table() == pytest.approx(0.5 * np.ones(64))  # لا نافذةَ لأيّ سياق
    for _ in range(5 * 15):
        tracker.update(3, 0.05)  # ضجيجٌ ثابت: نوافذُه تكتمل بلا تقدّم
    table = tracker.optimistic_table()
    assert tracker.progress(3) == 0.0 and table[3] == pytest.approx(0.5 / np.sqrt(1 + 15))  # خمسَ عشرة نافذةً مكتملة
    assert table[4] == pytest.approx(0.5) and table[3] < table[4]
    assert ProgressTracker(replace(spec, optimism=0.0), 64).optimistic_table().max() == 0.0
    # العاملُ: ما يُشبَع به فعلاً (act) هو المقيس، وما يتخيّله المخطِّط (`_relief_of`) فوقه التفاؤل
    agent = Agent(replace(p2.agent, progress=replace(p2.agent.progress, optimism=0.5)), drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=1)
    sense = np.zeros((1, SENSE_DIM), dtype=np.float32)
    sense[0, I_NEW] = 1.0
    ctx = context_of(sense[0])
    agent.progress._progress[ctx] = 0.2
    calm, hungry = np.zeros((1, 4), dtype=np.float32), np.array([[-0.5, 0.0, 0.0, 0.0]], dtype=np.float32)
    assert agent._relief_of(sense)[0] == pytest.approx(agent.spec.progress.gain * 0.2)  # بلا `dev` (غير تخيّل) لا تفاؤل
    assert agent._relief_of(sense, calm)[0] == pytest.approx(agent.spec.progress.gain * min(1.0, 0.2 + 0.5))
    # الفضولُ ترف: عند انحراف أيّ حاجةٍ أخرى بـ`OPTIMISM_COMFORT` يتلاشى التفاؤلُ ويبقى المقيس وحدَه (والحاجةُ للجديد نفسُها لا تُطفئه)
    assert agent._relief_of(sense, hungry)[0] == pytest.approx(agent.spec.progress.gain * 0.2)
    novel = np.array([[0.0, 0.0, 0.9, 0.0]], dtype=np.float32)
    assert agent._relief_of(sense, novel)[0] == pytest.approx(agent.spec.progress.gain * min(1.0, 0.2 + 0.5))
    assert agent.progress.signal(ctx) == pytest.approx(0.2)


def test_النسيانُ_المتكيّف_يسرّع_تعلّم_القانون_الجديد_ولا_يعمل_قبل_الإحماء_ولا_يمسّ_الاستقرار() -> None:
    from zubair.brain.agent.needs_head import FAST_AFTER

    def run(fast: float) -> tuple[float, float]:
        rng = np.random.default_rng(3)
        head = NeedsHead(5, 1, forget=0.9995, alpha=0.1, every=5, fast=fast, detect=0.5)
        for _ in range(3000):  # قانونٌ ثابت: y = 20·x₀ (بحجم أثر الأكل مقيساً: ≈ ١٣ أمام خطأٍ عاديٍّ ≈ ٠٫٠٨)
            x = rng.uniform(-1, 1, 5)
            head.update(x, np.array([20.0 * x[0]]))
        stable = float(head.w[0, 0])
        for _ in range(150):  # ثم يتغيّر القانون: y = 0
            x = rng.uniform(-1, 1, 5)
            head.update(x, np.array([0.0]))
        head.solve()
        return stable, float(head.w[0, 0])

    (stable_slow, after_slow), (stable_fast, after_fast) = run(1.0), run(0.9)
    # في الاستقرار لا يُصيب النسيانُ المتكيّف شيئاً: الخطأُ دون العتبة فلا يُطلَق (التعلّمُ هو هو حرفاً)
    assert stable_fast == pytest.approx(stable_slow) and abs(stable_fast - 20.0) < 0.05
    # وبعد تغيّر القانون: النسيانُ البطيء يُبقي أغلبَ القديم (≈ ١٨)، والمتكيّف يتركه (< ٥)
    assert after_slow > 15 and after_fast < 5, (after_slow, after_fast)
    # وقبل الإحماء لا يعمل (أخطاءُ البدء لا تعني تغيّرَ القانون): النسيانُ هو البطيء
    head = NeedsHead(5, 1, forget=0.9995, alpha=0.1, every=5, fast=0.9, detect=0.5)
    assert FAST_AFTER > 50
    for _ in range(50):
        head.update(np.ones(5), np.array([10.0]))
    assert head.g[0][-1, -1] == pytest.approx(sum(0.9995**k for k in range(50)), rel=1e-6)


def test_خرجٌ_خطؤه_عادةٌ_كبيرةٌ_لا_يُعدّ_تغيّر_القانون_فلا_يُنسى_ماضيه() -> None:
    """حاجة التواصل دالّةٌ عتبيّة لا يمثّلها الانحدارُ الخطّي: خطؤها الكبير عادةٌ، فإن عُدّ تغيّراً هبط عددُ عيّناتها الفعّالة من ٢٠٠٠ إلى ١٠٠–٢٠٠ (قِيس على بذور التطوير) وضجّ تنبّؤُها
    وتخيّلُ العامل. الشرطُ: أكبرُ من العتبة **وأكبرُ بـ`DETECT_RATIO` مرّةً من متوسّط مربّع خطأ ذلك الخرج نفسِه**. وخرجٌ نظيفٌ يتغيّر قانونُه يُنسى ماضيه كما كان."""
    rng = np.random.default_rng(11)
    head = NeedsHead(5, 2, forget=0.9995, alpha=0.1, every=5, fast=0.9, detect=0.5)
    for _ in range(3000):
        x = rng.uniform(-1, 1, 5)
        head.update(x, np.array([2.0 * x[0], 3.0 * rng.standard_normal()]))  # الخرجُ ٠ نظيفٌ، والخرجُ ١ ضجيجٌ كبيرٌ دائم (أخطاؤه فوق العتبة دائماً)
    clean_before, noisy_before = head.g[0][-1, -1], head.g[1][-1, -1]
    assert clean_before > 1000 and noisy_before > 1000
    for _ in range(150):  # يتغيّر قانون الخرج ٠
        x = rng.uniform(-1, 1, 5)
        head.update(x, np.array([0.0, 3.0 * rng.standard_normal()]))
    assert head.g[0][-1, -1] < 0.4 * clean_before, "الخرجُ النظيفُ نسي ماضيَه عند تغيّر القانون"
    assert head.g[1][-1, -1] > 0.8 * noisy_before, "الخرجُ الضاجُّ نسي ماضيَه بلا تغيّرٍ في قانونه"
