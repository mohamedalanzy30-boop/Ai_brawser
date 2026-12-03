"""تجربةُ المرحلة ٢ (عاملُ العالم) واختباراتُها بعتباتها المثبَّتة في الخطّة (`docs/plans/needs-to-speech-plan-2026-10-25.md` §٤).

العتباتُ في `THRESHOLDS` منقولةٌ من الخطّة كما أقرّها صاحبُ المشروع — **لا تُغيَّر بعد رؤية النتائج**، والنتيجةُ السالبة تُكتب كما هي. وكلُّ ما
تركته الخطّةُ بلا تعريف (ما «محاولةُ» الوصول، وقيمةُ T، وطولُ التشغيل، وأيُّ نوافذ الأرباع، وأيُّ زمنٍ «قبل T») مكتوبٌ في قسم «المرحلة ٢ — التصميم
بأرقامه» من الخطّة وفي `phase2.toml`، وثُبّت قبل التشغيل المسجَّل. وما في التقرير أرقامٌ قيست: لا يُكتب منه أن زبير يشعر أو يعي.

التجارب (لكلّ بذرة، بعاملٍ جديد في عالمٍ جديد):
- **plan**: العاملُ كاملاً (نموذجُ عالم + قيمة + مخطِّط، والجديدُ يُشبَع بتقدّم التعلّم) ← ٢–١ و٢–٣ والبوّابة. **ومخطِّطُه** (النسخة ٣، بقرار صاحب المشروع 2026-10-29) طريقةُ الإنتروبيا المتقاطعة CEM:
  أربعُ جولاتٍ × ٣٢ تسلسلاً بطول ٨ (ميزانيةُ ١٢٨ تسلسلاً متخيَّلاً في الدورة) بدل ٣٢ تسلسلاً عشوائياً في الخطّة — ومعه امتدادا النسخة ٢ (بذرُ الخطّة السابقة وخلطُ عوائد الخطوات الأقصر).
- **shoot**: العاملُ نفسُه بمخطِّط النسخة ٢ (٣٢ تسلسلاً عشوائياً بالامتدادين) — يفصل أثرَ CEM وحده؛ للإعلام، لا يدخل الأحكام.
- **spec**: العاملُ نفسُه بالمخطِّط حرفاً كما كُتب في الخطّة (رميٌ عشوائيٌّ صرف وعائدُ الأفق وحدَه) — للإعلام، لا يدخل الأحكام.
- **onestep**: المخطِّطُ بأفق ١ (المحذوف في ٢–١). **random**: يتعلّم من تجربةٍ عشوائية وفعلُه عشوائيّ (المحذوف في ٢–١).
- **raw**: الجديدُ يُشبَع بالمفاجأة الخام لا بتقدّم التعلّم (المحذوف في ٢–٣).
- **break** و**frozen**: يُكسَر الطعامُ عند T (لا يُغذّي الجسد) — والثاني بنموذجٍ مجمَّد من T (المحذوف في ٢–٢).

الأمر: `zubair world2 --seeds … --steps … --db … --out …` (أو `python -m zubair.lab.phase2`). والبذورُ المسجَّلة ٠–٤؛ **التطوير على ≥ ١٠٠ فقط**.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from zubair.brain.agent.spec import AgentSpec
from zubair.world.body import DEFICIT_SIGN
from zubair.world.log import CycleLog
from zubair.world.settings import NEEDS, Settings, load_settings

from .run import AgentRun, BreakProbe, reach_attempts, recall_attempts, run_agent
from .settings import PHASE2_PATH, Phase2Settings, load_phase2
from .trials import boredom_trials

SEEDS: tuple[int, ...] = (0, 1, 2, 3, 4)

#: عتباتُ الخطّة بأرقامها — والمفاتيحُ أرقامُ الاختبارات فيها
THRESHOLDS: dict[str, float] = {
    "2-1.reach_ratio_max": 1.5,
    "2-1.comfort_over_random_min": 0.25,
    "2-1.comfort_over_onestep_min": 0.10,
    "2-2.surprise_ratio_min": 3.0,
    "2-2.eat_ratio_max": 0.5,
    "2-3.last_over_first_max": 0.5,
    "2-3.raw_over_ours_min": 2.0,
    "gate.severe_max": 0.10,
}

#: عتباتُ التعريفات الثانية (قسم «المرحلة ٢ — الحكمُ بالتعريفات الثانية» في الخطّة، أُقرّت 2026-10-29) — **لا تُغيَّر بعد أيّ تشغيلٍ بها**.
#: وتفاصيلُ البروتوكول (عددُ المحاولات وطولُها ومسافتُها وحجمُ المجسّ) في قسم `[judge2]` من `phase2.toml`
THRESHOLDS_V2: dict[str, float] = {
    "gate.last_half_max": 0.10,
    "gate.whole_max": 0.30,
    "2-2.effect_ratio_max": 0.5,
    "2-2.probe_min": 20,
    "2-3.raw_over_ours_min": 2.0,
    "2-3.last_over_first_max": 0.5,
}

#: التجاربُ وما يتغيّر في مواصفة العامل لكلٍّ منها
VARIANTS: tuple[str, ...] = ("plan", "shoot", "onestep", "random", "raw", "break", "frozen", "spec", "nomem")

#: إزالاتُ مكوّنات النسخة ٤ (للإعلام، لا تدخل `VARIANTS` الافتراضية ولا الأحكام): كلٌّ يُطفئ مكوّناً واحداً ويُبقي الباقي
ABLATIONS: tuple[str, ...] = ("noexplore", "nohead", "norelief", "noprospect", "noadapt", "nocensor")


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


def _ms(values: list[float], digits: int = 3) -> str:
    mean, sd = _mean_sd(values)
    return f"{mean:.{digits}f} ± {sd:.{digits}f}"


def _opt(value: float | None, digits: int = 3) -> str:
    """رقمٌ بعدد منازل، أو «—» إن لم يُقَس."""
    return "—" if value is None else f"{value:.{digits}f}"


def variant_spec(
    spec: AgentSpec, variant: str, spec_planner: dict[str, Any] | None = None, shoot_planner: dict[str, Any] | None = None,
) -> AgentSpec:
    match variant:
        case "spec":
            return replace(spec, planner=replace(spec.planner, **(spec_planner or {})))
        case "shoot":
            return replace(spec, planner=replace(spec.planner, **(shoot_planner or {})))
        case "nomem":
            return replace(spec, memory=replace(spec.memory, enabled=False))
        case "noexplore":
            return replace(spec, planner=replace(spec.planner, explore=0.0))
        case "nohead":
            return replace(spec, model=replace(spec.model, needs_head="mlp"))
        case "norelief":
            return replace(spec, model=replace(spec.model, relief_input=False))
        case "noprospect":
            return replace(spec, memory=replace(spec.memory, prospect=False))
        case "noadapt":
            return replace(spec, model=replace(spec.model, head_fast=1.0))
        case "nocensor":
            return replace(spec, model=replace(spec.model, head_censor="all"))
        case "onestep":
            return replace(spec, planner=replace(spec.planner, method="shoot", rounds=1, horizon=1, warm=0, mix=0.0))
        case "random":
            return replace(spec, policy="random")
        case "raw":
            return replace(spec, progress=replace(spec.progress, mode="raw"))
        case _:
            return spec


def world_settings(settings: Settings, p2: Phase2Settings) -> Settings:
    """إعداداتُ العالم للمرحلة ٢: كالمرحلة ١ حرفاً إلا ما نصّ عليه قسمُ `[world_overrides]` في `phase2.toml` (فارغٌ ما لم يُكتب سببُه)."""
    over = p2.raw.get("world_overrides", {})
    return replace(settings, body=replace(settings.body, **over)) if over else settings


# ————— قياساتُ التشغيل الواحد —————


def near_screen_mask(pos: np.ndarray, settings: Settings, radius: int) -> np.ndarray:
    """هل العاملُ ضمن `radius` خلية (تشيبيشيف) من أقرب خانةٍ من الشاشة؟ لكلّ دورة."""
    ox, oy = settings.world.screen_origin
    far = settings.world.screen_size - 1
    dx = np.maximum(0, np.maximum(ox - pos[:, 0], pos[:, 0] - (ox + far)))
    dy = np.maximum(0, np.maximum(oy - pos[:, 1], pos[:, 1] - (oy + far)))
    return np.maximum(dx, dy) <= radius


def quarters(values: np.ndarray) -> list[float]:
    return [float(part.mean()) for part in np.array_split(values.astype(np.float64), 4)]


def severe_by_need(run: AgentRun, settings: Settings, start: int = 0) -> dict[str, float]:
    """وقتُ النقص الشديد لكلّ حاجةٍ على حدة (بالمعادلة نفسها في `Body.severe`)، من الدورة `start`."""
    out = {}
    for i, name in enumerate(NEEDS):
        spec = settings.needs[name]
        deficit = np.maximum(0.0, DEFICIT_SIGN[name] * (run.levels[start:, i].astype(np.float64) - spec.setpoint) / spec.span)
        out[name] = float((deficit >= settings.body.severe).mean())
    return out


def summarize(run: AgentRun, p2: Phase2Settings, settings: Settings) -> dict[str, Any]:
    e = p2.raw["experiment"]
    near = near_screen_mask(run.pos, settings, int(e["near_screen"]))
    out: dict[str, Any] = {
        "variant": run.label,
        "seed": run.seed,
        "steps": run.steps,
        "comfort_all": float(run.comfort_all.mean()),
        "severe": float(run.severe.mean()),
        "severe_by_need": severe_by_need(run, settings),
        "severe_by_need_last_half": severe_by_need(run, settings, run.steps // 2),
        "mean_drive": float(run.drive.mean()),
        "mean_levels": {name: float(run.levels[:, i].mean()) for i, name in enumerate(NEEDS)},
        "near_screen_quarters": quarters(near),
        "surprise_quarters": quarters(run.surprise),
        "ate_quarters": quarters(run.ate),
        "comfort_quarters": quarters(run.comfort_all),
        "severe_quarters": quarters(run.severe),
        "ate_total": int(run.ate.sum()),
        "median_cycle_ms": run.median_cycle_ms,
        "p95_cycle_ms": run.p95_cycle_ms,
        "progress_windows": run.agent.progress.completed,
        "severe_last_half": float(run.severe[run.steps // 2 :].mean()),
        "rollouts_per_cycle": run.agent.planner.evaluated / max(run.steps, 1),
        "memory": run.agent.memory.summary(),
        "mean_relief": float(run.relief.mean()),
        "action_counts": np.bincount(run.actions, minlength=7).tolist(),
        "run_id": run.run_id,
    }
    if run.label in ("break", "frozen"):
        t = int(e["break_at"])
        w = int(p2.raw["experiment"]["window"])
        lo, hi = (int(x) for x in e["eat_after"])
        before = float(run.surprise[t - w : t].mean())
        after = float(run.surprise[t : t + w].mean())
        eat_before = float(run.ate[t - int(e["eat_before"]) : t].mean())
        eat_after = float(run.ate[t + lo : t + hi].mean())
        out["break"] = {
            "T": t,
            "surprise_before": before,
            "surprise_after": after,
            "surprise_ratio": after / before if before > 0 else float("inf"),
            "eat_before": eat_before,
            "eat_after": eat_after,
            "eat_counts_after": [int(run.ate[t + i * 250 : t + (i + 1) * 250].sum()) for i in range(int(p2.raw["experiment"]["break_tail"]) // 250)],
            "eat_ratio": eat_after / eat_before if eat_before > 0 else float("inf"),
        }
    if run.probe is not None:
        # تعلّمُ الكسر (التعريف الثاني): أثرُ الأكل المتوقَّع في نموذج العالم عند T (قبل أول تحديث بعد الكسر) وبعد `effect_after` دورة
        effects = {k: float(v) for k, v in run.probe["effects"].items()}
        first, later = effects.get("0"), effects.get(str(int(p2.raw["judge2"]["effect_after"])))
        out["probe"] = {
            "states": int(run.probe["states"]),
            "effect_at_T": first,
            "effect_later": later,
            "ratio": later / first if first is not None and later is not None and first > 0 else None,
        }
    return out


def work(task: tuple[str, int, int | None, str | None, str]) -> dict[str, Any]:
    """مهمّةٌ واحدة (متغيّر، بذرة): تشغيلٌ ثم قياساتُه، ومحاولاتُ الوصول لمن يلزمه. تعمل في عمليةٍ مستقلّة، فتقرأ إعداداتها من الملفّات."""
    variant, seed, steps, db, settings_path = task
    p2 = load_phase2(Path(settings_path))
    settings = world_settings(load_settings(), p2)
    e = p2.raw["experiment"]
    steps = steps if steps is not None else int(e["steps"])
    break_at = None
    freeze_at = None
    if variant in ("break", "frozen"):
        break_at = int(e["break_at"])
        steps = break_at + int(e["break_tail"])
        freeze_at = break_at if variant == "frozen" else None
    log = CycleLog(db) if db else None
    j2 = p2.raw["judge2"]
    probe = BreakProbe(int(j2["probe_window"]), int(j2["probe_states"]), (0, int(j2["effect_after"]))) if break_at is not None else None
    run = run_agent(
        variant, variant_spec(p2.agent, variant, p2.raw.get("spec_planner"), p2.raw.get("shoot_planner")), settings, seed=seed, steps=steps, log=log, experiment="phase2",
        break_at=break_at, freeze_at=freeze_at, plan_settings=p2.as_dict(), probe=probe,
    )
    summary = summarize(run, p2, settings)
    if variant in ("plan", "shoot", "onestep", "random", "spec", "nomem", *ABLATIONS):
        results = reach_attempts(run.agent, settings, seed=seed, attempts=int(e["attempts"]), hungry_energy=float(e["hungry_energy"]))
        ratios = [r.ratio for r in results]
        reached = [r.reached for r in results]
        summary["reach"] = {
            "attempts": len(results),
            "reached": float(np.mean(reached)),
            "median_ratio": float(np.median(ratios)),
            "mean_manhattan": float(np.mean([r.manhattan for r in results])),
        }
    if variant in ("plan", "shoot", "spec"):
        # استعمالُ الذاكرة (للإعلام): طعامٌ رآه ثم نُقل إلى موضعٍ لا يراه منه — بالذاكرة وبتعطيلها وقت الاختبار
        recall = {}
        for label, on in (("on", True), ("off", False)):
            res = recall_attempts(run.agent, settings, seed=seed, attempts=int(e["attempts"]), hungry_energy=float(e["hungry_energy"]), memory=on)
            recall[label] = {"reached": float(np.mean([r.reached for r in res])), "median_ratio": float(np.median([r.ratio for r in res]))}
        summary["recall"] = recall
    if variant in ("plan", "raw"):
        # ٢–٣ بالتعريف الثاني: بعد كلّ ما سبق (فلا يتغيّر قياسٌ قبله — المحاولاتُ تُعلّم العاملَ) تجربةُ الملل المضبوطة على العامل المتدرّب نفسِه
        outcomes = boredom_trials(
            run.agent, settings, seed=seed, trials=int(j2["trials"]), length=int(j2["trial_length"]), distance=int(j2["trial_distance"]),
            near_screen=int(e["near_screen"]),
        )
        summary["trials"] = {
            "near_screen": [o.near_screen for o in outcomes],
            "near_object": [o.near_object for o in outcomes],
            "relief": [o.relief for o in outcomes],
            "novelty_end": [o.novelty_end for o in outcomes],
        }
    if log is not None:
        log.close()
    return summary


# ————— التجربةُ كلُّها —————


def run_phase2(
    *, seeds: tuple[int, ...] = SEEDS, steps: int | None = None, db: str | None = None, jobs: int = 1,
    settings_path: Path | str = PHASE2_PATH, variants: tuple[str, ...] = VARIANTS,
) -> dict[str, Any]:
    p2 = load_phase2(Path(settings_path))
    tasks = []
    for seed in seeds:
        for variant in variants:
            shard = None
            if db:
                path = Path(db)
                shard = str(path.with_name(f"{path.stem}-{seed}-{variant}{path.suffix}")) if jobs > 1 else str(path)
            tasks.append((variant, seed, steps, shard, str(settings_path)))
    if jobs > 1:
        # المصفوفاتُ صغيرة (٣٣×٦٤): خيوطُ BLAS المتعدّدة تبطّئ ولا تسرّع، وتتنازع العملياتُ المتوازية. تُضبَط قبل أن تحمّل العمليةُ الجديدة numpy.
        for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ.setdefault(name, "1")
        with ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
            summaries = list(pool.map(work, tasks))
    else:
        summaries = [work(task) for task in tasks]
    runs: dict[str, dict[int, dict[str, Any]]] = {v: {} for v in variants}
    for s in summaries:
        runs[s["variant"]][s["seed"]] = s
    return report_of(p2, seeds, variants, runs)


def report_of(p2: Phase2Settings, seeds: tuple[int, ...], variants: tuple[str, ...], runs: dict[str, dict[int, dict[str, Any]]]) -> dict[str, Any]:
    """التقريرُ من التشغيلات: الحكمُ الأول (`verdicts`، كما سُجّل في 2026-10-29) والحكمُ بالتعريفات الثانية (`verdicts_v2`) معاً."""
    verdicts = judge(runs, seeds)
    protocol = {**p2.raw["judge2"], "near_screen": p2.raw["experiment"]["near_screen"]}
    verdicts_v2 = judge_v2(runs, seeds, protocol)
    return {
        "settings": p2.as_dict(),
        "seeds": list(seeds),
        "thresholds": THRESHOLDS,
        "thresholds_v2": THRESHOLDS_V2,
        "verdicts": [asdict(v) for v in verdicts],
        "passed": all(v.passed for v in verdicts if not v.test.startswith(("spec:", "abl:"))),
        "verdicts_v2": [asdict(v) for v in verdicts_v2],
        "passed_v2": bool(verdicts_v2) and all(v.passed for v in verdicts_v2 if not v.test.startswith("v2:abl:")),
        "runs": {v: [runs[v][s] for s in seeds if s in runs[v]] for v in variants},
    }


def judge(runs: dict[str, dict[int, dict[str, Any]]], seeds: tuple[int, ...]) -> list[Verdict]:
    """أحكامُ الخطّة من التشغيلات. المتحكّماتُ الناقصة (تشغيلٌ جزئي) لا تُحكَم."""
    T = THRESHOLDS
    verdicts: list[Verdict] = []

    def col(variant: str, key: str) -> list[float] | None:
        if variant not in runs or not all(s in runs[variant] for s in seeds):
            return None
        return [runs[variant][s][key] for s in seeds]

    plan = runs.get("plan", {})
    if all(s in plan for s in seeds) and seeds:
        ratios = [plan[s]["reach"]["median_ratio"] for s in seeds]
        reached = [plan[s]["reach"]["reached"] for s in seeds]
        verdicts.append(Verdict(
            "2-1", all(r <= T["2-1.reach_ratio_max"] for r in ratios),
            f"وسيطُ (دورات الوصول ÷ مسافة مانهاتن) من ٥–٦ خانات: {_ms(ratios, 2)} (أعلاها {max(ratios):.2f}؛ العتبة ≤ "
            f"{T['2-1.reach_ratio_max']})؛ ونسبةُ ما وصل {_ms(reached, 2)}",
        ))
        comfort = col("plan", "comfort_all")
        for other, key in (("random", "2-1.comfort_over_random_min"), ("onestep", "2-1.comfort_over_onestep_min")):
            base = col(other, "comfort_all")
            if comfort is not None and base is not None:
                gaps = [a - b for a, b in zip(comfort, base, strict=True)]
                verdicts.append(Verdict(
                    "2-1", all(g >= T[key] for g in gaps),
                    f"نسبةُ الوقت وكلُّ الحاجات في نطاق الراحة: المخطِّط {_ms(comfort)} مقابل «{other}» {_ms(base)}؛ الفرق "
                    f"{_ms(gaps)} (أدناه {min(gaps):.3f}؛ العتبة ≥ {T[key]})",
                ))
        severe = col("plan", "severe")
        assert severe is not None
        verdicts.append(Verdict(
            "gate", max(severe) <= T["gate.severe_max"],
            f"وقتُ النقص الشديد بالمخطِّط {_ms(severe)} (أسوأ بذرة {max(severe):.3f}؛ البوّابة ≤ {T['gate.severe_max']})"
            + ("" if max(severe) <= T["gate.severe_max"] else " — تتوقّف المرحلة ويُعدَّل التصميم"),
        ))
        near = [plan[s]["near_screen_quarters"] for s in seeds]
        first, last = [q[0] for q in near], [q[3] for q in near]
        raw_near = runs.get("raw", {})
        ok = all(b <= T["2-3.last_over_first_max"] * a for a, b in zip(first, last, strict=True))
        verdicts.append(Verdict(
            "2-3", ok,
            f"الوقتُ ضمن خليتين من الشاشة: الربعُ الأوّل {_ms(first)} والأخير {_ms(last)} (النسبة "
            f"{_ms([b / a if a > 0 else float('inf') for a, b in zip(first, last, strict=True)], 2)}؛ العتبة ≤ {T['2-3.last_over_first_max']})",
        ))
        if all(s in raw_near for s in seeds):
            raw_last = [raw_near[s]["near_screen_quarters"][3] for s in seeds]
            ok = all(r >= T["2-3.raw_over_ours_min"] * b for r, b in zip(raw_last, last, strict=True))
            verdicts.append(Verdict(
                "2-3", ok,
                f"نسخةُ «المفاجأة الخام» في الربع الأخير {_ms(raw_last)} مقابل نسختنا {_ms(last)} (العتبة ≥ {T['2-3.raw_over_ours_min']} ×)",
            ))
    literal = runs.get("spec", {})
    if seeds and all(s in literal for s in seeds):
        ratios = [literal[s]["reach"]["median_ratio"] for s in seeds]
        verdicts.append(Verdict(
            "spec:2-1", all(r <= T["2-1.reach_ratio_max"] for r in ratios),
            f"للإعلام (المخطِّطُ حرفاً كما كُتب في الخطّة، لا يدخل الأحكام): وسيطُ نسبة الوصول {_ms(ratios, 2)} (أعلاها {max(ratios):.2f})؛ "
            f"ونسبةُ ما وصل {_ms([literal[s]['reach']['reached'] for s in seeds], 2)}",
        ))
        severe_lit = [literal[s]["severe"] for s in seeds]
        comfort_lit = [literal[s]["comfort_all"] for s in seeds]
        base_random = col("random", "comfort_all")
        gaps = [a - b for a, b in zip(comfort_lit, base_random, strict=True)] if base_random is not None else []
        verdicts.append(Verdict(
            "spec:gate", max(severe_lit) <= T["gate.severe_max"],
            f"للإعلام: وقتُ النقص الشديد بالمخطِّط حرفاً {_ms(severe_lit)}؛ ونطاقُ الراحة {_ms(comfort_lit)}"
            + (f"، وفرقُه عن العشوائي {_ms(gaps)}" if gaps else ""),
        ))
    nomem = runs.get("nomem", {})
    if seeds and all(s in nomem for s in seeds) and all(s in plan for s in seeds):
        reach_plan = [plan[s]["reach"]["median_ratio"] for s in seeds]
        reach_none = [nomem[s]["reach"]["median_ratio"] for s in seeds]
        severe_plan, severe_none = [plan[s]["severe"] for s in seeds], [nomem[s]["severe"] for s in seeds]
        comfort_plan, comfort_none = [plan[s]["comfort_all"] for s in seeds], [nomem[s]["comfort_all"] for s in seeds]
        verdicts.append(Verdict(
            "abl:memory", all(a < b for a, b in zip(severe_plan, severe_none, strict=True)),
            f"للإعلام — الإزالة (النسخة ٢ و٣): بلا ذاكرة المكان النقصُ الشديد {_ms(severe_none)} مقابل {_ms(severe_plan)} بها؛ والراحة {_ms(comfort_none)} مقابل "
            f"{_ms(comfort_plan)}؛ ووسيطُ نسبة الوصول {_ms(reach_none, 2)} مقابل {_ms(reach_plan, 2)}؛ ونسبةُ ما وصل "
            f"{_ms([nomem[s]['reach']['reached'] for s in seeds], 2)} مقابل {_ms([plan[s]['reach']['reached'] for s in seeds], 2)}",
        ))
    shoot = runs.get("shoot", {})
    if seeds and all(s in shoot for s in seeds) and all(s in plan for s in seeds):
        severe_plan, severe_shoot = [plan[s]["severe"] for s in seeds], [shoot[s]["severe"] for s in seeds]
        comfort_plan, comfort_shoot = [plan[s]["comfort_all"] for s in seeds], [shoot[s]["comfort_all"] for s in seeds]
        verdicts.append(Verdict(
            "abl:shoot", all(a < b for a, b in zip(severe_plan, severe_shoot, strict=True)),
            f"للإعلام — الإزالة (النسخة ٣): بالرمي العشوائيّ (مخطِّط النسخة ٢) النقصُ الشديد {_ms(severe_shoot)} مقابل {_ms(severe_plan)} بـCEM؛ والراحة {_ms(comfort_shoot)} مقابل "
            f"{_ms(comfort_plan)}؛ ووسيطُ نسبة الوصول {_ms([shoot[s]['reach']['median_ratio'] for s in seeds], 2)} مقابل {_ms([plan[s]['reach']['median_ratio'] for s in seeds], 2)}؛ ونسبةُ ما وصل "
            f"{_ms([shoot[s]['reach']['reached'] for s in seeds], 2)} مقابل {_ms([plan[s]['reach']['reached'] for s in seeds], 2)}",
        ))
    if seeds and all(s in plan and "recall" in plan[s] for s in seeds):
        on, off = [plan[s]["recall"]["on"]["reached"] for s in seeds], [plan[s]["recall"]["off"]["reached"] for s in seeds]
        verdicts.append(Verdict(
            "abl:recall", all(a > b for a, b in zip(on, off, strict=True)),
            f"للإعلام — استعمالُ الذاكرة (النسخة ٣): طعامٌ رآه ثم نُقل إلى موضعٍ لا يراه منه (٤–٨ خطوات)، جائعاً: نسبةُ ما عاد إليه {_ms(on, 2)} بالذاكرة مقابل {_ms(off, 2)} بتعطيلها وقت الاختبار",
        ))
    brk = runs.get("break", {})
    if seeds and all(s in brk for s in seeds):
        sr = [brk[s]["break"]["surprise_ratio"] for s in seeds]
        er = [brk[s]["break"]["eat_ratio"] for s in seeds]
        verdicts.append(Verdict(
            "2-2", all(x >= T["2-2.surprise_ratio_min"] for x in sr),
            f"مفاجأةُ ٢٠٠ دورة بعد T ÷ قبلها: {_ms(sr, 2)} (أدناها {min(sr):.2f}؛ العتبة ≥ {T['2-2.surprise_ratio_min']})",
        ))
        verdicts.append(Verdict(
            "2-2", all(x <= T["2-2.eat_ratio_max"] for x in er),
            f"معدّلُ الأكل في [T+٥٠٠، T+١٠٠٠] ÷ ما قبل T: {_ms(er, 2)} (أعلاها {max(er):.2f}؛ العتبة ≤ {T['2-2.eat_ratio_max']})",
        ))
        frozen = runs.get("frozen", {})
        if all(s in frozen for s in seeds):
            fr = [frozen[s]["break"]["eat_ratio"] for s in seeds]
            verdicts.append(Verdict(
                "abl:2-2", all(f > o for f, o in zip(fr, er, strict=True)),
                f"للإعلام — توقّعُ الخطّة لا عتبتُها (نموذجٌ مجمَّد من T): نسبةُ الأكل {_ms(fr, 2)} مقابل {_ms(er, 2)} بنموذج يتعلّم؛ "
                "يُتوقَّع أن يبقى أعلى",
            ))
    return verdicts


def judge_v2(runs: dict[str, dict[int, dict[str, Any]]], seeds: tuple[int, ...], protocol: dict[str, Any]) -> list[Verdict]:
    """أحكامُ التعريفات الثانية (قسم «المرحلة ٢ — الحكمُ بالتعريفات الثانية» في الخطّة) — بجانب `judge` الأول لا بدلاً منه، وأسماؤها تبدأ بـ`v2:`.

    ما لم يتغيّر يُؤخذ من الحكم الأول نفسِه: ٢–١ بأحكامه الثلاثة وبندُ المفاجأة في ٢–٢. والجديد: البوّابةُ بشرطين (النصف الأخير والتشغيلُ كلُّه)، وتعلّمُ الكسر في ٢–٢
    (أثرُ الأكل المتوقَّع في نموذج العالم عند T وعند T + `effect_after`)، وتجربةُ الملل المضبوطة في ٢–٣. والبذرةُ بمفردها تحكم (لا المتوسّط)، ٥ من ٥.
    """
    T = THRESHOLDS_V2
    verdicts: list[Verdict] = []
    first = judge(runs, seeds)
    verdicts += [Verdict("v2:2-1", v.passed, v.detail) for v in first if v.test == "2-1"]
    surprise = [v for v in first if v.test == "2-2"][:1]
    verdicts += [Verdict("v2:2-2.surprise", v.passed, v.detail) for v in surprise]

    plan, raw, brk, frozen = (runs.get(name, {}) for name in ("plan", "raw", "break", "frozen"))
    have = lambda group: bool(seeds) and all(s in group for s in seeds)  # noqa: E731

    if have(plan):
        last = [plan[s]["severe_last_half"] for s in seeds]
        whole = [plan[s]["severe"] for s in seeds]
        ok = all(a <= T["gate.last_half_max"] and b <= T["gate.whole_max"] for a, b in zip(last, whole, strict=True))
        verdicts.append(Verdict(
            "v2:gate", ok,
            f"النقصُ الشديد في النصف الأخير {_ms(last)} (أسوأ بذرة {max(last):.3f}؛ العتبة ≤ {T['gate.last_half_max']}) وعلى التشغيل كلِّه {_ms(whole)} "
            f"(أسوأ {max(whole):.3f}؛ العتبة ≤ {T['gate.whole_max']})؛ بذرةً بذرة (النصف الأخير / الكلّ): "
            + "، ".join(f"{a:.3f}/{b:.3f}" for a, b in zip(last, whole, strict=True))
            + ("؛ وفي النصف الأخير بحسب الحاجة (طاقة / جديد / تواصل / راحة): " + "، ".join(
                "{:.3f}/{:.3f}/{:.3f}/{:.3f}".format(*(plan[s]["severe_by_need_last_half"][n] for n in ("energy", "novelty", "contact", "rest"))) for s in seeds
            ) if all("severe_by_need_last_half" in plan[s] for s in seeds) else ""),
        ))

    if have(brk) and all("probe" in brk[s] for s in seeds):
        rows = []
        for s in seeds:
            p = brk[s]["probe"]
            ratio = p["ratio"]
            good = p["states"] >= T["2-2.probe_min"] and p["effect_at_T"] is not None and p["effect_at_T"] > 0 and ratio is not None and ratio <= T["2-2.effect_ratio_max"]
            rows.append((s, p["states"], p["effect_at_T"], p["effect_later"], ratio, good))
        verdicts.append(Verdict(
            "v2:2-2.learn", all(r[5] for r in rows),
            f"أثرُ الأكل المتوقَّع (انحرافُ الطاقة، «يأكل» − «يرتاح» على حالات المجسّ) عند T + {protocol['effect_after']} ÷ عند T (العتبة ≤ {T['2-2.effect_ratio_max']}؛ تسقط البذرةُ إن قلّ المجسّ عن "
            f"{T['2-2.probe_min']} حالةً أو كان الأثرُ عند T ≤ ٠): "
            + "؛ ".join(
                f"بذرة {s}: {n} حالة، {_opt(e0)} ← {_opt(e1)}، النسبة {_opt(ratio, 2)} {'✔' if good else '✘'}"
                for s, n, e0, e1, ratio, good in rows
            ),
        ))
        if have(frozen) and all("probe" in frozen[s] for s in seeds):
            fr = [frozen[s]["probe"]["ratio"] for s in seeds]
            verdicts.append(Verdict(
                "v2:abl:2-2", all(r is not None and abs(r - 1.0) < 1e-9 for r in fr),
                "للإعلام — الشاهدُ السالب: النموذجُ المجمَّد من T نسبتُه ١ بتعريفه: " + "، ".join(_opt(r, 6) for r in fr),
            ))

    if have(plan) and have(raw) and all("trials" in plan[s] and "trials" in raw[s] for s in seeds):
        k = int(protocol["compare_window"])
        ours = [np.asarray(plan[s]["trials"]["near_screen"], dtype=np.float64) for s in seeds]
        theirs = [np.asarray(raw[s]["trials"]["near_screen"], dtype=np.float64) for s in seeds]
        ours_all, raw_all = [float(a.mean()) for a in ours], [float(a.mean()) for a in theirs]
        ok_a = all(r >= T["2-3.raw_over_ours_min"] * o for r, o in zip(raw_all, ours_all, strict=True))
        verdicts.append(Verdict(
            "v2:2-3.raw", ok_a,
            f"كسرُ دورات المحاولات المئة ضمن {protocol.get('near_screen', 2)} خلية من الشاشة: «المفاجأة الخام» {_ms(raw_all)} مقابل نسختنا {_ms(ours_all)} "
            f"(العتبة: الخامُ ≥ {T['2-3.raw_over_ours_min']} × نسختنا في كلّ بذرة)؛ بذرةً بذرة (خام/نسختنا): " + "، ".join(f"{r:.3f}/{o:.3f}" for r, o in zip(raw_all, ours_all, strict=True)),
        ))
        head, tail = [float(a[:k].mean()) for a in ours], [float(a[-k:].mean()) for a in ours]
        ratios = [t / h if h > 0 else None for h, t in zip(head, tail, strict=True)]
        ok_b = all(r is not None and r <= T["2-3.last_over_first_max"] for r in ratios)
        verdicts.append(Verdict(
            "v2:2-3.fall", ok_b,
            f"نسختُنا: متوسّطُ آخر {k} محاولة ÷ أوّل {k} (العتبة ≤ {T['2-3.last_over_first_max']}؛ تسقط البذرةُ إن كان الأوّلُ صفراً): أوّل {_ms(head)} وآخر {_ms(tail)}؛ بذرةً بذرة (أوّل ← آخر، النسبة): "
            + "، ".join(f"{h:.3f} ← {t:.3f}، {_opt(r, 2)}" for h, t, r in zip(head, tail, ratios, strict=True)),
        ))
        obj_ours = [float(np.mean(plan[s]["trials"]["near_object"])) for s in seeds]
        obj_raw = [float(np.mean(raw[s]["trials"]["near_object"])) for s in seeds]
        verdicts.append(Verdict(
            "v2:abl:2-3", True,
            f"للإعلام — كسرُ دورات المحاولات ضمن {protocol.get('near_screen', 2)} خلية من الشيء الجديد: نسختنا {_ms(obj_ours)} والخام {_ms(obj_raw)}؛ "
            f"متوسّطُ الإشباع في الدورة: نسختنا {_ms([float(np.mean(plan[s]['trials']['relief'])) for s in seeds], 4)} والخام {_ms([float(np.mean(raw[s]['trials']['relief'])) for s in seeds], 4)}",
        ))
    for name in ABLATIONS:
        group = runs.get(name, {})
        if have(group) and have(plan):
            verdicts.append(Verdict(
                f"v2:abl:{name}", True,
                f"للإعلام — الإزالة «{name}» (النسخة ٤) مقابل المخطِّط الكامل: النقصُ الشديد {_ms([group[s]['severe'] for s in seeds])} مقابل {_ms([plan[s]['severe'] for s in seeds])}؛ "
                f"في النصف الأخير {_ms([group[s]['severe_last_half'] for s in seeds])} مقابل {_ms([plan[s]['severe_last_half'] for s in seeds])}؛ "
                f"الراحة {_ms([group[s]['comfort_all'] for s in seeds])} مقابل {_ms([plan[s]['comfort_all'] for s in seeds])}؛ "
                f"وسيطُ نسبة الوصول {_ms([group[s]['reach']['median_ratio'] for s in seeds], 2)} مقابل {_ms([plan[s]['reach']['median_ratio'] for s in seeds], 2)}",
            ))
    return verdicts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zubair world2", description="تجربةُ المرحلة ٢: عاملُ العالم (نموذجٌ وقيمةٌ وتخطيط)")
    parser.add_argument("--seeds", default=",".join(map(str, SEEDS)), help="المسجَّلة ٠–٤؛ التطوير ≥ ١٠٠")
    parser.add_argument("--steps", type=int, default=None, help="دوراتُ التشغيل (الافتراضي من phase2.toml)")
    parser.add_argument("--db", default=None, help="سجلُّ SQLite لكلّ دورة (يتشظّى لكلّ مهمّةٍ إن تعدّدت العمليات)")
    parser.add_argument("--out", default=None, help="تقريرُ JSON")
    parser.add_argument("--jobs", type=int, default=1, help="عملياتٌ متوازية (النتائجُ لا تتغيّر)")
    parser.add_argument("--settings", default=str(PHASE2_PATH), help="ملفُّ إعدادات المرحلة ٢")
    parser.add_argument("--variants", default=",".join(VARIANTS))
    parser.add_argument("--judge", choices=("both", "1", "2"), default="both", help="أيَّ حكمٍ يُطبع: الأول (2026-10-25) أم بالتعريفات الثانية (2026-10-29) أم كلاهما")
    args = parser.parse_args(argv)
    seeds = tuple(int(s) for s in args.seeds.split(",") if s.strip())
    variants = tuple(v for v in args.variants.split(",") if v.strip())
    report = run_phase2(seeds=seeds, steps=args.steps, db=args.db, jobs=args.jobs, settings_path=args.settings, variants=variants)
    if args.judge in ("both", "1"):
        for verdict in report["verdicts"]:
            print(f"{'✔' if verdict['passed'] else '✘'} {verdict['test']}  {verdict['detail']}")
        print("نجحت كلُّها (الحكم الأول)" if report["passed"] else "سقط بعضُها (الحكم الأول) — يُسجَّل كما هو")
    if args.judge in ("both", "2"):
        for verdict in report["verdicts_v2"]:
            print(f"{'✔' if verdict['passed'] else '✘'} {verdict['test']}  {verdict['detail']}")
        print("نجحت كلُّها (التعريفات الثانية)" if report["passed_v2"] else "سقط بعضُها (التعريفات الثانية) — يُسجَّل كما هو")
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=_plain), encoding="utf-8")
    return 0 if (report["passed_v2"] if args.judge == "2" else report["passed"]) else 1


def _plain(value: object) -> object:
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"لا يُكتب {type(value).__name__} في التقرير")


if __name__ == "__main__":
    sys.exit(main())
