"""تجربةُ المرحلة ١ واختباراتُها التسعة بعتباتها المثبَّتة قبل أوّل تشغيل (`docs/plans/needs-to-speech-plan-2026-10-25.md` §٣).

العتباتُ في `THRESHOLDS` منقولةٌ من الخطّة كما أقرّها صاحبُ المشروع (2026-10-25) — **لا تُغيَّر بعد رؤية النتائج**، والنتيجةُ السالبة تُكتب كما
هي. وكلُّ تجربةٍ عشوائيةٍ على البذور ٠–٤، ويُذكر المتوسّطُ والانحرافُ المعياري للعيّنة (ddof=1). وما في التقرير أرقامٌ قيست، لا وصفٌ لحالٍ
داخلية: لا يُكتب منه أن زبير يشعر أو يعي.

الأمر: `zubair world --db سجل.sqlite --out تقرير.json` (أو `python -m zubair.world.phase1`).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .body import EAT, REST, SIGNAL, Body, Sensed
from .controllers import RandomController, RuleController
from .grid import World, chebyshev
from .log import CycleLog
from .run import EpisodeStats, run_episode
from .settings import NEEDS, Settings, load_settings

SEEDS: tuple[int, ...] = (0, 1, 2, 3, 4)
STEPS = 20_000

#: عتباتُ الخطّة بأرقامها — والمفاتيحُ أرقامُ الاختبارات فيها
THRESHOLDS: dict[str, float] = {
    "1-3.severe_mean_max": 0.05,
    "1-3.severe_worst_max": 0.10,
    "1-3.entries_per_10k_min": 10,
    "1-4.drive_ratio_max": 0.8,
    "1-5.approach_signal_min": 1.5,
    "1-5.approach_silent_max": 0.5,
    "1-5.p_max": 0.01,
    "1-5.trials": 300,
    "1-5.cycles": 20,
    "1-6.autocorr_max": 0.05,
    "1-6.r2_max": 0.01,
    "1-6.cycles": 10_000,
    "1-9.median_ms_max": 0.5,
}
EPS = 1e-9


@dataclass(slots=True)
class Verdict:
    test: str
    passed: bool
    detail: str

    def __post_init__(self) -> None:
        self.passed = bool(self.passed)  # مقارنةُ numpy تُرجع np.bool_ فلا يكتبها json


def _mean_sd(values: list[float]) -> tuple[float, float]:
    arr = np.asarray(values, dtype=np.float64)
    return float(arr.mean()), float(arr.std(ddof=1)) if arr.size > 1 else 0.0


def _ms(values: list[float], digits: int = 4) -> str:
    mean, sd = _mean_sd(values)
    return f"{mean:.{digits}f} ± {sd:.{digits}f}"


# ————— ١–١ و١–٧: مطابقةُ التصميم (حتمي) —————


def design_checks(settings: Settings) -> list[Verdict]:
    """كلُّ قاعدةٍ في جدولي الخطّة بسيناريو مكتوب، إلى ١٠⁻⁹."""
    b = settings.body
    checks: list[Verdict] = []

    def body_after(sensed: Sensed, **levels: float) -> Body:
        body = Body(settings)
        body.levels.update(levels)
        body.live(sensed)
        return body

    def check(name: str, got: float, want: float) -> None:
        checks.append(Verdict("1-1", abs(got - want) <= EPS, f"{name}: {got:.12f} (المطلوب {want:.12f})"))

    far = b.contact_far + 5
    e0 = settings.needs["energy"].setpoint
    check("الطاقة تنقص كلَّ دورة", body_after(Sensed(REST, False, False, 5.0, far)).levels["energy"], e0 - b.energy_decay)
    check("والحركةُ تزيد نقصَها", body_after(Sensed("شمال", False, False, 5.0, far)).levels["energy"],
          e0 - b.energy_decay - b.energy_move)
    check("والأكلُ يرفعها", body_after(Sensed(EAT, True, False, 5.0, far), energy=0.3).levels["energy"],
          0.3 - b.energy_decay + b.food_value)
    check("ولا تتجاوز سقفها", body_after(Sensed(EAT, True, False, 5.0, far), energy=0.9).levels["energy"],
          settings.needs["energy"].high)
    check("ولا تنزل تحت أرضيتها", body_after(Sensed("شمال", False, False, 5.0, far), energy=0.051).levels["energy"],
          settings.needs["energy"].low)
    r0 = settings.needs["rest"].setpoint
    check("الحركةُ تنقص الراحة", body_after(Sensed("شرق", False, False, 5.0, far)).levels["rest"], r0 - b.rest_move)
    check("والأكلُ والإشارةُ أقلّ", body_after(Sensed(SIGNAL, False, False, 5.0, far)).levels["rest"], r0 - b.rest_other)
    day = body_after(Sensed(REST, False, False, 5.0, far), rest=0.5).levels["rest"] - 0.5
    night = body_after(Sensed(REST, False, True, 5.0, far), rest=0.5).levels["rest"] - 0.5
    check("«يرتاح» نهاراً", day, b.rest_gain_day)
    checks.append(Verdict("1-7", abs(night - 2 * day) <= EPS, f"كسبُ «يرتاح» ليلاً ÷ نهاراً = {night / day:.12f} (المطلوب 2)"))
    n0 = settings.needs["novelty"].setpoint
    check("خانةٌ لم تُزَر تُنقص الحاجة للجديد", body_after(Sensed(REST, False, False, 0.0, far)).levels["novelty"],
          n0 + b.novelty_rise - b.novelty_relief)
    check("وخانةٌ زيرت ثلاثاً ترفعها", body_after(Sensed(REST, False, False, 3.0, far)).levels["novelty"],
          n0 + b.novelty_rise - b.novelty_relief * math.exp(-3.0))
    c0 = settings.needs["contact"].setpoint
    check("الكائنُ قريبٌ يُنقص الحاجة للتواصل", body_after(Sensed(REST, False, False, 5.0, b.contact_near)).levels["contact"],
          c0 - b.contact_relief)
    check("وبين القرب والبعد لا تتغيّر", body_after(Sensed(REST, False, False, 5.0, b.contact_far)).levels["contact"], c0)
    check("والعزلةُ ترفعها", body_after(Sensed(REST, False, False, 5.0, far)).levels["contact"], c0 + b.contact_rise)
    check("ولا تتجاوز سقفها", body_after(Sensed(REST, False, False, 5.0, far), contact=0.949).levels["contact"],
          settings.needs["contact"].high)

    rng = np.random.default_rng(7)
    body = Body(settings)
    body.levels.update({name: float(rng.uniform(0.1, 0.9)) for name in NEEDS})
    want = sum(settings.needs[n].weight * ((body.levels[n] - settings.needs[n].setpoint) / settings.needs[n].span) ** 2 for n in NEEDS)
    check("الدافع Σ w((x − x*)/ρ)²", body.drive(), want)
    before = body.drive()
    reward = body.live(Sensed("غرب", False, False, 1.0, far))
    check("والمكافأةُ المحسوبة D قبل − D بعد", reward, before - body.drive())
    edge = Body(settings)
    edge.levels["energy"] = settings.needs["energy"].setpoint - b.severe * settings.needs["energy"].span
    checks.append(Verdict("1-1", edge.severe(), "طاقةٌ نقصُها المطبَّع ٠٫٧٥ نقصٌ شديد"))
    edge.levels["energy"] += 0.01
    checks.append(Verdict("1-1", not edge.severe(), "ودونها ليست نقصاً شديداً"))
    worst = max(
        (spec.setpoint - spec.low) / spec.span if name in ("energy", "rest") else (spec.high - spec.setpoint) / spec.span
        for name, spec in settings.needs.items()
    )
    checks.append(Verdict("1-2", worst < 1.0, f"أقصى نقصٍ مطبَّعٍ تسمح به الأرضياتُ والسقوف {worst:.4f} < ١"))

    w = settings.world
    world = World(settings, seed=11)
    world.food = {world.agent}
    world.regrow = []
    world.step(EAT)  # أُكل في الدورة ٠ فموعدُ عودته t = ٠ + food_regrow
    while world.t < w.food_regrow - 1:
        world.step(REST)
    before_regrow = len(world.food)
    world.step(REST)
    checks.append(Verdict("1-1", before_regrow == 0 and len(world.food) == 1,
                          f"الطعامُ يعود بعد {w.food_regrow} دورةً بالضبط ({before_regrow} ← {len(world.food)})"))
    world = World(settings, seed=12)
    while world.t < w.object_every - 1:
        world.step(REST)
    world.step(REST)
    appeared = [cell for cell in world.objects if cell != world.agent]
    checks.append(Verdict("1-1", len(appeared) == 1 and world.visits[appeared[0]] == 0.0,
                          f"شيءٌ جديد عند الدورة {w.object_every} وعدُّ زيارات خانته صفر"))
    world = World(settings, seed=13)
    day_known = int(world.observe().known.sum())
    while not world.night:
        world.step(REST)
    night_known = int(world.observe().known.sum())
    checks.append(Verdict("1-7", day_known == (2 * w.vision_day + 1) ** 2 and night_known == (2 * w.vision_night + 1) ** 2,
                          f"الرؤيةُ نهاراً {day_known} خانة وليلاً {night_known}"))
    screens = []
    for _ in range(3):
        world.step(REST)
        screens.append(world.screen.copy())
    checks.append(Verdict("1-1", not np.allclose(screens[0], screens[1]) and not np.allclose(screens[1], screens[2]),
                          "الشاشةُ تتبدّل كلَّ دورة"))
    world = World(settings, seed=14)
    world.agent = (0, 0)
    world.step("شمال")
    vision = world.observe().vision
    checks.append(Verdict("1-1", world.agent == (0, 0) and vision[w.vision_day, 0, 3] == 1.0,
                          "الجدارُ يوقف الحركة ويُرى"))
    return checks


# ————— ١–٥: الكائنُ يستجيب للإشارة —————


def signal_trials(settings: Settings, seed: int) -> dict[str, Any]:
    trials, cycles = int(THRESHOLDS["1-5.trials"]), int(THRESHOLDS["1-5.cycles"])
    world = World(settings, seed)
    rng = np.random.default_rng(seed + 20_000)
    size = settings.world.size
    gains: dict[bool, list[int]] = {True: [], False: []}
    for _ in range(trials):
        while True:
            agent = (int(rng.integers(size)), int(rng.integers(size)))
            creature = (int(rng.integers(size)), int(rng.integers(size)))
            if 4 <= chebyshev(agent, creature) <= 8:
                break
        for signal in (True, False):
            world.agent, world.creature, world.attract = agent, creature, 0
            start = chebyshev(agent, creature)
            for i in range(cycles):
                world.step(SIGNAL if signal and i == 0 else REST)
            gains[signal].append(start - chebyshev(world.agent, world.creature))
    with_signal = np.asarray(gains[True], dtype=np.float64)
    silent = np.asarray(gains[False], dtype=np.float64)
    var = with_signal.var(ddof=1) / with_signal.size + silent.var(ddof=1) / silent.size
    t = (with_signal.mean() - silent.mean()) / math.sqrt(var) if var > 0 else math.inf
    # تقريبٌ طبيعي لاختبار Welch: درجاتُ الحرية هنا مئاتٌ فالفرقُ عن توزيع t مهمَل
    p = math.erfc(abs(t) / math.sqrt(2)) if math.isfinite(t) else 0.0
    return {"seed": seed, "signal": float(with_signal.mean()), "silent": float(silent.mean()), "t": float(t), "p": p}


# ————— ١–٦: الشاشةُ لا تُتعلَّم —————


def noise_check(settings: Settings, seed: int) -> dict[str, Any]:
    cycles = int(THRESHOLDS["1-6.cycles"])
    world = World(settings, seed)
    frames = np.empty((cycles, world.screen.size), dtype=np.float64)
    for i in range(cycles):
        world.step(REST)
        frames[i] = world.screen
    autocorr = [float(np.corrcoef(frames[:-1, k], frames[1:, k])[0, 1]) for k in range(frames.shape[1])]
    lag = 8
    x = np.stack([frames[i - lag:i].ravel() for i in range(lag, cycles)])
    x = np.hstack([x, np.ones((x.shape[0], 1))])
    y = frames[lag:]
    cut = int(0.7 * x.shape[0])
    coef, *_ = np.linalg.lstsq(x[:cut], y[:cut], rcond=None)
    residual = y[cut:] - x[cut:] @ coef
    total = y[cut:] - y[cut:].mean(axis=0)
    r2 = 1.0 - float((residual**2).sum() / (total**2).sum())
    return {"seed": seed, "autocorr_max": max(abs(a) for a in autocorr), "r2": r2}


# ————— التجربةُ كلُّها —————


def run_phase1(
    *, settings: Settings | None = None, seeds: tuple[int, ...] = SEEDS, steps: int = STEPS, db: Path | str = ":memory:"
) -> dict[str, Any]:
    settings = settings or load_settings()
    log = CycleLog(db)
    episodes: dict[str, list[EpisodeStats]] = {"عشوائي": [], "قواعد": [], "قواعد بلا حاجات": []}
    for seed in seeds:
        for controller in (
            RandomController(seed + 10_000),
            RuleController(settings, seed + 10_000),
            RuleController(settings, seed + 10_000, blind=True),
        ):
            episodes[controller.name].append(run_episode(controller, seed=seed, steps=steps, settings=settings, log=log))
    signals = [signal_trials(settings, seed) for seed in seeds]
    noises = [noise_check(settings, seed) for seed in seeds]
    rows = log.query("SELECT r.run_id, r.steps, COUNT(c.t) FROM runs r LEFT JOIN cycles c USING (run_id) GROUP BY r.run_id")
    bad_values = log.query(
        "SELECT COUNT(*) FROM cycles WHERE energy != energy OR rest != rest OR novelty != novelty OR contact != contact"
        " OR drive != drive OR reward != reward OR abs(drive) > 1e300 OR abs(reward) > 1e300"
    )[0][0]
    log.close()

    T = THRESHOLDS
    rule, blind, rand = episodes["قواعد"], episodes["قواعد بلا حاجات"], episodes["عشوائي"]
    verdicts = [v for v in design_checks(settings)]
    all_eps = rule + blind + rand
    verdicts.append(Verdict("1-2", all(e.bound_violations == 0 and e.nonfinite == 0 for e in all_eps),
                            f"خروجٌ عن الأرضية أو السقف: {sum(e.bound_violations for e in all_eps)}، وقيمٌ غيرُ منتهية: "
                            f"{sum(e.nonfinite for e in all_eps)}، في {len(all_eps)} تشغيلاً × {steps} دورة"))
    severe = [e.severe_fraction for e in rule]
    verdicts.append(Verdict("1-3", float(np.mean(severe)) <= T["1-3.severe_mean_max"] and max(severe) <= T["1-3.severe_worst_max"],
                            f"وقتُ النقص الشديد بالقواعد {_ms(severe)} (أسوأ بذرة {max(severe):.4f})"))
    for name in NEEDS:
        entries = [e.comfort_entries[name] for e in rule]
        verdicts.append(Verdict("1-3", min(entries) >= T["1-3.entries_per_10k_min"],
                                f"عوداتُ «{name}» إلى نطاق الراحة لكلّ ١٠٬٠٠٠ دورة {_ms(entries, 1)} (أدناها {min(entries):.1f}؛ "
                                f"غادرته في {sum(e.left_comfort[name] for e in rule)} من {len(rule)} بذور)"))
    ratios = [r.mean_drive / b.mean_drive for r, b in zip(rule, blind, strict=True)]
    verdicts.append(Verdict("1-4", all(x <= T["1-4.drive_ratio_max"] for x in ratios),
                            f"D بالقواعد ÷ D بلا حاجات {_ms(ratios)} (أعلاها {max(ratios):.4f})"))
    verdicts.append(Verdict("1-4", all(r.mean_drive < x.mean_drive for r, x in zip(rule, rand, strict=True)),
                            f"D بالقواعد {_ms([e.mean_drive for e in rule])} والعشوائي {_ms([e.mean_drive for e in rand])}"))
    verdicts.append(Verdict(
        "1-5",
        all(s["signal"] >= T["1-5.approach_signal_min"] and s["silent"] <= T["1-5.approach_silent_max"] and s["p"] < T["1-5.p_max"]
            for s in signals),
        f"اقترابُ الكائن في {int(T['1-5.cycles'])} دورة بالإشارة {_ms([s['signal'] for s in signals], 2)} وبلاها "
        f"{_ms([s['silent'] for s in signals], 2)}، وأكبرُ p {max(s['p'] for s in signals):.2e}",
    ))
    verdicts.append(Verdict(
        "1-6",
        all(n["autocorr_max"] <= T["1-6.autocorr_max"] and n["r2"] <= T["1-6.r2_max"] for n in noises),
        f"أكبرُ |ارتباطٍ ذاتي| {max(n['autocorr_max'] for n in noises):.4f}، وR² على المحجوز {_ms([n['r2'] for n in noises])}",
    ))
    verdicts.append(Verdict("1-8", all(run_steps == count for _, run_steps, count in rows) and bad_values == 0,
                            f"{len(rows)} تشغيلاً، وصفوفُ كلٍّ = دوراتُه: {all(s == c for _, s, c in rows)}، وقيمٌ معطوبة: {bad_values}"))
    medians = [e.median_cycle_ms for e in rule]
    verdicts.append(Verdict("1-9", max(medians) <= T["1-9.median_ms_max"],
                            f"وسيطُ الدورة بالسجلّ {_ms(medians)} مث (المئين ٩٥: {_ms([e.p95_cycle_ms for e in rule])})"))
    return {
        "world_version": settings.version,
        "seeds": list(seeds),
        "steps": steps,
        "thresholds": THRESHOLDS,
        "verdicts": [asdict(v) for v in verdicts],
        "passed": all(v.passed for v in verdicts),
        "episodes": {name: [asdict(e) for e in eps] for name, eps in episodes.items()},
        "signal": signals,
        "noise": noises,
    }


def _plain(value: object) -> object:
    """أنواعُ numpy المفردة إلى بايثون عند كتابة التقرير."""
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"لا يُكتب {type(value).__name__} في التقرير")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zubair world", description="تجربةُ المرحلة ١: العالمُ والجسد والحاجات")
    parser.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--db", default="world-phase1.sqlite", help="سجلُّ SQLite لكلّ دورة")
    parser.add_argument("--out", default=None, help="تقريرُ JSON")
    args = parser.parse_args(argv)
    seeds = tuple(int(s) for s in args.seeds.split(",") if s.strip())
    report = run_phase1(seeds=seeds, steps=args.steps, db=args.db)
    for verdict in report["verdicts"]:
        print(f"{'✔' if verdict['passed'] else '✘'} {verdict['test']}  {verdict['detail']}")
    print("نجحت كلُّها" if report["passed"] else "سقط بعضُها — يُسجَّل كما هو")
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=_plain), encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
