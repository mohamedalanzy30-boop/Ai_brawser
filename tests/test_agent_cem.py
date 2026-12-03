"""مخطِّطُ CEM (النسخة ٣ من تصميم المرحلة ٢، قرار صاحب المشروع 2026-10-29): طريقةُ الإنتروبيا المتقاطعة بدل الرمي العشوائيّ الصرف.

ما يُحرَس هنا (والمخطِّطُ لا يعرف النموذجَ ولا القيمة إلا دالّتين، فيُختبَر على عالمٍ لعبةٍ بنموذجٍ معروف):
 ١) **يجد ما يخطئه الرميُ بالميزانية نفسها**: بلوغُ هدفٍ يحتاج ستَّ خطواتٍ متتالية من اثنتي عشرة، ٧⁸ تسلسلاً ممكناً — CEM يبلغه دائماً والرميُ بـ١٢٨ تسلسلاً نادراً.
 ٢) **الميزانيةُ بالضبط**: `rounds × sequences` تسلسلاً متخيَّلاً في الدورة (والرميُ `sequences`)، وهي ما يُقاس به زمنُ الدورة.
 ٣) **التوزيعُ سليم**: صفوفُه توزيعاتٌ (مجموعُها ١، وحدُّها الأدنى `floor/A`)، ويبدأ منتظماً بعد النسيان، ويُبذَر في الدورة التالية من حلّ هذه مزاحاً خطوة.
 ٤) **الفعلُ المنفَّذ أوّلُ فعلٍ من أفضل ما قُيِّم**: لا من آخر جولة، ولا يُفقَد تسلسلٌ أحسن وجدته جولةٌ سابقة.
 ٥) **مفتاحُ الإطفاء**: `method = "shoot"` يعيد الرميَ حرفاً (النسخةُ ٢)، والمتغيّراتُ `shoot` و`spec` و`onestep` تُغلق CEM وحدَه.
 ٦) **الإعداداتُ المثبَّتة** في `phase2.toml` (النسخة ٣).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from zubair.brain.agent.planner import Planner
from zubair.brain.agent.spec import DriveSpec, PlannerSpec
from zubair.lab.phase2 import VARIANTS, variant_spec
from zubair.lab.settings import load_phase2

TARGET, CAP, HORIZON, ACTIONS = 6, 12, 8, 7
UNIT = 0.1  # خطوةٌ واحدة في الحسّ (فلا يقصّ المخطِّطُ الحسَّ المتخيَّل عند ±١٫٥)
DRIVE = DriveSpec(*(np.array([v], dtype=np.float64) for v in (0.0, 1.0, 1.0, -1.0, 1.0)))


def toy_step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """عالمٌ خطّيّ: الفعلُ ٠ يمشي +١ والفعلُ ١ يمشي −١ وغيرُهما يبقى، والانحرافُ −|الهدف − الموضع|: فالدافعُ يهبط بالاقتراب من الهدف (الموضعُ بوحدة ٠٫١ في الحسّ)."""
    p = sense[:, 0] + UNIT * np.where(actions == 0, 1.0, np.where(actions == 1, -1.0, 0.0))
    nxt = sense.copy()
    nxt[:, 0] = p
    return nxt, (-np.abs(TARGET * UNIT - p)[:, None]).astype(np.float32)


def toy_leaf(sense: np.ndarray, dev: np.ndarray) -> np.ndarray:
    return np.zeros(len(sense))


def base(**over) -> PlannerSpec:
    spec = PlannerSpec(sequences=32, horizon=HORIZON, epsilon=0.0, epsilon_start=0.0, epsilon_decay=0, warm=0, mutate=0.0, mix=0.0)
    return replace(spec, **over)


def planner(spec: PlannerSpec, seed: int) -> Planner:
    return Planner(spec, 0.95, DRIVE, toy_step, toy_leaf, ACTIONS, seed=seed)


#: «قفلٌ» من ثمانية أفعال: كلُّ خطوةٍ تُصيب فعلَها المطلوب تُنقص الدافعَ ٠٫١ (والخطوةُ تعلم رقمَها من الحسّ). يُخطئ الرميُ (٧⁸ تسلسلاً) إصابةَ القفل كلِّه ويصيب بعضَه،
#: وCEM يضيّق توزيعَ كلّ خطوةٍ نحو إصابتها جولةً بعد جولة — وهذا ما يفترق فيه البحثان بميزانيةٍ واحدة.
LOCK = np.array([3, 1, 4, 1, 5, 2, 6, 5])


def lock_step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    k = np.clip(np.rint(sense[:, 1] / UNIT).astype(int), 0, HORIZON - 1)
    nxt = sense.copy()
    nxt[:, 1] += UNIT
    return nxt, (dev + UNIT * (actions == LOCK[k])[:, None]).astype(np.float32)


def lock_planner(spec: PlannerSpec, seed: int) -> Planner:
    return Planner(spec, 0.95, DRIVE, lock_step, toy_leaf, ACTIONS, seed=seed)


LOCK_SENSE, LOCK_DEV = np.zeros(2, dtype=np.float32), np.array([-0.8], dtype=np.float32)


def lock_matches(spec: PlannerSpec, trials: int = 30) -> np.ndarray:
    """كم خطوةً من القفل أصابتها الخطّةُ التي اختارها المخطِّطُ، في `trials` محاولةٍ ببذورٍ مختلفة."""
    out = []
    for seed in range(trials):
        pl = lock_planner(spec, seed)
        pl.plan(LOCK_SENSE, LOCK_DEV)
        assert pl.last_plan is not None
        out.append(int((pl.last_plan == LOCK).sum()))
    return np.array(out)


# ————— ١) يجد ما يخطئه الرمي —————


def test_CEM_يصيب_من_القفل_ما_لا_يصيبه_الرميُ_بالميزانية_نفسها() -> None:
    cem = lock_matches(base(method="cem", rounds=4))  # ٤ × ٣٢ = ١٢٨ تسلسلاً
    shoot = lock_matches(base(method="shoot", sequences=128))  # الميزانيةُ نفسُها رمياً
    legacy = lock_matches(base(method="shoot", sequences=32))  # مخطِّط النسخة ٢
    assert cem.mean() >= 5.3 and shoot.mean() <= 4.6 and legacy.mean() <= 4.2, (cem.mean(), shoot.mean(), legacy.mean())
    assert cem.min() > shoot.mean(), "وأسوأُ محاولةٍ لـCEM أحسنُ من متوسّط الرمي"


def test_CEM_يرفع_درجة_أفضل_تسلسلٍ_جولةً_بعد_جولة() -> None:
    """بجولةٍ واحدة هو رميٌ؛ ولكلّ جولةٍ زائدة يتقارب التوزيعُ إلى ما درجتُه أعلى — فأفضلُ درجةٍ بأربع جولاتٍ أعلى منها بجولة، ولا تتجاوز الأمثل (القفلَ كلَّه)."""
    best = []
    for rounds in (1, 4):
        scores = []
        for seed in range(20):
            pl = lock_planner(base(method="cem", rounds=rounds), seed)
            pl.plan(LOCK_SENSE, LOCK_DEV)
            assert pl.last_scores is not None
            scores.append(pl.last_scores.max())
        best.append(float(np.mean(scores)))
    ideal = lock_planner(base(), 0)._score(LOCK[None, :], LOCK_SENSE, LOCK_DEV)[0]
    assert best[0] < best[1] <= ideal + 1e-9, (best, ideal)


# ————— ٢) الميزانية —————


@pytest.mark.parametrize(("rounds", "sequences"), [(1, 32), (2, 64), (4, 32), (3, 42)])
def test_ميزانيةُ_الدورة_rounds_في_sequences_بالضبط(rounds: int, sequences: int) -> None:
    pl = planner(base(method="cem", rounds=rounds, sequences=sequences), 1)
    sense, dev = np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32)
    for k in range(1, 4):
        pl.plan(sense, dev)
        assert pl.evaluated == k * rounds * sequences


def test_الرميُ_يقيّم_sequences_تسلسلاً_في_الدورة() -> None:
    pl = planner(base(method="shoot", sequences=32, rounds=4), 1)  # rounds لا أثرَ لها في الرمي
    pl.plan(np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32))
    assert pl.evaluated == 32


# ————— ٣) التوزيع —————


def test_صفوفُ_التوزيع_توزيعاتٌ_وحدُّها_الأدنى_floor_على_عدد_الأفعال() -> None:
    spec = base(method="cem", rounds=4, floor=0.08)
    pl = planner(spec, 3)
    for _ in range(5):
        pl.plan(np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32))
        probs = pl._probs
        assert probs is not None and probs.shape == (HORIZON, ACTIONS)
        assert np.allclose(probs.sum(axis=1), 1.0)
        assert probs.min() >= spec.floor / ACTIONS - 1e-12, "لا ينهار التوزيعُ إلى فعلٍ واحد"


def test_يبدأ_منتظماً_بعد_النسيان_ويُبذَر_من_الحلّ_مزاحاً_خطوة() -> None:
    spec = base(method="cem", rounds=4, floor=0.1)
    pl = planner(spec, 3)
    uniform = np.full((HORIZON, ACTIONS), 1.0 / ACTIONS)
    assert np.allclose(pl._initial_probs(), uniform), "أوّلُ دورة"
    pl.plan(np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32))
    solved = pl._probs
    assert solved is not None
    seeded = pl._initial_probs()
    shifted = (1.0 - spec.floor) * np.concatenate((solved[1:], uniform[:1])) + spec.floor / ACTIONS
    assert np.allclose(seeded, shifted), "الدورةُ التالية تبدأ من حلّ هذه مزاحاً"
    assert np.allclose(seeded[-1], uniform[0]), "وآخرُ خطوةٍ منتظمة"
    pl.last_plan = None  # ما يفعله العاملُ بعد فعلٍ عشوائيّ أو في عالمٍ جديد
    assert np.allclose(pl._initial_probs(), uniform), "ونسيانُ الخطّة ينسى التوزيع"


def test_السحبُ_يتبع_التوزيع_الفئوي_لكلّ_خطوة() -> None:
    pl = planner(base(method="cem"), 5)
    probs = np.full((HORIZON, ACTIONS), 0.01 / (ACTIONS - 1))
    probs[:, 2] = 0.99
    probs[3] = np.full(ACTIONS, 1.0 / ACTIONS)
    seqs = pl._draw(probs, 4000)
    assert seqs.shape == (4000, HORIZON) and seqs.min() >= 0 and seqs.max() < ACTIONS
    assert (seqs[:, 0] == 2).mean() > 0.97
    assert abs((seqs[:, 3] == 2).mean() - 1.0 / ACTIONS) < 0.03, "والخطوةُ المنتظمة تبقى منتظمة"


def test_النخبةُ_تُختار_بترتيبٍ_مستقرّ_عند_تعادل_الدرجات() -> None:
    """حين تتعادل درجاتُ التسلسلات كلُّها فالنخبةُ آخرُ `keep` تسلسلاً بترتيب السحب (ترتيبٌ مستقرّ) — لا ما تختاره numpy لمعالج الجهاز: بذلك يتكرّر التشغيلُ على الأجهزة."""
    spec = base(method="cem", rounds=1, elite=0.25, smooth=0.5, floor=0.05)
    fixed = np.random.default_rng(9).integers(0, ACTIONS, size=(32, HORIZON))

    class Fixed(Planner):
        __slots__ = ()

        def _draw(self, probs: np.ndarray, n: int) -> np.ndarray:
            return fixed.copy()

    def flat_step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return sense.copy(), dev.copy()  # لا شيءَ يتغيّر ← الدرجاتُ كلُّها صفرٌ فتتعادل

    pl = Fixed(spec, 0.95, DRIVE, flat_step, toy_leaf, ACTIONS, seed=1)
    pl.plan(np.array([0.0], dtype=np.float32), np.array([-0.5], dtype=np.float32))
    keep = max(2, round(32 * spec.elite))
    freq = np.stack([np.bincount(fixed[-keep:, k], minlength=ACTIONS) for k in range(HORIZON)]) / keep
    expect = (1 - spec.floor) * (spec.smooth / ACTIONS + (1 - spec.smooth) * freq) + spec.floor / ACTIONS
    assert pl._probs is not None and np.allclose(pl._probs, expect)


# ————— ٤) الفعلُ المنفَّذ —————


def test_الفعلُ_أوّلُ_فعلٍ_من_أفضل_ما_قُيِّم_في_الجولات_كلِّها() -> None:
    pl = planner(base(method="cem", rounds=4), 7)
    sense, dev = np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32)
    action = pl.plan(sense, dev)
    assert pl.last_plan is not None and action == int(pl.last_plan[0])
    # درجةُ الخطّة المحفوظة هي أعلى ما قيّمته الجولاتُ (تُعاد حسابُها بالدالّة نفسها)
    rescored = pl._score(pl.last_plan[None, :], sense, dev)[0]
    assert rescored == pytest.approx(pl.last_scores.max(), abs=1e-9) or rescored >= pl.last_scores.max() - 1e-9


def test_البذرةُ_نفسها_تعطي_الخطّة_نفسها() -> None:
    sense, dev = np.array([2.0], dtype=np.float32), np.array([-0.4], dtype=np.float32)
    runs = []
    for _ in range(2):
        pl = planner(base(method="cem", rounds=4), 11)
        runs.append([pl.plan(sense, dev) for _ in range(3)])
    assert runs[0] == runs[1]


def test_تسلسلاتٌ_معطاة_تتجاوز_البحث_فتُقيَّم_كما_هي_بأيّ_طريقة() -> None:
    seqs = np.array([[0] * HORIZON, [1] * HORIZON, [5] * HORIZON])
    sense, dev = np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32)
    chosen = []
    for method in ("shoot", "cem"):
        pl = planner(base(method=method, rounds=4, sequences=3), 1)
        chosen.append(pl.plan(sense, dev, sequences=seqs))
        assert pl.evaluated == 3, "لا بحثَ: ثلاثةٌ فقط"
    assert chosen == [0, 0]


# ————— ٥) مفتاحُ الإطفاء والمتغيّرات —————


def test_الرميُ_بلا_CEM_هو_النسخةُ_٢_حرفاً() -> None:
    """`method = "shoot"` (الافتراضيّ في `PlannerSpec`) لا يمسّ العشوائيةَ ولا الترتيب: السحبُ نفسُه (`integers`) والبذرُ من الخطّة السابقة نفسُه."""
    spec = base(sequences=32)
    assert spec.method == "shoot" and spec.rounds == 1 and spec.first == 0.0
    pl = planner(spec, 4)
    assert np.array_equal(pl.sample(), np.random.default_rng(4).integers(0, ACTIONS, size=(32, HORIZON)))
    # وبذرُ الخطّة السابقة (warm) كما كان: أوّلُ التسلسلات المبذورة هو الخطّةُ مزاحةً خطوةً بلا تعديل
    warm = planner(replace(spec, warm=16, mutate=0.25), 4)
    warm.last_plan = np.array([0, 1, 2, 3, 4, 5, 6, 0])
    assert np.array_equal(warm.sample()[0][:-1], warm.last_plan[1:])
    # ولا يمسّ CEM حالةَ الرمي: بلا `_probs` بعد خطط الرمي
    pl.plan(np.array([0.0], dtype=np.float32), np.array([-0.6], dtype=np.float32))
    assert pl._probs is None and pl.evaluated == 32


def test_المتغيّرات_تُغلق_CEM_وحده_وتبقى_الذاكرةُ_والباقي() -> None:
    p2 = load_phase2()
    full = p2.agent
    assert full.planner.method == "cem" and full.planner.rounds * full.planner.sequences <= 4 * 32
    assert {"plan", "shoot", "spec", "onestep"} <= set(VARIANTS)
    shoot = variant_spec(full, "shoot", p2.raw.get("spec_planner"), p2.raw.get("shoot_planner"))
    spec = variant_spec(full, "spec", p2.raw.get("spec_planner"), p2.raw.get("shoot_planner"))
    onestep = variant_spec(full, "onestep", p2.raw.get("spec_planner"), p2.raw.get("shoot_planner"))
    assert shoot.planner.method == "shoot" and shoot.planner.rounds == 1 and shoot.planner.sequences == 32
    assert shoot.planner.warm == full.planner.warm and shoot.planner.first == full.planner.first, "امتدادات النسخة ٢ كما هي: الفرقُ في البحث وحده"
    assert shoot.memory == full.memory and shoot.value == full.value and shoot.replay == full.replay
    assert spec.planner.method == "shoot" and spec.planner.warm == 0 and spec.planner.mix == 0.0 and spec.planner.first == 0.0, "الخطّة حرفاً"
    assert onestep.planner.method == "shoot" and onestep.planner.horizon == 1


def test_إعداداتُ_CEM_في_النسخة_٣_باقيةٌ_في_النسخة_٤() -> None:
    p2 = load_phase2()
    pl = p2.agent.planner
    assert p2.version == 4
    assert (pl.method, pl.rounds, pl.sequences, pl.horizon) == ("cem", 4, 32, 8)
    assert (pl.elite, pl.smooth, pl.floor) == (0.25, 0.5, 0.05)
    assert pl.rounds * pl.sequences == 4 * 32, "ميزانيةُ الدورة أربعةُ أضعاف النسخة ٢ (٣٢)"
