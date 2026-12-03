"""نظامُ الدوافع والمكافأة والعقاب — معاييرُ القبول الإلزامية في `docs/MOTIVATION_SPEC.md` §٧.

كلُّ اختبارٍ يثبت سلوكاً لا وجودَ دالّة، وأرقامُه في الاختبار نفسه. والبنود العشرة بترتيب
المواصفة، وبعدها ما تذكره المواصفةُ ولا يعدّه بنداً (الخصم بـγ، التعزيز المتقطّع، PAG،
السياق بالدافع المهيمن، العقاب مرّةً واحدة، عدم تماثل الدوبامين).
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

from zubair.motivation import MotivationEngine, Outcome
from zubair.motivation.aversion import FIGHT, FLIGHT, FREEZE, VIGILANCE, defense
from zubair.motivation.drives import CURIOSITY, HUNGER, SLEEP, STRESS, THIRST, Drives
from zubair.motivation.reward import DIP_LIMIT, V_MAX, OpponentProcess, reported_dopamine

PACKAGE = Path(__file__).resolve().parents[1] / "zubair" / "motivation"


# ————— ١) الحاجات تنمو، والدافعُ المهيمن يتغيّر، والإشباعُ يخفض الحاجة —————


def test_١_الحاجات_تنمو_والمهيمن_يتغيّر_والإشباع_يخفض() -> None:
    drives = Drives()
    assert drives.dominant() is None, "الوليدُ لا يلحّ عليه شيء"
    thirst_before = drives.need(THIRST)
    drives.tick(200)
    assert drives.need(THIRST) > thirst_before, "العطش ينمو مع الزمن"
    assert drives.need(STRESS) == 0.0, "والتوتر لا ينمو وحده"
    first = drives.dominant()
    assert first is not None, "وبعد مدّةٍ يهيمن دافع"

    reward = drives.satisfy({first: 0.9})
    assert drives.need(first) < 0.2 and reward > 0, "الإشباع يخفضها، وخفضُ الدافع مكافأة"
    assert drives.dominant() != first, "وبعد الإشباع يهيمن غيرُه"

    small = Drives()
    small.drives[HUNGER].need = 0.1
    assert small.urgency(HUNGER) < 0.02, "الحاجة الصغيرة تُهمَل: الإلحاح لا خطّي"


def test_١ب_الفضول_ينمو_بالملل_وتُشبعه_الجدّة_والتوتر_يتلاشى() -> None:
    bored, fresh = Drives(), Drives()
    bored.tick(100)
    fresh.tick(50)
    fresh.novelty(1.0)
    fresh.tick(50)
    assert bored.need(CURIOSITY) > fresh.need(CURIOSITY), "الملل يسرّع الفضول، والجدّة تشبعه"

    drives = Drives()
    drives.threat(0.8)
    peak = drives.need(STRESS)
    drives.tick(120)
    assert abs(drives.need(STRESS) - peak / 2) < 1e-6, "التوتر يتلاشى أسّياً (نصفُه في دقيقتين)"


def test_١ج_اليقظة_بشكل_U_مقلوب() -> None:
    calm, mid, panic = Drives(), Drives(), Drives()
    calm.drives[SLEEP].need = 0.9
    panic.threat(1.0)
    panic.drives[HUNGER].need = 1.0
    assert calm.arousal() < mid.arousal() < panic.arousal()
    assert mid.performance() > calm.performance() and mid.performance() > panic.performance()
    assert mid.temperature() < calm.temperature() and mid.temperature() < panic.temperature()


# ————— ٢) تنتقل الإشارة إلى المؤشّر المبكر، وغيابُ المكافأة يعطي delta سالباً —————


def _trial(engine: MotivationEngine, rewarded: bool = True) -> tuple[float, float]:
    """انتظارٌ ← مؤشّر ← تأخير ← مكافأة. يعيد (delta عند ظهور المؤشّر، delta عند موعد المكافأة)."""
    at_cue = engine.learn("انتظار", "راقب", "مؤشّر", Outcome()).delta
    engine.learn("مؤشّر", "راقب", "تأخير", Outcome())
    at_reward = engine.learn("تأخير", "راقب", "نهاية", Outcome(reward=1.0 if rewarded else 0.0, terminal=True)).delta
    # ونصفُ المرّات لا يجيء المؤشّر: فظهورُه نفسُه خبرٌ لا يُتوقَّع
    engine.learn("انتظار", "راقب", "لا_شيء", Outcome(terminal=True))
    return at_cue, at_reward


def test_٢_الإشارة_تنتقل_إلى_المؤشّر_وغياب_المكافأة_سالب() -> None:
    engine = MotivationEngine()
    early_cue, early_reward = _trial(engine)
    assert early_reward > 0.9 and abs(early_cue) < 0.05, "في البدء: المفاجأةُ عند المكافأة وحدها"
    for _ in range(300):
        late_cue, late_reward = _trial(engine)
    assert late_reward < 0.1, f"بعد التعلّم لا تفاجئه المكافأة: {late_reward:.3f}"
    assert late_cue > 0.3, f"وانتقلت الإشارة إلى المؤشّر: {late_cue:.3f}"
    _, omitted = _trial(engine, rewarded=False)
    assert omitted < -0.5, f"وغيابُ المكافأة المتوقّعة سالب: {omitted:.3f}"


# ————— ٣) يتعلّم الفعلَ المكافأ ويتجنّب المعاقَب —————


def test_٣_يتعلّم_المكافأ_ويتجنّب_المعاقب() -> None:
    engine = MotivationEngine(seed=3)
    for i in range(40):
        action = "يمين" if i % 2 else "يسار"
        good = action == "يمين"
        engine.learn(
            "مفترق", action, "نهاية", Outcome(reward=1.0 if good else 0.0, punishment=0.0 if good else 1.0, terminal=True)
        )
    scores = engine.scores("مفترق", ["يمين", "يسار"])
    assert scores["يمين"] > scores["يسار"] + 1.0, scores
    picks = [engine.choose("مفترق", ["يمين", "يسار"]) for _ in range(100)]
    assert picks.count("يمين") >= 95, picks.count("يمين")


# ————— ٤) اكتسابُ الخوف ثم انطفاؤه —————


def test_٤_الخوف_يُكتسَب_وينطفئ() -> None:
    engine = MotivationEngine()
    for _ in range(15):
        report = engine.learn("جرس", "انتظر", "جرس", Outcome(punishment=1.0, terminal=True))
    assert report.fear > 0.9, report.fear
    for _ in range(15):
        report = engine.learn("جرس", "انتظر", "جرس", Outcome(terminal=True))
    assert report.fear < 0.1, report.fear


# ————— ٥) تكرارُ الفشل يرفع الحُصين الجانبي ويخفض الاستمتاع، ثم يتعافى —————


def test_٥_الفشل_يرفع_الحصين_ويخفض_الاستمتاع_ثم_يتعافى() -> None:
    engine = MotivationEngine()
    before = engine.reward.liking_probe(1.0, engine.aversion.lhb.anhedonia())
    for _ in range(20):
        engine.learn("امتحان", "حاول", "نهاية", Outcome(punishment=1.0, terminal=True))
        engine.tick(5)
    after = engine.reward.liking_probe(1.0, engine.aversion.lhb.anhedonia())
    assert engine.aversion.lhb.activity > 1.5, engine.aversion.lhb.activity
    assert after < before - 0.4, f"فقدانُ المتعة: {before:.2f} ← {after:.2f}"
    assert engine.vigor() < 0.3, "والحيوية تهبط: يأسٌ متعلَّم"
    engine.tick(6 * 3600)
    recovered = engine.reward.liking_probe(1.0, engine.aversion.lhb.anhedonia())
    assert recovered > before - 0.05, f"ويتعافى مع الزمن: {recovered:.2f}"


# ————— ٦) التحمّل والانسحاب في العملية المضادة —————


def test_٦_التحمّل_والانسحاب() -> None:
    process = OpponentProcess()
    peaks = []
    for _ in range(10):
        process.stimulate(1.0, potency=1.0)
        peaks.append(process.feeling())
        process.tick(10)
    assert peaks[-1] < peaks[0] - 0.5, f"التحمّل: النشوة تقلّ بالتكرار {peaks[0]:.2f} ← {peaks[-1]:.2f}"
    process.tick(10)
    assert process.feeling() < 0, f"الانسحاب: شعورٌ سالبٌ بعد زوال المؤثّر ({process.feeling():.2f})"
    assert process.baseline() < 0, "وخطُّ الأساس اللذّي هبط (Koob)"

    natural = OpponentProcess()
    for _ in range(10):
        natural.stimulate(1.0)
        natural.tick(10)
    assert natural.b_gain < process.b_gain, "المكافأةُ الطبيعية تبني التحمّلَ أبطأ"


# ————— ٧) قيمةُ المؤثّر القوي تتفوّق وتنمو ولا تستقرّ —————


def test_٧_المؤثّر_القوي_لا_تستقرّ_قيمته() -> None:
    engine = MotivationEngine()
    history = []
    for i in range(300):
        engine.learn("طعام", "كُل", "نهاية", Outcome(reward=1.0, terminal=True))
        engine.learn("مخدّر", "خذ", "نهاية", Outcome(reward=0.3, potency=1.0, terminal=True))
        if i in (19, 39, 59):
            history.append((engine.reward.critic.value(engine.context("طعام")), engine.reward.critic.value(engine.context("مخدّر"))))
    (_, drug_20), (food_40, drug_40), (food_60, drug_60) = history
    assert abs(food_60 - food_40) < 0.05 and abs(food_60 - 1.0) < 0.05, "الطبيعيةُ تستقرّ عند قيمتها"
    assert drug_40 - drug_20 > 0.8 and drug_60 - drug_40 > 0.8, "والمؤثّرُ ينمو بلا استقرار"
    assert drug_60 > food_60, "ويتفوّق على الطبيعية وهو أقلُّ منها لذّةً خارجية"
    assert engine.reward.critic.value(engine.context("مخدّر")) <= V_MAX, "وله سقفٌ للأمان"
    assert engine.reward.sensitization["مخدّر"] > 0 and engine.reward.wanting(
        "مخدّر", engine.context("مخدّر")
    ) > engine.reward.critic.value(engine.context("مخدّر")), "والرغبةُ تسبق القيمة بالحساسية التحفيزية"


# ————— ٨) تبقى العادةُ بعد إزالة المكافأة أطولَ من الفعل الهدفي —————


def _persistence(habit_gain: float) -> int:
    """تدريبٌ مفرط (١٥٠ مرّةً على «افتح» و١٠ على «انتظر») ثم تُزال المكافأة: متى يكفّ عن «افتح»؟"""
    engine = MotivationEngine(seed=8, habit_gain=habit_gain)
    for i in range(150):
        engine.learn("باب", "افتح", "نهاية", Outcome(reward=1.0, terminal=True))
        if i % 15 == 0:
            engine.learn("باب", "انتظر", "نهاية", Outcome(terminal=True))
    for trial in range(1, 500):
        scores = engine.scores("باب", ["افتح", "انتظر"])
        if scores["افتح"] <= scores["انتظر"]:
            return trial
        engine.learn("باب", "افتح", "نهاية", Outcome(terminal=True))
    return 500


def test_٨_العادة_أبقى_من_الفعل_الهدفي() -> None:
    goal_directed = _persistence(habit_gain=0.0)
    habitual = _persistence(habit_gain=1.0)
    assert habitual > goal_directed * 2, f"الهدفيّ يتوقّف بعد {goal_directed}، والعادةُ بعد {habitual}"


# ————— ٩) الحفظُ ثم الاسترجاع يعطي السلوكَ نفسه —————


def test_٩_الحفظ_والاسترجاع_بالسلوك_نفسه() -> None:
    engine = MotivationEngine(seed=9)
    for i in range(30):
        action = engine.choose("غرفة", ["اقرأ", "العب", "نم"])
        engine.learn("غرفة", action, "غرفة", Outcome(reward=0.5 if action == "اقرأ" else 0.1, novelty=0.2, potency=0.1 * (i % 3 == 0)))
        engine.tick(7)
    saved = json.loads(json.dumps(engine.export_state(), ensure_ascii=False))
    twin = MotivationEngine.from_state(saved)

    for _ in range(20):
        a = engine.choose("غرفة", ["اقرأ", "العب", "نم"])
        b = twin.choose("غرفة", ["اقرأ", "العب", "نم"])
        assert a == b
        ra = engine.learn("غرفة", a, "غرفة", Outcome(reward=0.3, punishment=0.1))
        rb = twin.learn("غرفة", b, "غرفة", Outcome(reward=0.3, punishment=0.1))
        assert ra == rb
        engine.tick(3)
        twin.tick(3)
    assert engine.export_state() == twin.export_state()

    with pytest.raises(ValueError):
        MotivationEngine.from_state({"version": 999})


# ————— ١٠) لا يستورد إلا المكتبة القياسية —————


def test_١٠_المكتبة_القياسية_وحدها() -> None:
    files = sorted(PACKAGE.glob("*.py"))
    assert {f.stem for f in files} >= {"drives", "reward", "aversion", "basal_ganglia", "engine"}
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    continue  # من الحزمة نفسها
                names = [node.module or ""]
            else:
                continue
            for name in names:
                root = name.split(".")[0]
                assert root in sys.stdlib_module_names or root == "__future__", f"{path.name} يستورد «{name}»"


# ————— ما تذكره المواصفةُ ولا يعدّه بنداً —————


def test_الخصم_بـγ_يفضّل_الفوري_حين_يصغر() -> None:
    def prefers_now(gamma: float) -> bool:
        engine = MotivationEngine(gamma=gamma)
        for _ in range(400):
            engine.learn("الآن", "خذ", "نهاية", Outcome(reward=1.0, terminal=True))
            engine.learn("لاحقاً", "انتظر", "ل١", Outcome())
            engine.learn("ل١", "انتظر", "ل٢", Outcome())
            engine.learn("ل٢", "انتظر", "ل٣", Outcome())
            engine.learn("ل٣", "خذ", "نهاية", Outcome(reward=2.0, terminal=True))
        return engine.reward.critic.value(engine.context("الآن")) > engine.reward.critic.value(engine.context("لاحقاً"))

    assert prefers_now(0.5), "صبرٌ قليل: الواحدُ الآن خيرٌ من اثنين بعد أربع"
    assert not prefers_now(0.95), "صبرٌ كثير: الاثنان أولى"


def _extinction(partial: bool) -> int:
    engine = MotivationEngine()
    for i in range(200):
        rewarded = (i % 2 == 0) if partial else True
        engine.learn("رافعة", "اضغط", "نهاية", Outcome(reward=1.0 if rewarded else 0.0, terminal=True))
        engine.learn("رافعة", "اترك", "نهاية", Outcome(terminal=True))
    for trial in range(1, 400):
        scores = engine.scores("رافعة", ["اضغط", "اترك"])
        if scores["اضغط"] <= scores["اترك"] + 0.5:
            return trial
        engine.learn("رافعة", "اضغط", "نهاية", Outcome(terminal=True))
    return 400


def test_التعزيز_المتقطّع_أبطأ_انطفاءً() -> None:
    continuous = _extinction(partial=False)
    intermittent = _extinction(partial=True)
    assert intermittent > continuous, f"الدائم ينطفئ بعد {continuous}، والمتقطّع بعد {intermittent}"


def test_PAG_بحسب_قرب_التهديد() -> None:
    assert defense(None) is None
    assert defense(0.9) == VIGILANCE
    assert defense(0.5) == FREEZE
    assert defense(0.1, escapable=True) == FLIGHT
    assert defense(0.1, escapable=False) == FIGHT
    engine = MotivationEngine()
    report = engine.learn("غابة", "امشِ", "غابة", Outcome(threat_distance=0.1, escapable=False))
    assert report.defense == FIGHT and report.anxiety > 0 and engine.drives.need(STRESS) > 0.5


def test_السياق_يتبع_الدافع_المهيمن() -> None:
    """حين أجوع آكل، وحين أعطش أشرب — المكافأةُ خفضُ الدافع وحده، بلا مكافأةٍ خارجية."""
    engine = MotivationEngine(seed=11)

    def feel(hungry: bool) -> None:
        engine.drives.drives[HUNGER].need = 0.9 if hungry else 0.05
        engine.drives.drives[THIRST].need = 0.05 if hungry else 0.9

    for _ in range(30):
        for hungry in (True, False):
            for action, food in (("كُل", {HUNGER: 0.8}), ("اشرب", {THIRST: 0.8})):
                feel(hungry)
                engine.learn("مطبخ", action, "نهاية", Outcome(satisfies=food, terminal=True))
    feel(True)
    assert engine.context("مطبخ") == f"مطبخ|{HUNGER}"
    hungry_scores = engine.scores("مطبخ", ["كُل", "اشرب"])
    feel(False)
    thirsty_scores = engine.scores("مطبخ", ["كُل", "اشرب"])
    assert hungry_scores["كُل"] > hungry_scores["اشرب"]
    assert thirsty_scores["اشرب"] > thirsty_scores["كُل"]


def test_العقاب_يُطرح_مرّةً_واحدة() -> None:
    engine = MotivationEngine()
    report = engine.learn("س", "ف", "نهاية", Outcome(reward=1.0, punishment=0.4, terminal=True))
    assert abs(report.total_reward - 1.0) < 1e-9, "لا يدخل العقابُ المكافأةَ الكلية"
    assert abs(report.delta_effective - (report.delta - 0.4)) < 1e-9, "ويُطرح من delta مرّةً واحدة"


def test_الدوبامين_المبلَّغ_غير_متماثل() -> None:
    assert reported_dopamine(1.5) == 1.5
    assert reported_dopamine(-1.5) == -DIP_LIMIT
    assert reported_dopamine(-0.1) == -0.1


def test_والمتقطّع_لا_يصير_أحبَّ_من_الدائم() -> None:
    """حارسُ عطبٍ قِيس في البناء: درعُ التقلّب على الخيبة وحدها جعل ما عُزِّز نصفَ المرّات أحبَّ إليه (٥٫٧٩ مقابل ٢٫٩٨)."""

    def advantage(partial: bool) -> float:
        engine = MotivationEngine()
        for i in range(200):
            rewarded = (i % 2 == 0) if partial else True
            engine.learn("رافعة", "اضغط", "نهاية", Outcome(reward=1.0 if rewarded else 0.0, terminal=True))
            engine.learn("رافعة", "اترك", "نهاية", Outcome(terminal=True))
        scores = engine.scores("رافعة", ["اضغط", "اترك"])
        return scores["اضغط"] - scores["اترك"]

    continuous, intermittent = advantage(False), advantage(True)
    assert continuous > intermittent > 0, (continuous, intermittent)
