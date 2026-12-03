"""المرحلة ٢: التعريفاتُ الثانية للحكم (أُقرّت 2026-10-29، قسم «المرحلة ٢ — الحكمُ بالتعريفات الثانية» في الخطّة) — الحكمُ والمجسّاتُ والتجربةُ المضبوطة.

ثلاثةُ أجزاء:
 ١) **العتبات**: كما أُقرّت، ولم يُمَسّ شيءٌ من العتبات الأولى؛ وأرقامُ البروتوكول في `[judge2]`.
 ٢) **الحكم** على مصفوفاتٍ مصطنعة: البوّابةُ بشرطين وبذرةً بذرة، وتعلّمُ الكسر (مع شاهدَيه السالبَين: النموذجُ المجمَّد نسبتُه ١، ومجسٌّ قليل)، والتجربةُ المضبوطة بشاهدها السالب
    (عاملٌ بديلٌ يمشي إلى الشاشة دائماً لا يهبط وقتُه عندها).
 ٣) **التجربة المضبوطة نفسُها**: وضعُ العامل على بُعد ٤ من مركز الشاشة ومن شيءٍ جديد، وتثبيتُ الحاجات، وبدءُ الجديد عند حدّ النقص الشديد، وε = ٠، ولا طعامَ ولا كائن —
    ومسارُ `work` و`report_of` على إعداداتٍ صغيرة يُخرجان الحكمين معاً.
"""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.agent.agent import Agent
from zubair.brain.agent.model import WorldModel
from zubair.brain.agent.senses import CH_NEW, I_ON_FOOD, PRIMARY_DIM, SENSE_DIM, Geometry
from zubair.lab import phase2 as P
from zubair.lab.bridge import drive_spec
from zubair.lab.run import BreakProbe, eat_effect, run_agent
from zubair.lab.settings import PHASE2_PATH, load_phase2
from zubair.lab.trials import (
    ABSENT,
    TrialWorld,
    boredom_trials,
    near_cells,
    screen_center,
    start_cells,
    thing_cells,
)
from zubair.world.body import ACTIONS, EAT, REST
from zubair.world.grid import World
from zubair.world.settings import NEEDS, load_settings

SEEDS = (100, 101, 102, 103, 104)


# ————— ١) العتبات —————


def test_عتباتُ_التعريفات_الثانية_كما_أُقرّت_والأولى_لم_تُمَسّ() -> None:
    assert P.THRESHOLDS_V2 == {
        "gate.last_half_max": 0.10, "gate.whole_max": 0.30, "2-2.effect_ratio_max": 0.5, "2-2.probe_min": 20,
        "2-3.raw_over_ours_min": 2.0, "2-3.last_over_first_max": 0.5,
    }
    assert P.THRESHOLDS == {
        "2-1.reach_ratio_max": 1.5, "2-1.comfort_over_random_min": 0.25, "2-1.comfort_over_onestep_min": 0.10,
        "2-2.surprise_ratio_min": 3.0, "2-2.eat_ratio_max": 0.5, "2-3.last_over_first_max": 0.5, "2-3.raw_over_ours_min": 2.0, "gate.severe_max": 0.10,
    }


def test_أرقامُ_البروتوكول_في_القسم_judge2() -> None:
    j2 = load_phase2().raw["judge2"]
    assert (j2["probe_window"], j2["probe_states"], j2["effect_after"]) == (2000, 200, 1000), "نصُّ التعريف"
    assert (j2["trials"], j2["trial_length"], j2["trial_distance"], j2["compare_window"]) == (100, 40, 4, 20)


# ————— ٢) الحكم على مصفوفاتٍ مصطنعة —————


def _summary(variant: str, seed: int, **over) -> dict:
    """ملخّصٌ مصطنعٌ يكفي الحكمين: ما يقرؤه `judge` و`judge_v2` من تشغيلٍ."""
    out = {
        "variant": variant, "seed": seed, "severe": 0.2, "severe_last_half": 0.08, "comfort_all": 0.4, "near_screen_quarters": [0.1, 0.1, 0.1, 0.1],
        "reach": {"attempts": 10, "reached": 1.0, "median_ratio": 1.2, "mean_manhattan": 5.5},
        "break": {"surprise_ratio": 4.0, "eat_ratio": 2.0},
    }
    out.update(over)
    return out


def _runs(**per_variant) -> dict:
    return {v: {s: _summary(v, s, **(over(s) if callable(over) else over)) for s in SEEDS} for v, over in per_variant.items()}


PROTOCOL = {"effect_after": 1000, "compare_window": 20, "near_screen": 2}


def _by_name(verdicts: list, name: str):
    found = [v for v in verdicts if v.test == name]
    assert len(found) == 1, (name, [v.test for v in verdicts])
    return found[0]


def test_البوّابة_الثانية_شرطان_لكلّ_بذرة_وبذرةً_بذرة() -> None:
    good = _runs(plan={"severe": 0.25, "severe_last_half": 0.09})
    assert _by_name(P.judge_v2(good, SEEDS, PROTOCOL), "v2:gate").passed
    # النصفُ الأخير ٠٫١١ في بذرةٍ واحدة يُسقطها كلَّها (٥ من ٥ لا المتوسّط)
    last = _runs(plan=lambda s: {"severe": 0.2, "severe_last_half": 0.11 if s == 103 else 0.04})
    assert not _by_name(P.judge_v2(last, SEEDS, PROTOCOL), "v2:gate").passed
    # والتشغيلُ كلُّه ٠٫٣١ في بذرةٍ واحدة
    whole = _runs(plan=lambda s: {"severe": 0.31 if s == 100 else 0.1, "severe_last_half": 0.02})
    assert not _by_name(P.judge_v2(whole, SEEDS, PROTOCOL), "v2:gate").passed
    # على الحدّين تمام: ≤
    edge = _runs(plan={"severe": 0.30, "severe_last_half": 0.10})
    assert _by_name(P.judge_v2(edge, SEEDS, PROTOCOL), "v2:gate").passed


def test_الحكمُ_الثاني_يأخذ_٢_١_وبندَ_المفاجأة_من_الأول_نفسِه_ولا_يمسّ_الأول() -> None:
    runs = _runs(plan={}, random={"comfort_all": 0.0}, onestep={"comfort_all": 0.35}, **{"break": lambda s: {"break": {"surprise_ratio": 3.5, "eat_ratio": 2.0}}})
    first = P.judge(runs, SEEDS)
    second = P.judge_v2(runs, SEEDS, PROTOCOL)
    assert [v.passed for v in first if v.test == "2-1"] == [v.passed for v in second if v.test == "v2:2-1"]
    assert _by_name(second, "v2:2-2.surprise").passed == next(v for v in first if v.test == "2-2").passed
    assert not any("معدّلُ الأكل" in v.detail for v in second), "معدّلُ الأكل لا يدخل الحكمَ الثاني"
    assert all(v.test.startswith("v2:") for v in second)


def _probe(states: int = 60, first: float = 0.4, later: float = 0.1) -> dict:
    return {"probe": {"states": states, "effect_at_T": first, "effect_later": later, "ratio": later / first if first > 0 else None}}


def test_٢_٢_تعلّمُ_الكسر_ينجح_بنسبةٍ_دون_النصف_في_كلّ_بذرة() -> None:
    learn = lambda over: _by_name(P.judge_v2(_runs(plan={}, **{"break": over}), SEEDS, PROTOCOL), "v2:2-2.learn")  # noqa: E731
    assert learn(_probe(first=0.4, later=0.2)).passed, "٠٫٥ بالضبط ينجح (≤)"
    assert not learn(_probe(first=0.4, later=0.21)).passed
    # بذرةٌ واحدة تسقط الجميع
    assert not learn(lambda s: _probe(first=0.4, later=0.3 if s == 102 else 0.1)).passed


def test_٢_٢_تسقط_البذرةُ_إن_قلّ_المجسّ_أو_لم_يتعلّم_القاعدة_قبل_الكسر() -> None:
    learn = lambda over: _by_name(P.judge_v2(_runs(plan={}, **{"break": over}), SEEDS, PROTOCOL), "v2:2-2.learn")  # noqa: E731
    assert not learn(lambda s: _probe(states=19 if s == 100 else 80)).passed, "أقلُّ من ٢٠ حالة"
    assert learn(lambda s: _probe(states=20)).passed
    assert not learn(lambda s: _probe(first=0.0, later=0.0) if s == 101 else _probe()).passed, "الأثرُ عند T ليس موجباً فلا يُقاس نسيانُه"
    assert not learn(lambda s: _probe(first=-0.2, later=-0.4) if s == 104 else _probe()).passed


def test_٢_٢_الشاهدُ_السالب_النموذجُ_المجمَّد_نسبتُه_١_فيسقط_ويُطبع_للإعلام() -> None:
    frozen_like = {"break": lambda s: _probe(first=0.4, later=0.4), "frozen": lambda s: _probe(first=0.4, later=0.4)}
    verdicts = P.judge_v2(_runs(plan={}, **frozen_like), SEEDS, PROTOCOL)
    assert not _by_name(verdicts, "v2:2-2.learn").passed
    info = _by_name(verdicts, "v2:abl:2-2")
    assert info.passed and "1.000000" in info.detail


def _near(seed_values) -> dict:
    return {"trials": {"near_screen": list(seed_values), "near_object": [0.0] * len(seed_values), "relief": [0.0] * len(seed_values), "novelty_end": [0.5] * len(seed_values)}}


def test_٢_٣_الخامُ_ضعفا_نسختنا_وهبوطٌ_إلى_النصف_ينجحان() -> None:
    ours = _near([0.4] * 20 + [0.3] * 60 + [0.2] * 20)  # أوّل ٢٠: ٠٫٤ وآخر ٢٠: ٠٫٢ ← ٠٫٥ بالضبط
    raw = _near([0.9] * 100)
    verdicts = P.judge_v2(_runs(plan=ours, raw=raw), SEEDS, PROTOCOL)
    assert _by_name(verdicts, "v2:2-3.raw").passed and _by_name(verdicts, "v2:2-3.fall").passed
    # الخامُ أقلُّ من ضعفي نسختنا ← (أ) تسقط: نسختُنا ٠٫٣٠ والخامُ ٠٫٥٩
    weak = P.judge_v2(_runs(plan=ours, raw=_near([0.59] * 100)), SEEDS, PROTOCOL)
    assert not _by_name(weak, "v2:2-3.raw").passed


def test_٢_٣_تسقط_ب_إن_لم_يهبط_وقتُه_أو_كان_أوّلُ_عشرين_صفراً() -> None:
    flat = P.judge_v2(_runs(plan=_near([0.3] * 100), raw=_near([0.9] * 100)), SEEDS, PROTOCOL)
    assert not _by_name(flat, "v2:2-3.fall").passed
    zero_first = P.judge_v2(_runs(plan=_near([0.0] * 20 + [0.0] * 80), raw=_near([0.9] * 100)), SEEDS, PROTOCOL)
    assert not _by_name(zero_first, "v2:2-3.fall").passed, "لا شيءَ يهبط من الصفر"
    mixed = _runs(plan=lambda s: _near([0.4] * 20 + [0.9 if s == 101 else 0.1] * 80), raw=_near([0.9] * 100))
    assert not _by_name(P.judge_v2(mixed, SEEDS, PROTOCOL), "v2:2-3.fall").passed, "بذرةٌ واحدة تُسقط"


def test_الحكمُ_الثاني_يتخطّى_ما_لم_يُشغَّل_ولا_يكتب_شيئاً_لتشغيلٍ_ناقص() -> None:
    assert P.judge_v2({}, SEEDS, PROTOCOL) == []
    only_plan = P.judge_v2(_runs(plan={}), SEEDS, PROTOCOL)
    assert {v.test for v in only_plan} >= {"v2:gate"} and not any(v.test.startswith(("v2:2-2.learn", "v2:2-3")) for v in only_plan)


# ————— قياسُ أثر الأكل المتوقَّع في النموذج نفسِه —————


def _tiny_agent(seed: int = 1) -> Agent:
    p2, st = load_phase2(), load_settings()
    return Agent(p2.agent, drive_spec(st), Geometry(st.world.size, st.world.vision_day), seed=seed)


def _on_food_states(n: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """حالاتٌ مصطنعةٌ يقف فيها العاملُ على طعام (المؤشّرُ ١) جائعاً: الطاقةُ ناقصة، والباقي عند اتّزانه."""
    rng = np.random.default_rng(seed)
    feats = np.zeros((n, SENSE_DIM), dtype=np.float32)
    feats[:, 0:2] = rng.uniform(-0.8, 0.8, (n, 2))
    feats[:, 2] = 1.0  # طعامٌ يُرى
    feats[:, 3:5] = feats[:, 0:2]  # إحداثيُّه المطلق = موضعُه فإزاحتُه صفر
    feats[:, I_ON_FOOD] = 1.0
    devs = np.zeros((n, 4), dtype=np.float32)
    devs[:, 0] = rng.uniform(-0.9, -0.4, n)
    return feats, devs


def _train(agent: Agent, feats: np.ndarray, devs: np.ndarray, *, eat_gain: float, steps: int, seed: int) -> None:
    """يعلّم نموذجَ العالم أن «يأكل» على طعامٍ يرفع انحرافَ الطاقة بـ`eat_gain` (٠ = الأكلُ لا يُشبع)، وأن «يرتاح» لا يغيّر شيئاً."""
    rng = np.random.default_rng(seed)
    model = agent.model
    rows = []
    for i in range(len(feats)):
        for action, gain in ((ACTIONS.index(EAT), eat_gain), (ACTIONS.index(REST), 0.0)):
            after_dev = devs[i].copy()
            after_dev[0] += gain
            x = model.inputs(feats[i], devs[i], action)
            y, mask = model.target(feats[i], devs[i], feats[i], after_dev)
            rows.append((x, y, mask))
    xs, ys, ms = (np.stack(c) for c in zip(*rows, strict=True))
    for _ in range(steps):
        pick = rng.integers(0, len(xs), 16)
        model.train(xs[pick], ys[pick], ms[pick])


def test_أثرُ_الأكل_المتوقَّع_يُقاس_من_النموذج_ويهبط_حين_يتعلّم_أن_الأكل_لا_يُشبع() -> None:
    agent = _tiny_agent()
    feats, devs = _on_food_states(40)
    assert eat_effect(agent, feats, devs) == pytest.approx(0.0, abs=0.05), "نموذجٌ لم يتعلّم شيئاً"
    _train(agent, feats, devs, eat_gain=0.4375, steps=1500, seed=1)
    before = eat_effect(agent, feats, devs)
    assert before > 0.25, "تعلّم أن الأكلَ يرفع انحراف الطاقة"
    assert before == pytest.approx(eat_effect(agent, feats, devs)), "القياسُ لا يغيّر النموذج"
    _train(agent, feats, devs, eat_gain=0.0, steps=1500, seed=2)
    assert eat_effect(agent, feats, devs) / before < 0.5, "تعلّم الكسر"


def test_٢_٢_الشاهدُ_السالب_نموذجٌ_مجمَّد_من_T_أثرُه_لا_يتغيّر_حرفاً() -> None:
    p2, st = load_phase2(), world_settings_of()
    probe = BreakProbe(window=70, max_states=50, offsets=(0, 30))
    results = {}
    for freeze in (None, 40):
        run = run_agent("t", p2.agent, st, seed=100, steps=80, break_at=40, freeze_at=freeze, probe=probe)
        results[freeze] = run.probe
    frozen, learning = results[40], results[None]
    assert frozen is not None and learning is not None and frozen["states"] == learning["states"]
    assert frozen["effects"]["0"] == frozen["effects"]["30"], "المجمَّد: النموذجُ هو هو فأثرُه هو هو"
    assert learning["effects"]["0"] == frozen["effects"]["0"], "عند T النموذجان متطابقان (قبل أول تحديثٍ بعد الكسر)"
    assert learning["effects"]["30"] != learning["effects"]["0"], "ويتغيّر أثرُه بعد التعلّم"


def world_settings_of():
    return P.world_settings(load_settings(), load_phase2())


def test_المجسّ_يجمع_حالات_الوقوف_على_طعام_في_نافذته_وبسقفه() -> None:
    p2, st = load_phase2(), world_settings_of()
    capped = run_agent("t", p2.agent, st, seed=100, steps=140, break_at=100, probe=BreakProbe(window=100, max_states=3, offsets=(0,))).probe
    free = run_agent("t", p2.agent, st, seed=100, steps=140, break_at=100, probe=BreakProbe(window=100, max_states=500, offsets=(0,))).probe
    empty = run_agent("t", p2.agent, st, seed=100, steps=140, break_at=100, probe=BreakProbe(window=0, max_states=500, offsets=(0,))).probe
    assert capped is not None and free is not None and empty is not None
    assert free["states"] >= 3, "عاملٌ يستكشف ١٠٠ دورة يقف على طعامٍ مرّاتٍ"
    assert capped["states"] == 3, "السقفُ: آخرُ ٣ حالات"
    assert empty["states"] == 0 and empty["effects"]["0"] == 0.0, "نافذةٌ فارغة ← مجسٌّ فارغ"


# ————— ٣) التجربة المضبوطة —————


class _Recorder:
    """عاملٌ بديلٌ يسجّل ما يصله ويمشي بقاعدةٍ بسيطة: «toward» = "screen" يمشي نحو مركز الشاشة، "thing" نحو الشيء الجديد، "stay" يرتاح."""

    def __init__(self, toward: str, st) -> None:
        self.toward, self.st = toward, st
        self.relief = 0.0
        self.levels: list[tuple[float, ...]] = []
        self.explore: list[bool] = []
        self.starts: list[tuple[tuple[int, int], tuple[int, int] | None, bool, bool, bool]] = []
        self.acts = 0
        self.observed = 0
        self.rewards: list[float] = []
        self.resets = 0

    def reset_plan(self) -> None:
        self.resets += 1
        self._first = True

    def _thing(self, raw):
        side = raw.vision.shape[0]
        found = np.argwhere((raw.vision[:, :, CH_NEW] > 0) & (raw.known > 0))
        if found.size == 0:
            return None
        u, v = found[0]
        return raw.pos[0] + int(u) - side // 2, raw.pos[1] + int(v) - side // 2

    def act(self, raw, levels, *, explore: bool = True) -> int:
        self.acts += 1
        self.levels.append(tuple(levels))
        self.explore.append(explore)
        thing = self._thing(raw)
        if self._first:
            self._first = False
            food_seen = bool((raw.vision[:, :, 0] * raw.known).any())
            creature_seen = bool((raw.vision[:, :, 2] * raw.known).any())
            self.starts.append((raw.pos, thing, food_seen, creature_seen, bool(raw.heard.any())))
        if self.toward == "stay":
            return ACTIONS.index(REST)
        if self.toward == "screen":
            cx, cy = screen_center(self.st)
            dx, dy = cx - raw.pos[0], cy - raw.pos[1]
        else:
            if thing is None:
                return ACTIONS.index(REST)
            dx, dy = thing[0] - raw.pos[0], thing[1] - raw.pos[1]
        if abs(dx) >= abs(dy):
            return ACTIONS.index("شرق" if dx > 0 else "غرب")
        return ACTIONS.index("جنوب" if dy > 0 else "شمال")

    def observe(self, raw, levels, reward, **_kw) -> None:
        self.observed += 1
        self.rewards.append(reward)


def _trials(agent, st, *, trials: int = 12, length: int = 40, seed: int = 100):
    return boredom_trials(agent, st, seed=seed, trials=trials, length=length, distance=4, near_screen=2)


def test_المحاولة_تضع_العامل_على_٤_من_مركز_الشاشة_ومن_الشيء_والشيءُ_مرئيٌّ_وخارج_قرب_الشاشة() -> None:
    st = world_settings_of()
    agent = _Recorder("stay", st)
    _trials(agent, st, trials=30)
    near = near_cells(st, 2)
    cx, cy = screen_center(st)
    assert len(agent.starts) == 30 and agent.resets == 30, "عالمٌ جديدٌ ونسيانُ الخطّة لكلّ محاولة"
    for pos, thing, food_seen, creature_seen, heard in agent.starts:
        assert abs(pos[0] - cx) + abs(pos[1] - cy) == pytest.approx(4.0), "مانهاتن ٤ من مركز الشاشة"
        assert thing is not None, "الشيءُ الجديد مرئيٌّ عند البدء"
        assert abs(pos[0] - thing[0]) + abs(pos[1] - thing[1]) == 4, "ومانهاتن ٤ من الشيء"
        assert thing not in near, "والشيءُ ليس قربَ الشاشة فبلوغُه ليس وقتاً قربها"
        assert not food_seen and not creature_seen and not heard, "لا طعامَ ولا كائن"
    assert len({a for a, *_ in agent.starts}) > 3, "المواضعُ تتنوّع بين المحاولات"


def test_المواضعُ_تدور_على_خلايا_البدء_فآخرُ_٢٠_محاولةً_بمواضع_أوّل_٢٠_نفسِها() -> None:
    st = world_settings_of()
    agent = _Recorder("stay", st)
    _trials(agent, st, trials=100, length=3)
    cells = len(start_cells(st, 4))
    assert cells == 16 and 80 % cells == 0
    placed = [(pos, thing) for pos, thing, *_ in agent.starts]
    assert placed[:20] == placed[80:100], "أوّل ٢٠ وآخر ٢٠ بالمواضع نفسِها (يُلغي ضجيجَ مواضع البدء من النسبة)"
    assert len(set(placed[:16])) == 16 and placed[16:32] == placed[:16]


def test_المحاولة_ثابتةُ_الحاجات_والجديدُ_يبدأ_عند_حدّ_النقص_الشديد_وε_صفر_وطولُها_٤٠() -> None:
    st = world_settings_of()
    agent = _Recorder("stay", st)
    _trials(agent, st, trials=5, length=40)
    assert agent.acts == 5 * 40 == agent.observed, "٤٠ دورةً لكلّ محاولة"
    assert not any(agent.explore), "ε = ٠: لا استكشاف"
    nov = st.needs["novelty"]
    start_level = nov.setpoint + st.body.severe * nov.span
    assert start_level == pytest.approx(0.8)
    idx = {name: NEEDS.index(name) for name in NEEDS}
    for i, levels in enumerate(agent.levels):
        for name in ("energy", "rest", "contact"):
            assert levels[idx[name]] == st.needs[name].setpoint, f"{name} مثبَّتٌ على اتّزانه في كلّ دورة (الدورة {i})"
    firsts = [agent.levels[k * 40] for k in range(5)]
    assert all(f[idx["novelty"]] == pytest.approx(start_level) for f in firsts), "الجديدُ يبدأ عند حدّ النقص الشديد (انحرافٌ مطبَّع ٠٫٧٥)"
    # وبقوانين الجسد وحدها (لا إشباعَ من عامل `relief = 0`) يرتفع بـ`novelty_rise`
    seq = [agent.levels[k][idx["novelty"]] for k in range(1, 40)]
    assert seq[0] == pytest.approx(start_level + st.body.novelty_rise)
    assert all(b >= a for a, b in itertools.pairwise(seq))


def test_عالمُ_المحاولة_بلا_طعامٍ_ولا_كائنٍ_يتحرّك_وشيءٌ_جديدٌ_واحد() -> None:
    st = world_settings_of()
    world = TrialWorld(st, 5)
    start = start_cells(st, 4)[0]
    thing = thing_cells(st, start, 4, near_cells(st, 2))[0]
    world.arrange(start, thing)
    for _ in range(60):
        world.step("يأكل")
        assert not world.food and world.creature == ABSENT and world.objects == {thing}
    assert world.food_event is False
    # العالمُ العاديّ لم يتغيّر: طعامٌ وكائن
    plain = World(st, 5)
    assert plain.food and plain.creature != ABSENT


def test_خلايا_البدء_ستّ_عشرة_على_مانهاتن_٤_من_مركز_الشاشة_وكلُّها_داخل_الشبكة() -> None:
    st = world_settings_of()
    cells = start_cells(st, 4)
    assert len(cells) == 16 and len(set(cells)) == 16
    assert all(0 <= x < st.world.size and 0 <= y < st.world.size for x, y in cells)


def test_٢_٣_شاهدٌ_سالب_عاملٌ_يمشي_إلى_الشاشة_دائماً_لا_يهبط_وقتُه_عندها_فيسقط_ب_ولو_نجحت_أ() -> None:
    st = world_settings_of()
    walker = _trials(_Recorder("screen", st), st, trials=60, length=10)
    thing_goer = _trials(_Recorder("thing", st), st, trials=60, length=10)
    screen = [o.near_screen for o in walker]
    away = [o.near_screen for o in thing_goer]
    assert np.mean(screen) > 0.7 and np.mean(away) < 0.2, (np.mean(screen), np.mean(away))
    # الماشي إلى الشاشة «نسخةُ الخام» وماشي الشيء «نسختُنا»: (أ) تنجح، لكنّ ماشي الشاشة لو كان «نسختَنا» فلا يهبط وقتُه
    verdicts = P.judge_v2(_runs(plan=_near(screen), raw=_near(screen)), SEEDS, PROTOCOL)
    assert not _by_name(verdicts, "v2:2-3.fall").passed
    assert not _by_name(verdicts, "v2:2-3.raw").passed, "الخامُ ليس ضعفَ نسخةٍ تلزم الشاشةَ مثلَه"
    both = P.judge_v2(_runs(plan=_near(away), raw=_near(screen)), SEEDS, PROTOCOL)
    assert _by_name(both, "v2:2-3.raw").passed


# ————— مسارُ work والتقرير على إعداداتٍ صغيرة —————


def _set(text: str, section: str, key: str, value: str) -> str:
    """يبدّل `key = …` داخل القسم `[section]` وحده (`window` مثلاً في قسمين)."""
    head = text.index(f"\n[{section}]") + 1
    tail = text.find("\n[", head + 1)
    tail = len(text) if tail < 0 else tail
    body, n = re.subn(rf"(?m)^{key} = .*$", f"{key} = {value}", text[head:tail])
    assert n == 1, (section, key)
    return text[:head] + body + text[tail:]


def _tiny_settings(tmp_path: Path) -> Path:
    """نسخةٌ صغيرة من `phase2.toml`: دوراتٌ قليلة ومحاولاتٌ قليلة — لمسار الكود لا لنتيجة."""
    text = PHASE2_PATH.read_text(encoding="utf-8")
    for key, value in (
        ("steps", "120"), ("break_at", "90"), ("break_tail", "40"), ("window", "20"), ("attempts", "2"), ("eat_before", "60"), ("eat_after", "[10, 30]"),
    ):
        text = _set(text, "experiment", key, value)
    for key, value in (
        ("trials", "3"), ("trial_length", "6"), ("probe_window", "80"), ("probe_states", "20"), ("effect_after", "30"), ("compare_window", "1"),
    ):
        text = _set(text, "judge2", key, value)
    path = tmp_path / "tiny.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_work_يملأ_المجسّ_والمحاولات_فيُخرج_التقريرُ_الحكمين_معاً(tmp_path: Path) -> None:
    path = _tiny_settings(tmp_path)
    p2 = load_phase2(path)
    variants = ("plan", "raw", "break", "frozen", "random", "onestep")
    runs: dict[str, dict[int, dict]] = {v: {} for v in variants}
    for v in variants:
        runs[v][100] = P.work((v, 100, None, None, str(path)))
    assert len(runs["plan"][100]["trials"]["near_screen"]) == 3 and len(runs["raw"][100]["trials"]["relief"]) == 3
    assert "trials" not in runs["break"][100] and "trials" not in runs["random"][100]
    for v in ("break", "frozen"):
        probe = runs[v][100]["probe"]
        assert set(probe) == {"states", "effect_at_T", "effect_later", "ratio"}
    assert runs["frozen"][100]["probe"]["effect_at_T"] == runs["frozen"][100]["probe"]["effect_later"], "المجمَّد"
    report = P.report_of(p2, (100,), variants, runs)
    first_names = [v["test"] for v in report["verdicts"]]
    second = {v["test"]: v for v in report["verdicts_v2"]}
    assert "gate" in first_names and "2-3" in first_names, "الحكمُ الأول كما كان"
    assert {"v2:gate", "v2:2-2.learn", "v2:2-2.surprise", "v2:2-3.raw", "v2:2-3.fall"} <= set(second)
    assert all(t.startswith("v2:") for t in second)
    assert report["thresholds_v2"] == P.THRESHOLDS_V2 and isinstance(report["passed_v2"], bool)
    json.dumps(report, ensure_ascii=False, default=P._plain)  # يُكتب كما هو


def test_الأمرُ_يطبع_الحكمين_أو_أحدَهما(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _tiny_settings(tmp_path)
    args = ["--seeds", "100", "--steps", "100", "--variants", "plan,raw,break,frozen", "--settings", str(path)]
    P.main([*args, "--judge", "2", "--out", str(tmp_path / "r.json")])
    out = capsys.readouterr().out
    assert "v2:gate" in out and "(التعريفات الثانية)" in out and "(الحكم الأول)" not in out
    report = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert "verdicts" in report and "verdicts_v2" in report, "التقريرُ يحمل الحكمين دائماً"
    P.main([*args, "--judge", "1"])
    out = capsys.readouterr().out
    assert "(الحكم الأول)" in out and "v2:" not in out


def test_مواصفةُ_النموذج_تُظهر_need_change_بحجم_الحاجات() -> None:
    p2, st = load_phase2(), load_settings()
    model = WorldModel(p2.agent.model, Geometry(st.world.size, st.world.vision_day), 4, 7, seed=3)
    feats, devs = _on_food_states(5)
    out = model.need_change(feats, devs, np.full(5, 4))
    assert out.shape == (5, 4) and PRIMARY_DIM == 22
    assert replace(p2.agent).model == p2.agent.model
