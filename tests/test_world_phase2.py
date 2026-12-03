"""المرحلة ٢ من «من الحاجة إلى الكلام» (2026-10-25): عاملُ العالم — نموذجُ عالم وقيمةٌ بـTD ومخطِّطٌ وتقدّمُ تعلّم، وتجاربُه ٢–١ و٢–٢ و٢–٣ والبوّابة.

ثلاثةُ أجزاء:
 ١) **وحداتٌ سريعة** (بلا تشغيلٍ مسجَّل): أشكالُ المصفوفات، والاستدلالُ الدفعيّ يطابق `Mlp`، وTD يحرّك القيمةَ في الاتجاه الصحيح على سلسلة، والمخطِّطُ يختار فعلَ
    بلوغ الطعام على شبكةٍ لعبة، وتقدّمُ التعلّم ≈ ٠ على الضجيج الخالص وموجبٌ على نمطٍ يُتعلَّم، ومحاولةُ الوصول تعطي ١٫٠ لماشٍ كامل.
 ٢) **حرّاسُ البنية**: `brain/agent` لا يستورد العالمَ، ولا يستورده شيءٌ في `brain/` خارجه ولا في `web/`، والعالمُ لا يستورد العاملَ ولا المختبر، وسقفُ ٥٠ ألف معاملٍ
    لكلّ شبكة، والمرحلةُ ١ كما هي (الخطاف `relief=None` يعيد حسابها حرفاً).
 ٣) **قراءةُ تقرير التشغيل المسجَّل** `docs/world/phase2-report-*.json` (٢–١ و٢–٢ و٢–٣ والبوّابة): تُتخطّى ما دام التقريرُ غير موجود، وتقرأ الأحكامَ كما كُتبت
    بعتباتها المثبَّتة في الخطّة — فلا يتغيّر حكمٌ بصمت.

عتباتُ الخطّة في `zubair/lab/phase2.py:THRESHOLDS` ولا تُغيَّر بعد رؤية النتائج.
"""

from __future__ import annotations

import ast
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.agent.agent import Agent
from zubair.brain.agent.model import WorldModel
from zubair.brain.agent.nets import forward_batch
from zubair.brain.agent.planner import Planner
from zubair.brain.agent.progress import ProgressTracker
from zubair.brain.agent.senses import (
    BASE_DIM,
    I_FOOD,
    I_FOOD_OFF,
    I_ON_FOOD,
    PRIMARY_DIM,
    SENSE_DIM,
    Geometry,
    context_of,
    featurize,
)
from zubair.brain.agent.spec import DriveSpec, PlannerSpec, ValueSpec
from zubair.brain.agent.value import ValueNet
from zubair.brain.core.net import Mlp
from zubair.brain.core.tensor import Rng
from zubair.lab.bridge import drive_spec, raw_of
from zubair.lab.phase2 import THRESHOLDS, near_screen_mask, world_settings
from zubair.lab.run import reach_attempts, run_agent
from zubair.lab.settings import load_phase2
from zubair.world.body import ACTIONS, REST, SIGNAL, Body, Sensed
from zubair.world.grid import World
from zubair.world.settings import load_settings

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "zubair"
REPORTS = sorted((ROOT / "docs" / "world").glob("phase2-report-*.json"))


# ————— ١) وحداتٌ سريعة —————


def test_الاستدلالُ_الدفعيّ_يطابق_Mlp_المشروع_صفّاً_صفّاً() -> None:
    net = Mlp([12, 9, 7, 5], ["tanh", "relu", "none"], Rng(5))
    x = np.random.default_rng(1).normal(size=(6, 12)).astype(np.float32)
    batch = forward_batch(net, x)
    rows = np.stack([net.forward(x[i]).copy() for i in range(len(x))])
    assert np.allclose(batch, rows, atol=1e-5)


def test_أشكالُ_نموذج_العالم_ومفاجأتُه_ومقنّعُ_الإحداثيّات() -> None:
    p2, st = load_phase2(), load_settings()
    geo = Geometry(st.world.size, st.world.vision_day)
    model = WorldModel(p2.agent.model, geo, 4, 7, seed=3)
    sense = np.zeros(SENSE_DIM, dtype=np.float32)
    dev = np.zeros(4, dtype=np.float32)
    assert model.inputs(sense, dev, 2).shape == (model.in_dim,)
    assert model.in_dim == (BASE_DIM + 4 + 1) * (1 + 7) + 7, "مدخلُ النموذج الحسُّ الأساسيّ (٢٩) وحاجاتُه وإشباعُ الجديد الجاري (النسخة ٤)؛ ميزاتُ الذاكرة للقيمة وحدها"
    nxt_sense, nxt_dev = model.step_batch(np.tile(sense, (5, 1)), np.tile(dev, (5, 1)), np.arange(5))
    assert nxt_sense.shape == (5, SENSE_DIM) and nxt_dev.shape == (5, 4)
    # طعامٌ لم يُرَ قبل الانتقال: إحداثياه خارج الهدف (لا يُعاقَب نموذجٌ على مكانٍ لم يكن يعرفه)
    after = sense.copy()
    after[I_FOOD] = 1.0
    after[I_FOOD + 1 : I_FOOD + 3] = 0.5
    y, mask = model.target(sense, dev, after, dev)
    assert mask[I_FOOD + 1] == 0 and mask[I_FOOD + 2] == 0 and mask[I_FOOD] == 1
    # وإن رُئي قبل وبعد دخلت إحداثياته
    seen = sense.copy()
    seen[I_FOOD] = 1.0
    y, mask = model.target(seen, dev, after, dev)
    assert mask[I_FOOD + 1] == 1 and y[I_FOOD + 1] == pytest.approx(0.5 * geo.cells_per_unit)
    assert model.error(np.zeros(model.out_dim, dtype=np.float32), y, mask) > 0


def test_نموذجُ_العالم_يتعلّم_قاعدةً_ثابتة_فتهبط_مفاجأتُه() -> None:
    """ما يُتعلَّم يهبط خطؤه: الموضعُ يتغيّر بثابتٍ لكلّ فعل."""
    p2, st = load_phase2(), load_settings()
    geo = Geometry(st.world.size, st.world.vision_day)
    model = WorldModel(replace(p2.agent.model, lr=0.003), geo, 4, 7, seed=4)
    rng = np.random.default_rng(0)
    rows = []
    for _ in range(400):
        sense = np.zeros(SENSE_DIM, dtype=np.float32)
        sense[0:2] = rng.uniform(-0.8, 0.8, 2)
        a = int(rng.integers(7))
        after = sense.copy()
        if a == 2:
            after[0] += 1.0 / geo.cells_per_unit
        rows.append((model.inputs(sense, np.zeros(4, dtype=np.float32), a), *model.target(sense, np.zeros(4, dtype=np.float32), after, np.zeros(4, dtype=np.float32))))
    xs, ys, ms = (np.stack(c) for c in zip(*rows, strict=True))
    before = float(np.mean([model.error(model.predict(xs[i]), ys[i], ms[i]) for i in range(len(xs))]))
    for _ in range(300):
        pick = rng.integers(0, len(xs), 8)
        model.train(xs[pick], ys[pick], ms[pick])
    after_err = float(np.mean([model.error(model.predict(xs[i]), ys[i], ms[i]) for i in range(len(xs))]))
    assert after_err < 0.25 * before, (before, after_err)


def _chain_spec(**kw) -> ValueSpec:
    base = {"hidden": (16,), "lr": 0.05, "gamma": 0.9, "target_sync": 0, "optimizer": "plain", "imagine": 0}
    return ValueSpec(**{**base, **kw})


def test_TD_يحرّك_القيمةَ_في_الاتجاه_الصحيح_على_سلسلة() -> None:
    """ست حالات؛ ٠..٤ سلسلةٌ والخامسة نهايةٌ تدور على نفسها بلا مكافأة، والمكافأةُ ١ عند الانتقال من ٤ إليها. فتزيد القيمةُ نحو النهاية: V(k) → γ^(4−k)."""
    n = 6
    states = np.eye(n, dtype=np.float32)
    nxt = np.vstack([states[1:], states[-1:]])
    reward = np.zeros(n, dtype=np.float32)
    reward[4] = 1.0
    net = ValueNet(_chain_spec(), n, seed=2)
    start = [net.value(states[k]) for k in range(n)]
    for _ in range(4000):
        net.td_update(states, reward, nxt)
    got = [net.value(states[k]) for k in range(n)]
    assert all(got[k] < got[k + 1] for k in range(4)), got
    assert max(abs(got[k] - 0.9 ** (4 - k)) for k in range(5)) < 0.08, got
    assert abs(got[4] - start[4]) > 0.5, "القيمةُ تحرّكت فعلاً"


def test_التخيّل_يمرّر_قيمةَ_الطعام_إلى_ما_قبله_بنموذجٍ_معروف() -> None:
    """التحديثُ المتخيَّل: V(قبل) ← r̂ + γ·max V(بعد) بنموذجٍ لعبة — ترتفع قيمةُ الأقرب إلى الطعام."""
    drive = DriveSpec(*(np.array([v], dtype=np.float64) for v in (0.0, 1.0, 1.0, -1.0, 1.0)))
    cells = 4

    def step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        pos = sense[:, 0].copy()
        pos = np.clip(pos + np.where(actions == 2, 1, np.where(actions == 3, -1, 0)), 0, cells)
        eat = (actions == 4) & (pos == cells)
        return pos[:, None].astype(np.float32), (dev + 0.5 * eat[:, None]).astype(np.float32)

    # الحاجةُ -0.5 (جائع) والطعام عند الخلية ٤؛ الحالةُ: (موضع، انحراف)
    net = ValueNet(_chain_spec(imagine=8, hidden=(24,), lr=0.02, gamma=0.9), 2, seed=3)
    states = np.array([[k / cells, -0.5] for k in range(cells + 1)], dtype=np.float32)
    states[:, 0] *= cells  # الموضعُ نفسُه في الدخل والنموذج
    for _ in range(4000):
        net.imagine_update(states, 1, step, drive, 7)
    values = [net.value(states[k]) for k in range(cells + 1)]
    assert all(values[k] <= values[k + 1] + 1e-3 for k in range(cells)), values
    assert values[-1] > values[0] + 0.05, values


def _line_world(food: int, start: int, cells: int = 8):
    drive = DriveSpec(*(np.array([v], dtype=np.float64) for v in (0.0, 1.0, 1.0, -1.0, 1.0)))

    unit = 1.0 / cells  # الموضعُ في [٠، ١] فلا يقصّه المخطِّطُ (مدى الحسّ المتخيَّل ±١٫٥)

    def step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        pos = np.clip(sense[:, 0] + unit * np.where(actions == 2, 1, np.where(actions == 3, -1, 0)), 0, 1)
        eat = (actions == 4) & (np.abs(pos - food * unit) < 1e-6)
        return pos[:, None].astype(np.float32), (dev + 0.5 * eat[:, None]).astype(np.float32)

    return drive, step


def test_المخطِّطُ_يختار_فعلَ_الوصول_إلى_الطعام_على_خطٍّ() -> None:
    drive, step = _line_world(food=3, start=0)
    spec = PlannerSpec(sequences=64, horizon=6, epsilon=0.0, epsilon_start=0.0, epsilon_decay=0, warm=0, mutate=0.0)
    planner = Planner(spec, 0.95, drive, step, lambda s, d: np.zeros(len(s)), 7, seed=1)
    sense, dev = np.array([0.0], dtype=np.float32), np.array([-0.5], dtype=np.float32)
    # تسلسلٌ يبلغ الطعام ويأكل (شرق ×٣ ثم يأكل) مقابل أمثاله العشوائية
    good = np.array([[2, 2, 2, 4, 5, 5]])
    seqs = np.vstack([good, np.random.default_rng(0).integers(0, 7, size=(31, 6))])
    assert planner.plan(sense, dev, sequences=seqs) == 2
    # ومع قيمةٍ تُرجّح الأقرب إلى الطعام (كالتي يتعلّمها TD) يبدأ الأفضلُ المرميّ عشوائياً بالشرق في الغالب
    guided = Planner(spec, 0.95, drive, step, lambda s, d: 0.5 - 2.0 * np.abs(s[:, 0] - 3 / 8), 7, seed=1)
    picks = [guided.plan(sense, dev) for _ in range(9)]
    assert max(set(picks), key=picks.count) == 2 and picks.count(2) >= 4, picks


def test_المخطِّطُ_لا_يتحرّك_حين_لا_طعامَ_في_مداه() -> None:
    """حاجةٌ في اتّزانها والطعامُ بعيد: لا مكافأةَ متخيَّلة، فلا يُرجَّح فعلٌ على آخر بغير الكلفة."""
    drive, step = _line_world(food=8, start=0)
    spec = PlannerSpec(sequences=32, horizon=4, epsilon=0.0, epsilon_start=0.0, epsilon_decay=0, warm=0, mutate=0.0)
    planner = Planner(spec, 0.95, drive, step, lambda s, d: np.zeros(len(s)), 7, seed=1)
    planner.plan(np.array([0.0], dtype=np.float32), np.array([0.0], dtype=np.float32))
    assert planner.last_scores is not None and float(planner.last_scores.max()) <= 1e-9


def test_تقدّمُ_التعلّم_صفرٌ_تقريباً_على_الضجيج_وموجبٌ_على_ما_يُتعلَّم() -> None:
    p2 = load_phase2()
    spec = p2.agent.progress
    rng = np.random.default_rng(0)
    noise = ProgressTracker(spec, 4)
    learn = ProgressTracker(spec, 4)
    significant_noise = 0
    windows = 0
    for _ in range(400):
        for _ in range(spec.window):
            noise.update(0, float(rng.uniform(0.0, 0.2)))
        windows += 1
        significant_noise += noise.progress(0) > 0
    assert significant_noise / windows < 0.05, significant_noise / windows
    # نمطٌ يُتعلَّم: الخطأُ يهبط من ٠٫٢ إلى ٠٫٠٥ على أربع نوافذ
    for level in (0.2, 0.14, 0.09, 0.05):
        for _ in range(spec.window):
            learn.update(1, level + float(rng.normal(0, 0.005)))
    assert learn.progress(1) > 0.2, learn.progress(1)
    # والمفاجأةُ الخام تُشبَع بما لا يُتعلَّم أبداً (الضجيجُ العالي)
    raw = ProgressTracker(replace(spec, mode="raw"), 4)
    for _ in range(spec.window * 2):
        raw.update(2, spec.raw_ref * 3)
    assert raw.signal(2) == 1.0 and noise.signal(0) < 0.05


def test_متّجهُ_الحسّ_إحداثيّاتٌ_مطلقة_والمشتقّةُ_تتبع_الأوّلية() -> None:
    st = load_settings()
    world = World(st, seed=2)
    world.food = {(world.agent[0] + 2, world.agent[1])}
    geo = Geometry(st.world.size, st.world.vision_day)
    f = featurize(raw_of(world.observe(), st.world.size), geo)
    assert f.shape == (SENSE_DIM,) and f[I_FOOD] == 1.0
    assert f[I_FOOD_OFF] * st.world.vision_day == pytest.approx(2.0, abs=1e-4) and f[I_ON_FOOD] == 0.0
    world.agent = next(iter(world.food))
    f2 = featurize(raw_of(world.observe(), st.world.size), geo)
    assert f2[I_ON_FOOD] == 1.0
    assert 0 <= context_of(f2) < 64 and PRIMARY_DIM == 22


def test_الخطّافُ_relief_يعيد_حساب_المرحلة_١_حرفاً_إن_لم_يُعطَ() -> None:
    st = load_settings()
    sensed = Sensed(REST, False, False, 2.0, 9)
    a, b, c = Body(st), Body(st), Body(st)
    ra, rb = a.live(sensed), b.live(sensed, relief=None)
    assert a.levels == b.levels and ra == rb
    c.live(sensed, relief=0.01)
    assert c.levels["novelty"] == pytest.approx(st.needs["novelty"].setpoint + st.body.novelty_rise - 0.01)


def test_محاولةُ_الوصول_تعطي_١_لماشٍ_كامل_وتفشل_للعشوائي() -> None:
    """يُختبَر مقياسُ ٢–١ نفسُه: ماشٍ يرى الطعامَ فيمشي إليه نسبتُه ١٫٠، وعشوائيٌّ نسبتُه لا تنتهي."""
    st = load_settings()

    class Walker:
        relief = 0.0

        def reset_plan(self) -> None:  # للواجهة
            pass

        def act(self, raw, levels, *, explore=True) -> int:
            side = raw.vision.shape[0] // 2
            cells = np.argwhere(raw.vision[:, :, 0] > 0) - side
            near = min(cells, key=lambda o: abs(o[0]) + abs(o[1]))
            if abs(near[0]) >= abs(near[1]) and near[0] != 0:
                return 2 if near[0] > 0 else 3
            return 1 if near[1] > 0 else 0

    results = reach_attempts(Walker(), st, seed=7, attempts=30, hungry_energy=0.45)  # type: ignore[arg-type]
    assert all(r.reached for r in results)
    assert float(np.median([r.ratio for r in results])) == pytest.approx(1.0) and max(r.ratio for r in results) <= 1.5
    assert all(5 <= r.manhattan <= 6 for r in results)

    class Idler(Walker):
        def act(self, raw, levels, *, explore=True) -> int:
            return ACTIONS.index(SIGNAL)

    idle = reach_attempts(Idler(), st, seed=7, attempts=10, hungry_energy=0.45)  # type: ignore[arg-type]
    assert not any(r.reached for r in idle)


def test_قربُ_الشاشة_بتشيبيشيف_وبخليتين() -> None:
    st = load_settings()
    ox, oy = st.world.screen_origin
    pos = np.array([[ox, oy], [ox - 2, oy], [ox - 3, oy], [ox + 3, oy + 3], [ox + 4, oy + 3], [0, 0]])
    assert near_screen_mask(pos, st, 2).tolist() == [True, True, False, True, False, False]


def test_البذرةُ_نفسُها_تعيد_تشغيلَ_العامل_نفسَه() -> None:
    p2 = load_phase2()
    st = world_settings(load_settings(), p2)
    a = run_agent("a", p2.agent, st, seed=11, steps=250)
    b = run_agent("a", p2.agent, st, seed=11, steps=250)
    assert np.array_equal(a.actions, b.actions) and np.array_equal(a.levels, b.levels)
    assert np.allclose(a.surprise, b.surprise)


def test_نموذجُ_العالم_المجمَّد_لا_تتغيّر_أوزانُه_والمتعلّم_تتغيّر() -> None:
    p2 = load_phase2()
    st = load_settings()
    world = World(st, 3)
    body = Body(st)
    geo = Geometry(st.world.size, st.world.vision_day)
    for learn_model in (False, True):
        agent = Agent(replace(p2.agent, planner=replace(p2.agent.planner, epsilon_start=1.0)), drive_spec(st), geo, seed=5)
        before = agent.model.net.layers[0].w.copy()
        raw = raw_of(world.observe(), st.world.size)
        for _ in range(60):
            action = agent.act(raw, body.snapshot())
            reward = body.live(world.step(ACTIONS[action]), relief=agent.relief)
            raw = raw_of(world.observe(), st.world.size)
            agent.observe(raw, body.snapshot(), reward, learn_model=learn_model)
        changed = not np.array_equal(before, agent.model.net.layers[0].w)
        assert changed == learn_model


def test_الكسرُ_يُبقي_الطعامَ_يؤكَل_ولا_يغذّي_الجسدَ() -> None:
    """بعد الدورة T لا ترتفع الطاقةُ بالأكل ولو أُكل الطعامُ فعلاً (العالمُ كما هو، والجسدُ لا يستفيد)."""
    p2 = load_phase2()
    st = load_settings()
    sensed = Sensed("يأكل", True, False, 2.0, 9)
    fed, starved = Body(st), Body(st)
    fed.levels["energy"] = starved.levels["energy"] = 0.3
    fed.live(sensed)
    starved.live(replace(sensed, ate=False))
    assert fed.levels["energy"] > 0.3 + 0.3 and starved.levels["energy"] < 0.3
    assert p2.raw["experiment"]["break_at"] > p2.raw["experiment"]["window"]


# ————— ٢) حرّاسُ البنية —————


def _imports(folder: Path) -> dict[Path, set[str]]:
    found: dict[Path, set[str]] = {}
    for path in folder.rglob("*.py"):
        names: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                names.add(("." * node.level) + node.module)
                names.update(("." * node.level) + node.module + "." + a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.update(("." * node.level) + a.name for a in node.names)
            elif isinstance(node, ast.Import):
                names.update(a.name for a in node.names)
        found[path] = names
    return found


def test_العاملُ_لا_يستورد_العالمَ_ولا_المختبرَ() -> None:
    bad = {
        str(p.relative_to(PKG)): sorted(n for n in names if "world" in n or "lab" in n.split("."))
        for p, names in _imports(PKG / "brain" / "agent").items()
    }
    assert not {k: v for k, v in bad.items() if v}, bad


def test_لا_يستورد_العاملَ_شيءٌ_في_الدماغ_خارجه_ولا_في_الواجهة() -> None:
    offenders = []
    for folder in (PKG / "brain", PKG / "web"):
        for path, names in _imports(folder).items():
            if path.is_relative_to(PKG / "brain" / "agent"):
                continue
            if any(n.endswith("agent") or ".agent." in n or n.startswith("zubair.brain.agent") for n in names):
                offenders.append(str(path.relative_to(PKG)))
    assert not offenders, offenders


def test_العالمُ_لا_يستورد_العاملَ_ولا_المختبرَ_ولا_الدماغ() -> None:
    bad = {
        str(p.relative_to(PKG)): sorted(n for n in names if "agent" in n or "lab" in n.split(".") or "brain" in n)
        for p, names in _imports(PKG / "world").items()
    }
    assert not {k: v for k, v in bad.items() if v}, bad


def test_كلُّ_شبكةٍ_جديدة_دون_خمسين_ألف_معامل() -> None:
    p2 = load_phase2()
    st = load_settings()
    agent = Agent(p2.agent, drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=1)
    sizes = {"نموذج العالم": agent.model.net.parameters(), "القيمة": agent.value.net.parameters()}
    assert all(n <= 50_000 for n in sizes.values()), sizes


def test_أرقامُ_الخطّة_الثابتة_كما_كُتبت() -> None:
    p2 = load_phase2()
    a = p2.agent
    assert (a.planner.sequences, a.planner.horizon, a.value.gamma, a.progress.window) == (32, 8, 0.95, 50)
    e = p2.raw["experiment"]
    assert e["attempts"] == 200 and e["window"] == 200 and e["eat_after"] == [500, 1000] and e["near_screen"] == 2
    assert THRESHOLDS["2-1.reach_ratio_max"] == 1.5 and THRESHOLDS["gate.severe_max"] == 0.10
    assert THRESHOLDS["2-2.surprise_ratio_min"] == 3.0 and THRESHOLDS["2-3.raw_over_ours_min"] == 2.0


def test_إعداداتُ_العالم_للمرحلة_٢_هي_المرحلة_١_إلا_ما_كُتب_سببُه() -> None:
    p2 = load_phase2()
    base = load_settings()
    over = p2.raw.get("world_overrides", {})
    changed = world_settings(base, p2)
    assert all(getattr(changed.body, k) == v for k, v in over.items())
    assert replace(changed, body=base.body) == base, "ما عدا الجسد لا يتغيّر شيء"
    assert {k for k in over} <= {"novelty_rise"}, "تغييرٌ وحيد مسموح، وسببُه في وثيقة التصميم"


# ————— ٣) قراءةُ تقرير التشغيل المسجَّل —————


REGISTERED_FAIL = pytest.mark.xfail(
    strict=True,
    reason="سقط في التشغيل المسجَّل 2026-10-29 (docs/world/phase2-report-2026-10-29.json) ومسجَّلٌ كما هو — "
    "العتبةُ لم تُغيَّر، وإن صار يمرّ سقط الاختبار فلا يتغيّر الحكمُ بصمت",
)


@pytest.fixture(scope="module")
def report() -> dict:
    if not REPORTS:
        pytest.skip("لم يُشغَّل التشغيلُ المسجَّل للمرحلة ٢ بعد (docs/world/phase2-report-*.json)")
    return json.loads(REPORTS[-1].read_text(encoding="utf-8"))


def _verdicts(report: dict, test: str) -> list[dict]:
    found = [v for v in report["verdicts"] if v["test"] == test]
    assert found, f"لا حكمَ للاختبار {test}"
    return found


def test_التقريرُ_على_البذور_المسجَّلة_٠_إلى_٤(report: dict) -> None:
    assert report["seeds"] == [0, 1, 2, 3, 4]
    assert report["thresholds"] == THRESHOLDS, "العتباتُ في التقرير هي عتبات الخطّة"


@REGISTERED_FAIL
def test_٢_١_يبلغ_الطعام_من_٥_خانات_في_ضعف_ونصف_المسافة(report: dict) -> None:
    reach = _verdicts(report, "2-1")[0]
    assert reach["passed"], reach["detail"]


def test_٢_١_الوقتُ_في_نطاق_الراحة_أعلى_من_العشوائي_ومن_خطوةٍ_واحدة(report: dict) -> None:
    comfort = _verdicts(report, "2-1")[1:]
    assert len(comfort) == 2 and all(v["passed"] for v in comfort), comfort


@REGISTERED_FAIL
def test_٢_٢_كسرُ_القاعدة_يرفع_المفاجأة_ويُنزل_الأكل(report: dict) -> None:
    broken = _verdicts(report, "2-2")[:2]
    assert all(v["passed"] for v in broken), broken


@REGISTERED_FAIL
def test_٢_٢_النموذجُ_المجمَّد_لا_يهبط_أكلُه_بقدر_المتعلِّم(report: dict) -> None:
    ablation = _verdicts(report, "abl:2-2")[0]
    assert ablation["passed"], ablation


@REGISTERED_FAIL
def test_٢_٣_الملل_من_التشويش(report: dict) -> None:
    boredom = _verdicts(report, "2-3")
    assert len(boredom) == 2 and all(v["passed"] for v in boredom), boredom


@REGISTERED_FAIL
def test_البوّابة_النقصُ_الشديد_دون_عشرة_بالمئة(report: dict) -> None:
    gate = _verdicts(report, "gate")[0]
    assert gate["passed"], gate["detail"]
