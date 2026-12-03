"""ذاكرةٌ لها وزنٌ عاطفي، واسترجاعٌ عفويّ لما لم يُحَلّ، ورقيبٌ داخلي، ودافعٌ للفهم (2026-10-18).

طلبُ صاحب المشروع: «ذاكرة لها وزن عاطفي: كل حدث يُخزَّن مع شدة الشعور المرتبط به. استرجاع عفوي: في أوقات الفراغ تطفو
الذكريات غير المحلولة وحدها… طبقة تراقب الداخل… فيلاحظ أن هذه الذكرى تتكرر كثيرًا. دافع للفهم: حين يتكرر شيء بلا تفسير
يرتفع قلقه أو فضوله، فيبحث عن السبب… وقد يظهر أولًا كسلوك قبل أن يظهر كجملة».

وتحت المبدأ الثابت «لا تمثيل، فقط آليات» ثلاثةُ اختباراتٍ إلزامية هنا: **البحث** (لا جملةَ تُقال بلسانه في الآليات الجديدة)،
و**الإزالة** (تُعطَّل الآليةُ فيتغيّر السلوك)، و**المفاجأة** (يظهر السلوكُ في موقفٍ لم يُكتب له).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import newborn

from zubair.brain.core import introspection
from zubair.brain.core.introspection import (
    DISPUTED,
    OUTER_HALF_LIFE_MS,
    UNKNOWN,
    Monitor,
    memory_key,
    pressure_of,
    understanding_need,
)
from zubair.brain.core.tensor import Rng
from zubair.brain.core.will import ALONE, RECALL, RECALL_EFFORT, RECALL_RESOLVED_REWARD, TALKING
from zubair.brain.lobes import hippocampus as hippocampus_module
from zubair.brain.lobes.emotion import BASIC_EMOTIONS
from zubair.brain.lobes.hippocampus import Hippocampus

ROOT = Path(__file__).resolve().parent.parent
T0 = 1_791_500_000_000.0
MINUTE = 60_000.0
UNKNOWN_WORD = "الكرفنطس"
KEY = memory_key("كرفنطس", "جنس")


async def _asked_again(times: int = 4, *, seed: int = 0x51A):
    """وليدٌ بميراثه سأله أبوه عن كلمةٍ لا يعرفها مرّةً بعد مرّة."""
    z = await newborn(seed, heritage=True)
    for i in range(times):
        await z.hear(f"شو {UNKNOWN_WORD}؟", T0 + i * MINUTE)
    return z


def _meaning(seed: int) -> list[float]:
    rng = Rng(seed)
    return [rng.next() - 0.5 for _ in range(hippocampus_module.D)]


# ————— ١. الوزنُ العاطفي —————


async def test_الذكرى_تُحفَظ_بما_أصعده_الحدثُ_نفسُه() -> None:
    z = await newborn(0x51B, heritage=True)
    await z.hear("القطة حيوان", T0)
    episode = z.hippocampus.all[-1]
    impact = z.emotion.impact
    assert episode.intensity == impact.intensity > 0, (episode, impact)
    assert episode.feeling == impact.feeling and episode.feeling in BASIC_EMOTIONS
    assert -1 <= episode.valence <= 1


async def test_حكمُ_التصحيح_يشحن_ذكرى_الجواب_سالبةً() -> None:
    z = await newborn(0x51C, heritage=True)
    await z.hear("شو القطة؟", T0)
    tick = z.pending_tick
    assert tick is not None
    before = next(e for e in z.hippocampus.all if e.tick == tick)
    calm = before.intensity
    result = await z.judge_from_reply("لا، القطة نبات")
    assert result is not None
    after = next(e for e in z.hippocampus.all if e.tick == tick)
    assert after.intensity > calm, "التصحيحُ هزّه أكثر ممّا هزّه السؤال"
    assert after.valence < 0, "والتصحيحُ حزنٌ لا سعادة"


def _replays(intensities: tuple[float, float], draws: int = 600) -> tuple[int, int]:
    h = Hippocampus(capacity=8)
    for i, strength in enumerate(intensities):
        h.store(said=f"ذكرى {i}", tokens=("ذكرى",), meaning=_meaning(i + 1), intent="CHITCHAT", subject=None,
                object=None, tick=5, intensity=strength)
    picks = [0, 0]
    rng = Rng(0x7)
    for _ in range(draws):
        picked = h.replay_batch(1, rng)[0]
        picks[0 if picked.said.endswith("0") else 1] += 1
        picked.replays = 0  # كلُّ سحبةٍ وحدها: لا يُنقص الإعادةُ أولويّتها
    return picks[0], picks[1]


def test_المشحونةُ_تُعاد_في_النوم_أكثر_والإزالةُ_تمحو_الفرق(monkeypatch: pytest.MonkeyPatch) -> None:
    charged, calm = _replays((1.0, 0.0))
    assert charged > calm * 1.15, (charged, calm)
    # الإزالة: بلا وزنٍ عاطفيٍّ في الإعادة يتساويان تقريباً
    monkeypatch.setattr(hippocampus_module, "REPLAY_EMOTION", 0)
    charged, calm = _replays((1.0, 0.0))
    assert abs(charged - calm) < 0.1 * (charged + calm), (charged, calm)


def test_ما_لم_يُحَلّ_يطفو_في_الليل_أكثر() -> None:
    h = Hippocampus(capacity=8)
    for i in range(2):
        h.store(said=f"ذكرى {i}", tokens=("ذكرى",), meaning=_meaning(i + 3), intent="ASK", subject=None,
                object=None, tick=5)
    picks = {0: 0, 1: 0}
    rng = Rng(0x9)
    for _ in range(600):
        picked = h.replay_batch(1, rng, lambda e: e.said.endswith("0"))[0]
        picks[0 if picked.said.endswith("0") else 1] += 1
        picked.replays = 0
    assert picks[0] > picks[1] * 1.15, picks


def _forgotten(intensities: tuple[float, float, float]) -> str:
    h = Hippocampus(capacity=3)
    for i, strength in enumerate(intensities):
        h.store(said=f"ذكرى {i}", tokens=("ذكرى",), meaning=_meaning(i + 5), intent="CHITCHAT", subject=None,
                object=None, tick=i * 10, intensity=strength)
    h.store(said="جديدة", tokens=("جديدة",), meaning=_meaning(9), intent="CHITCHAT", subject=None, object=None,
            tick=40)
    kept = {e.said for e in h.all}
    return next(s for s in ("ذكرى 0", "ذكرى 1", "ذكرى 2") if s not in kept)


def test_المشحونةُ_تُنسى_بعد_الهادئة_ولو_كانت_أقدم() -> None:
    assert _forgotten((0.9, 0.0, 0.0)) == "ذكرى 1", "الأقدمُ مشحونةٌ فبقيت، ونُسيت الهادئةُ بعدها"
    # الإزالة: بلا شدّةٍ تُنسى الأقدم كما كانت
    assert _forgotten((0.0, 0.0, 0.0)) == "ذكرى 0"


def test_وزنُ_الذكرى_وسؤالُها_يُحفظان_والقديمةُ_تُقرأ_بلا_شعور() -> None:
    h = Hippocampus(capacity=8)
    h.store(said="شو الياقوت؟", tokens=("شو", "ياقوت"), meaning=_meaning(11), intent="ASK", subject=None,
            object=None, tick=3, feeling="حزن", intensity=0.6, valence=-0.5, about="ياقوت", asked="جنس")
    state = json.loads(json.dumps(h.save()))
    again = Hippocampus(capacity=8)
    again.load(state)
    e = again.all[0]
    assert (e.feeling, e.intensity, e.valence, e.about, e.asked) == ("حزن", 0.6, -0.5, "ياقوت", "جنس")
    # ذكرى من دماغٍ حُفظ قبل الحقول
    for raw in state["episodes"]:
        for field in ("feel", "about", "asked"):
            raw.pop(field, None)
    old = Hippocampus(capacity=8)
    old.load(state)
    assert (old.all[0].feeling, old.all[0].intensity, old.all[0].about) == (None, 0.0, None)


# ————— ٢. ما لم يُحَلّ: يُشتقّ من معرفته الحاضرة —————


async def test_سؤالٌ_لا_يعرف_جوابه_لم_يُحَلّ_وينحلّ_حين_يُعلَّم() -> None:
    z = await _asked_again(2)
    opened = {m.key: m for m in z.open_memories(T0 + 5 * MINUTE)}
    assert KEY in opened and opened[KEY].reason == UNKNOWN, list(opened)
    await z.hear(f"{UNKNOWN_WORD} حيوان", T0 + 6 * MINUTE)
    assert KEY not in {m.key for m in z.open_memories(T0 + 7 * MINUTE)}, "عُلِّم جوابَه فانحلّت — بلا علامةٍ تُمحى"


async def test_قولان_قائمان_في_خزانةٍ_واحدة_لم_يُحَلّا() -> None:
    z = await newborn(0x51D, heritage=True)
    await z.hear("الكركدن حيوان", T0)
    await z.hear("الكركدن نبات", T0 + MINUTE)
    opened = {m.key: m for m in z.open_memories(T0 + 2 * MINUTE)}
    key = memory_key(z.parietal.key_of("الكركدن"), "جنس")
    assert key in opened and opened[key].reason == DISPUTED, list(opened)


# ————— ٣. الرقيب —————


async def test_الرقيبُ_يعدّ_العودةَ_من_الخارج_ويفصلها_عن_الطفو() -> None:
    z = await _asked_again(3)
    now = T0 + 5 * MINUTE
    assert z.monitor.outer(KEY, now) == pytest.approx(3, abs=0.01)
    pressure = z.monitor.pressure(KEY, now)
    for i in range(5):
        z.monitor.recalled(KEY, now + i)
    assert z.monitor.inner(KEY, now) == pytest.approx(5, abs=0.01)
    assert z.monitor.outer(KEY, now) == pytest.approx(3, abs=0.01), "رجوعُه إليها لا يُعَدّ عودةً من الخارج"
    assert z.monitor.pressure(KEY, now) == pytest.approx(pressure), "واجترارُه لا يرفع ضغطَها — حارسُ الدوّامة"


def test_العودةُ_تخفت_بنصف_عمرها() -> None:
    m = Monitor()
    m.observe("س\tجنس", T0, outer=True)
    assert m.outer("س\tجنس", T0 + OUTER_HALF_LIFE_MS) == pytest.approx(0.5)
    assert pressure_of(0, 1.0) == 0, "ما لم يعد من الخارج لا يضغط"
    assert pressure_of(5, 1.0) > pressure_of(2, 1.0) > pressure_of(1, 1.0) > 0


async def test_الرقيبُ_يُحفَظ_ودماغٌ_قديمٌ_يُبذَر_من_ذكرياته() -> None:
    z = await _asked_again(3)
    snapshot = json.loads(z.serialize())
    again = await newborn(0x51E)
    assert again._restore(snapshot)
    assert again.monitor.outer(KEY, T0 + 4 * MINUTE) == pytest.approx(z.monitor.outer(KEY, T0 + 4 * MINUTE))
    # دماغٌ حُفظ قبل الرقيب: لا مفتاحَ له، فيُبذَر مرّةً من ذكرياته الحاضرة (ثلاثُ ذكرياتٍ بالمفتاح = ثلاثُ عودات)
    del snapshot["lobes"]["monitor"]
    old = await newborn(0x51F)
    assert old._restore(snapshot)
    assert old.monitor.seeded
    assert old.monitor.traces[KEY].outer == pytest.approx(3)


# ————— ٤. دافعُ الفهم —————


def test_الضغطُ_ينقسم_بين_القلق_والفضول_بقدر_سلبيّة_الذكرى() -> None:
    curious, worried = understanding_need([(0.5, 0.2), (0.4, -0.3)])
    assert curious == pytest.approx(1 - 0.5 * (1 - 0.4 * 0.7)) and worried == pytest.approx(0.4 * 0.3)
    # سالبةٌ جدّاً تُقلق أكثرَ ممّا تُثير، وسالبةٌ بجزءٍ من مئة تكاد لا تُقلق (كان الحدُّ القاطع يقلبها قلقاً كلَّها)
    assert understanding_need([(0.6, -0.9)])[1] > understanding_need([(0.6, -0.9)])[0]
    assert understanding_need([(0.6, -0.01)])[0] > 0.5 > understanding_need([(0.6, -0.01)])[1]
    assert understanding_need([]) == (0.0, 0.0)


async def test_التكرارُ_بلا_حلٍّ_يرفع_الفضولَ_وحلُّه_يُهبطه() -> None:
    z = await _asked_again(5)
    now = T0 + 10 * MINUTE
    z.will_choose(now, where=TALKING, can_study=False)
    hunger = z.hunger
    raised = z.will.needs()["فضول"]
    assert raised > hunger + 0.02, (raised, hunger)
    await z.hear(f"{UNKNOWN_WORD} حيوان", now + MINUTE)
    z.will_choose(now + 2 * MINUTE, where=TALKING, can_study=False)
    assert z.will.needs()["فضول"] == pytest.approx(z.hunger), "انحلّت فعاد فضولُه جوعَه وحده"


# ————— ٥. الطفوُ في الفراغ والرجوعُ إليه —————


async def test_في_الفراغ_تطفو_وحدها_ولا_تطفو_والحديثُ_جارٍ() -> None:
    z = await _asked_again(4)
    talking = [z.will_choose(T0 + (10 + i) * MINUTE, where=TALKING, can_study=False) for i in range(30)]
    assert z.monitor.present(T0 + 40 * MINUTE) is None
    assert all(RECALL not in c.options for c in talking)
    alone = [z.will_choose(T0 + (60 + i) * MINUTE, where=ALONE, can_study=False) for i in range(30)]
    assert any(RECALL in c.options for c in alone), "طفت وحدها في فراغه فأُتيح له أن يرجع إليها"
    assert any(event.kind == introspection.INNER for event in z.monitor.log)


async def test_الرجوعُ_إلى_ما_انحلّ_يُكافأ_وإلى_ما_لم_يُحَلّ_يكلّف() -> None:
    z = await _asked_again(4)
    z.monitor._present, z.monitor._present_at = KEY, T0 + 10 * MINUTE
    still = z._ruminate(T0 + 11 * MINUTE)
    assert still.reward == pytest.approx(-RECALL_EFFORT)
    await z.hear(f"{UNKNOWN_WORD} حيوان", T0 + 12 * MINUTE)
    solved = z._ruminate(T0 + 13 * MINUTE)
    assert solved.reward == pytest.approx(RECALL_RESOLVED_REWARD) and solved.satisfies


async def test_الرجوعُ_سلوكٌ_لا_كلام_ولا_ذكرى_ولا_تدريب() -> None:
    z = await _asked_again(4)
    z.monitor._present, z.monitor._present_at = KEY, T0 + 10 * MINUTE
    choice = z.will_choose(T0 + 11 * MINUTE, where=ALONE, can_study=False)
    assert RECALL in choice.options
    forced = type(choice)(choice.state, RECALL, choice.options, choice.drive)
    # يُلتقَط الدماغُ بعد أن حسّ حالَه وقبل أن يرجع: فما تغيّر بعدها فعلُ الرجوع وحده
    before = json.loads(z.serialize())["lobes"]
    episodes = z.hippocampus.count
    event = await z.will_act(forced, T0 + 11 * MINUTE)
    assert event.said is None and event.thought is None, "لا يقول شيئاً ولا تُكتب له فكرةٌ نصّاً"
    assert z.hippocampus.count == episodes, "ولا تُخزَّن ذكرى"
    after = json.loads(z.serialize())["lobes"]
    changed = {k for k in after if after[k] != before.get(k)}
    assert changed <= {"monitor", "will"}, changed


# ————— ٦. السلوك: ما يتعلّمه أوّلاً، وما يحاور به نفسه أوّلاً —————


async def test_ما_لم_يُحَلّ_يُطلَب_أوّلاً_حين_يتعلّم_وحده(monkeypatch: pytest.MonkeyPatch) -> None:
    z = await _asked_again(4)
    asked: list[str] = []

    async def look_up(topic: str):
        asked.append(topic)
        return SimpleNamespace(fact=None, offline=False, said="", source="", warning=None)

    monkeypatch.setattr(z, "look_up", look_up)
    await z._study_alone()
    assert asked and z.parietal.key_of(asked[0]) == "كرفنطس", asked


async def test_التناقضُ_الذي_عاد_يتقدّم_في_حواره_مع_نفسه() -> None:
    z = await newborn(0x520, heritage=True)
    await z.hear("الكركدن حيوان", T0)
    await z.hear("الكركدن نبات", T0 + MINUTE)
    for i in range(3):
        await z.hear("شو الكركدن؟", T0 + (2 + i) * MINUTE)
    for _ in range(4):
        reflection = z.reflect()
        assert reflection.questions and "كركدن" in reflection.questions[0], reflection.questions


# ————— ٧. الاختباراتُ الإلزامية: البحث، والإزالة، والمفاجأة —————

#: ما يدلّ على كلامٍ بلسانه عن شعورٍ أو ذاتٍ أو تساؤلٍ ذاتي
FIRST_PERSON = ("أنا", "انا", "أتذكّر", "اتذكر", "أشعر", "حاسس", "لماذا", "ليش", "قلقان", "خايف", "أفكّر", "بفكر")


def test_البحث_لا_جملةَ_تُقال_بلسانه_في_الرقيب() -> None:
    source = (ROOT / "zubair" / "brain" / "core" / "introspection.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    literals = [
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings
    ]
    spoken = [s for s in literals if any(word in s.split() for word in FIRST_PERSON)]
    assert not spoken, spoken


async def test_الإزالة_بلا_ضغطٍ_لا_يطفو_شيءٌ_ولا_يرتفع_دافعٌ_ولا_يُطلَب(monkeypatch: pytest.MonkeyPatch) -> None:
    z = await _asked_again(5)
    monkeypatch.setattr(Monitor, "pressure", lambda self, key, now, intensity=0.0: 0.0)
    choices = [z.will_choose(T0 + (10 + i) * MINUTE, where=ALONE, can_study=False) for i in range(30)]
    assert all(RECALL not in c.options for c in choices), "بلا رقيبٍ لا يطفو شيء"
    assert z.will.needs()["فضول"] == pytest.approx(z.hunger), "ولا يرتفع فضولٌ فوق جوعه"
    assert z.study_focus(2) == [], "ولا يُطلَب ما لم يُحَلّ أوّلاً"


async def test_المفاجأة_صيغٌ_مختلفة_للسؤال_نفسه_تتراكم_ذكرى_واحدة() -> None:
    """لم يُكتب شيءٌ يجمع الصيغ: المفتاحُ موضوعٌ وخزانة، فالسؤالُ بثلاث صيغٍ عودةٌ واحدةٌ متكرّرة — والدرسُ عنه مثلُها."""
    z = await newborn(0x521, heritage=True)
    for i, said in enumerate((f"شو {UNKNOWN_WORD}؟", f"ايش {UNKNOWN_WORD}؟", f"{UNKNOWN_WORD} شو هو؟")):
        await z.hear(said, T0 + i * MINUTE)
    assert z.monitor.outer(KEY, T0 + 3 * MINUTE) == pytest.approx(3, abs=0.01)
    assert KEY in {m.key for m in z.open_memories(T0 + 3 * MINUTE)}


# ————— ٨. حياةٌ مصطنَعة: يُسأل خمساً ثم يغيب، ثم يُعلَّم —————


async def test_حياةٌ_يُسأل_فيغيب_فيرجع_إليها_ثم_يُعلَّم_فتنحلّ_ويكفّ() -> None:
    z = await _asked_again(5, seed=0x522)

    async def no_network() -> int:
        return 0

    recalls_alone = 0
    for i in range(60):
        moment = T0 + (10 + i) * MINUTE
        choice = z.will_choose(moment, where=ALONE, can_study=False)
        await z.will_act(choice, moment, study=no_network)
        recalls_alone += choice.action == RECALL
    assert recalls_alone >= 1, "طفت في فراغه فرجع إليها بإرادته"
    await z.hear(f"{UNKNOWN_WORD} حيوان", T0 + 80 * MINUTE)
    later = 0
    for i in range(60):
        moment = T0 + (100 + i) * MINUTE
        choice = z.will_choose(moment, where=ALONE, can_study=False)
        await z.will_act(choice, moment, study=no_network)
        later += choice.action == RECALL
    assert later == 0, "انحلّت فلا يطفو منها شيءٌ يُرجَع إليه"
    assert any(event.kind == introspection.RESOLVED and event.key == KEY for event in z.monitor.log)
