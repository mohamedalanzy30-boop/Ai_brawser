"""صدقُ المصادر: يحسب بنفسه أخطاءَ كلِّ مصدرٍ قرأ منه، وحضورَه، ويحكم به (`core/credibility.py`).

طلبُ صاحب المشروع: «مع إضافةٍ لنفسه يحسب الأخطاءَ وغيرَه من منطق المصادر عبر الويب». وهذا الملفُّ
يحرس الحسابَ نفسَه، وأن تصل إليه شهاداتُ الشهود وحكمُ المحدِّث، وأن يُحفَظ، وأن يمنع مصدراً كثُرت
أخطاؤه من أن يُحفَظ منه شيءٌ بلا شاهد. ولا يلمس اختبارٌ هنا شبكةً حقيقية.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

import zubair.brain.brain as brain_module
from tests.conftest import newborn
from zubair.brain.core import sources
from zubair.brain.core.credibility import DISTRUST, MIN_OBSERVATIONS, Credibility
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.types import Feedback
from zubair.brain.core.web import WebResult

MAREFA = "المعرفة"


# ————— الحساب —————


def test_المصدر_الجديد_محايد_ويُؤخذ_منه() -> None:
    ledger = Credibility()
    ledger.requested(MAREFA, True)
    (row,) = ledger.report()
    assert row.reliability == 0.5 and row.errors == 0 and row.trusted
    assert ledger.trusted("مصدرٌ لم يُسمَع به")


def test_التصحيح_خطأٌ_كامل_والتنافي_خطأٌ_واحدٌ_يُقسَم_بثقة_المخالف() -> None:
    """(2026-10-16) كان النزاعُ نصفَ خطأٍ على كلٍّ أيّاً كان أوثق. والآن خطأٌ واحد، نصيبُ كلٍّ منه ثقةُ مخالفه نسبةً إلى ثقتيهما."""
    ledger = Credibility()
    ledger.claimed(MAREFA, "زقفوط")
    assert ledger.judged("زقفوط", praised=False, now=0.0) == MAREFA
    ledger.witnessed(MAREFA, sources.MODEL_LABEL, agreed=False, now=0.0)
    rows = {row.source: row for row in ledger.report(now=0.0)}
    assert rows[MAREFA].corrected == 1 and rows[MAREFA].disputed == 1
    # «المعرفة» صُحِّحت قبلُ (ثقتُها ١/٣) والنموذجُ لم يُختبَر (١/٢): فالأضعفُ يحمل ٠٫٦ والأوثقُ ٠٫٤
    assert rows[MAREFA].errors == pytest.approx(1.6)
    assert rows[sources.MODEL_LABEL].errors == pytest.approx(0.4)
    assert ledger.judged("موضوعٌ لم يُقرأ", praised=True) is None


def test_لا_يُحكَم_عليه_قبل_ما_يكفي_ثم_يسقط_بكثرة_الأخطاء() -> None:
    ledger = Credibility()
    for n in range(MIN_OBSERVATIONS):
        ledger.claimed(MAREFA, f"موضوع{n}")
        ledger.judged(f"موضوع{n}", praised=False)
        if n < MIN_OBSERVATIONS - 1:
            assert ledger.trusted(MAREFA), "شاهدٌ أو اثنان لا يُسقطان مصدراً"
    assert not ledger.trusted(MAREFA)
    (row,) = ledger.report()
    assert row.reliability < DISTRUST and not row.trusted


def test_والمصدر_الصادق_يبقى_مأخوذاً_منه() -> None:
    ledger = Credibility()
    for _ in range(MIN_OBSERVATIONS * 2):
        ledger.witnessed(MAREFA, sources.MODEL_LABEL, agreed=True)
    ledger.witnessed(MAREFA, sources.MODEL_LABEL, agreed=False)
    assert ledger.trusted(MAREFA) and ledger.report()[0].reliability > 0.8


def test_الحضور_يُحسَب_من_الطلبات() -> None:
    ledger = Credibility()
    for ok in (True, False, False, True):
        ledger.requested(sources.MODEL_LABEL, ok)
    (row,) = ledger.report()
    assert row.requests == 4 and row.availability == 0.5


def test_السجلّ_يُحفَظ_ويُستعاد_ويحتمل_الفاسد() -> None:
    ledger = Credibility()
    ledger.claimed(MAREFA, "زقفوط")
    ledger.witnessed(MAREFA, sources.MODEL_LABEL, agreed=True)
    again = Credibility()
    again.load(json.loads(json.dumps(ledger.save(), ensure_ascii=False)))
    assert again.report(now=1.0) == ledger.report(now=1.0)
    assert again.source_of("زقفوط") == MAREFA
    for bad in (None, "نص", {"records": 5}, {"records": {"x": {"claims": "كثير", "confirmed": float("nan")}}}):
        Credibility().load(bad)


# ————— الشهادات من الشبكة —————


def _transport(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_الشاهد_المخالف_والساقط_يُبلَّغان(monkeypatch: pytest.MonkeyPatch) -> None:
    """ما قاله النموذج تشهد له الموسوعة أو تخالفه أو تسكت أو تسقط. (وما قالته موسوعةٌ لا شاهدَ له منذ 2026-11-03 —
    كان النموذجُ يشهد له، جرد الوهم خ١ — فالشهاداتُ هنا كلُّها من الموسوعة على النموذج.)"""
    monkeypatch.setenv("ZUBAIR_SOURCES", "all")
    monkeypatch.setenv("ZUBAIR_WEB_MODEL", "on")

    def says_plant(request: httpx.Request) -> httpx.Response:
        page = {"pageid": 1, "title": "زرافة", "extract": "الزرافة نبات طويل من ذوات الأوراق، وهي أطول النباتات البرية."}
        return httpx.Response(200, json={"query": {"pages": [page]}})

    heard: list[sources.Testimony] = []
    # جنسان يعرفهما كلاهما ولا صلةَ بينهما فيما يعرف: تنافٍ
    knows_both = lambda a, b: sources.relate_genera(a, b, lambda _w: frozenset(), lambda _w: True)  # noqa: E731
    async with _transport(says_plant) as client:
        assert (
            await sources.corroborate("الزرافة", "حيوان", sources.MODEL, client, testimonies=heard, relate=knows_both)
            == ()
        )
    assert heard == [sources.Testimony(MAREFA, answered=True, agreed=False, genus="نبات", relation="incompatible")]

    # وبلا معرفةٍ (لا `relate`) لا يُحكم بتنافٍ: لفظٌ آخر ليس خطأً على أحد
    heard.clear()
    async with _transport(says_plant) as client:
        await sources.corroborate("الزرافة", "حيوان", sources.MODEL, client, testimonies=heard)
    assert heard == [sources.Testimony(MAREFA, answered=True, agreed=None, genus="نبات", relation="unknown")]

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("لا شبكة")

    heard.clear()
    async with _transport(broken) as client:
        await sources.corroborate("الزرافة", "حيوان", sources.MODEL, client, testimonies=heard)
    assert heard == [sources.Testimony(MAREFA, answered=False, agreed=None)]


# ————— في الدماغ —————


def _found(text: str, source: str = MAREFA):
    async def fetch(topic: str) -> WebResult:
        return WebResult(text.format(topic=topic), f"{source}: {topic}", None, title=topic)

    return fetch


def _witness(agreed: bool | None):
    async def corroborate(*_args: object, testimonies: list[sources.Testimony] | None = None, **_kw: object) -> tuple[str, ...]:
        if testimonies is not None:
            testimonies.append(sources.Testimony(sources.MODEL_LABEL, answered=agreed is not None, agreed=agreed))
        return (sources.MODEL_LABEL,) if agreed else ()

    return corroborate


async def test_يحسب_الشهادة_ويحفظ_المصدر_ثم_يُحسَب_عليه_التصحيح(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _found("{topic} هو قارب صغير يستعمله الصيادون."))
    monkeypatch.setattr(brain_module, "corroborate", _witness(agreed=True))
    z = await newborn(0xC5, heritage=True)
    found = await z.look_up("الزقفوط")
    assert await z.auto_learn(found, encountered=True) is not None
    rows = {row.source: row for row in z.source_report()}
    assert rows[MAREFA].claims == 1 and rows[MAREFA].confirmed == 1 and rows[MAREFA].requests == 1
    assert rows[sources.MODEL_LABEL].confirmed == 1 and rows[sources.MODEL_LABEL].requests == 1

    await z.hear("ما الزقفوط؟")
    result = await z.judge(Feedback(verdict="correct"))
    assert z.credibility.report()[0].corrected == 1, z.source_report()
    assert any(MAREFA in line for line in result.learned), result.learned


async def test_والمخالف_يُحسَب_نزاعاً_ولا_يُحفَظ_ما_لا_شاهد_له(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _found("{topic} هو قارب صغير يستعمله الصيادون."))
    monkeypatch.setattr(brain_module, "corroborate", _witness(agreed=False))
    z = await newborn(0xC6, heritage=True)
    found = await z.look_up("الزقفوط")
    assert await z.auto_learn(found) is None
    rows = {row.source: row for row in z.source_report()}
    assert rows[MAREFA].disputed == 1 and rows[sources.MODEL_LABEL].disputed == 1
    assert rows[MAREFA].claims == 0


async def test_مصدرٌ_كثُرت_أخطاؤه_لا_يُحفَظ_منه_بلا_شاهد_ولو_عُرف_جنسه(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _found("{topic} هو حيوان صغير يعيش في الغابات."))
    monkeypatch.setattr(brain_module, "corroborate", _witness(agreed=None))
    z = await newborn(0xC7, heritage=True)
    trusting = await z.look_up("الزقفوط")
    assert z.autonomous_accepts(trusting), "جنسٌ معروف من مصدرٍ لم يُحكَم عليه بعد: يُحفَظ كما كان"
    for n in range(MIN_OBSERVATIONS):
        z.credibility.claimed(MAREFA, f"موضوع{n}")
        z.credibility.judged(f"موضوع{n}", praised=False)
    doubted = await z.look_up("الزقفوط")
    assert not z.autonomous_accepts(doubted) and not z.curriculum_accepts(doubted)

    monkeypatch.setattr(brain_module, "corroborate", _witness(agreed=True))
    witnessed = await z.look_up("الزقفوط")
    assert witnessed.agreed_by and z.autonomous_accepts(witnessed), "وبشاهدٍ يُحفَظ منه"


# ————— الشهادةُ توزَن بصدق الشاهد (2026-10-13): النموذجُ على الويب شاهدٌ بوزنه، لا بوّابة —————


def test_الشهادةُ_توزَن_بصدق_الشاهد_لا_بأنّ_أحداً_وافق() -> None:
    cred = Credibility()
    assert cred.vouched(("شاهد",)), "شاهدٌ لم يُختبَر يكفي وحده — حكمُ الوليد كما كان قبل الوزن"
    assert not cred.vouched(()), "ولا شهادةَ بلا شاهد"
    for _ in range(2):
        cred.witnessed("مصدر", "شاهد", agreed=False)
    assert cred.weight("شاهد") < 0.5 and not cred.vouched(("شاهد",)), "ومن نوزع هبط وزنُه فلا تكفي شهادتُه وحدها"
    assert cred.vouched(("شاهد", "آخر")), "ويكفي معه شاهدٌ ثانٍ"
    assert cred.vouched(("أبوه",)), "والأبُ يكفي دائماً"


async def test_نموذجٌ_ثبت_خطؤه_لا_تُجيز_شهادتُه_وحدها_جنساً_لا_يعرفه(monkeypatch: pytest.MonkeyPatch) -> None:
    """كانت أيُّ موافقةٍ من النموذج تُجيز حفظ جنسٍ لا يعرفه («قارب») أيّاً كان سجلُّه — والآن وزنُه صدقُه المتعلَّم."""
    monkeypatch.setattr(brain_module, "fetch_topic", _found("{topic} هو قارب صغير يستعمله الصيادون."))
    monkeypatch.setattr(brain_module, "corroborate", _witness(agreed=True))
    fresh = await newborn(0xC9, heritage=True)
    assert fresh.autonomous_accepts(await fresh.look_up("الزقفوط")), "نموذجٌ لم يُختبَر يشهد فيُجاز — كما كان"

    doubted = await newborn(0xC9, heritage=True)
    for _ in range(4):
        doubted.credibility.witnessed("مصدر", sources.MODEL_LABEL, agreed=False)
    found = await doubted.look_up("الزقفوط")
    assert found.agreed_by == (sources.MODEL_LABEL,), "وافق النموذجُ فعلاً"
    assert not doubted.autonomous_accepts(found) and not doubted.curriculum_accepts(found), (
        "لكنّ شاهداً نوزع مراراً لا تكفي موافقتُه وحدها"
    )


async def test_والسجلّ_يبقى_في_لقطة_الدماغ(monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair.brain.brain import Zubair

    monkeypatch.setattr(brain_module, "fetch_topic", _found("{topic} هو قارب صغير يستعمله الصيادون."))
    monkeypatch.setattr(brain_module, "corroborate", _witness(agreed=True))
    store = MemoryStorage()
    z = await newborn(0xC8, storage=store, heritage=True)
    await z.auto_learn(await z.look_up("الزقفوط"), encountered=True)
    await z.save()
    again = await Zubair.create(storage=store, seed=0xC8, heritage=True)
    assert again.source_report() == z.source_report()
    assert again.credibility.source_of("زقفوط") == MAREFA


# ————— ثقةٌ تشبه ثقة الطفل (2026-10-16): التنافي يُثبَت، والخطأُ يُقسَم بالثقة، والشاهدُ يخفت، والمجالُ يفصل —————

DAY = 86_400_000.0


def test_الجنسُ_نفسُه_أو_أعلاه_توافقٌ_والمتنافيان_وحدهما_نزاع() -> None:
    above = {"زرافه": frozenset({"ثديي", "حيوان"}), "ثديي": frozenset({"حيوان"})}
    known = {"زرافه", "ثديي", "حيوان", "نبات", "مدينه"}

    def ancestors(word: str) -> frozenset[str]:
        return frozenset().union(*(above.get(f, frozenset()) for f in sources.genus_forms(word)))

    def relate(a: str, b: str) -> str:
        return sources.relate_genera(a, b, ancestors, lambda w: bool(sources.genus_forms(w) & known))

    assert relate("الحيوانات", "حيوان") == "same", "الجمعُ صورةُ الجنس نفسه"
    assert relate("ثدييات", "حيوان") == "related" and relate("حيوان", "ثدييات") == "related", "جنسٌ وأعلاه توافق"
    assert relate("نبات", "حيوان") == "incompatible", "جنسان يعرفهما بلا صلة: تنافٍ"
    assert relate("حيوان", "قارب") == "unknown", "ما لا يعرفه لا يُحسب على أحد"


def test_من_خالفه_أوثقُ_منه_خسر_أكثر() -> None:
    ledger = Credibility()
    for _ in range(6):
        ledger.witnessed("موثوق", "ثالث", agreed=True, now=1.0)
    strong_trust = ledger.reliability("موثوق", now=1.0)
    assert strong_trust > 0.5
    ledger.witnessed("ضعيف", "موثوق", agreed=False, now=1.0)
    weak, strong = ledger._records["ضعيف"], ledger._records["موثوق"]
    # خطأٌ واحد: نصيبُ «ضعيف» منه ثقةُ «موثوق» نسبةً إلى ثقتيهما (و«ضعيف» لم يُختبَر: ٠٫٥)
    assert weak.errors(1.0) == pytest.approx(strong_trust / (0.5 + strong_trust))
    assert weak.errors(1.0) + strong.errors(1.0) == pytest.approx(1.0)
    assert weak.errors(1.0) > strong.errors(1.0)


def test_لا_هبوطَ_دائماً_والشاهدُ_يخفت_ويُستردّ_بالتوافق() -> None:
    from zubair.brain.core.credibility import EVIDENCE_HALF_LIFE_MS

    ledger = Credibility()
    for n in range(MIN_OBSERVATIONS + 3):
        ledger.claimed(MAREFA, f"موضوع{n}")
        ledger.judged(f"موضوع{n}", praised=False, now=DAY)
    assert not ledger.trusted(MAREFA, now=DAY)
    later = DAY + 4 * EVIDENCE_HALF_LIFE_MS
    assert ledger.trusted(MAREFA, now=later), "بعد أربعة أنصاف أعمار بلا خطأٍ جديد: شاهدُه دون ما يكفي فيُؤخذ منه"
    assert ledger.reliability(MAREFA, now=later) < 0.5, "لكنّ ما بقي من خطئه يُذكر — لم يُمحَ"
    for _ in range(10):
        ledger.witnessed(MAREFA, "شاهد", agreed=True, now=later)
    assert ledger.reliability(MAREFA, now=later) > 0.5, "والتوافقُ يستردّه"


def test_الثقةُ_لمصدرٍ_في_مجال() -> None:
    ledger = Credibility()
    for n in range(MIN_OBSERVATIONS + 1):
        ledger.claimed(MAREFA, f"دواء{n}")
        ledger.judged(f"دواء{n}", praised=False, domain="دواء", now=1.0)
        ledger.claimed(MAREFA, f"مدينة{n}")
        ledger.judged(f"مدينة{n}", praised=True, domain="مدينه", now=1.0)
    assert not ledger.trusted(MAREFA, "دواء", now=1.0), "كثيرُ الخطأ في الأدوية"
    assert ledger.trusted(MAREFA, "مدينه", now=1.0), "صادقٌ في المدن"
    assert ledger.trusted(MAREFA, "شعور", now=1.0), "ومجالٌ لم يُشهَد فيه يُحكَم فيه بثقته كلِّها (نصفٌ بنصف هنا)"


def test_الدماغُ_القديم_يُرحَّل_بما_ثبت_أنه_تنافٍ(monkeypatch: pytest.MonkeyPatch) -> None:
    import zubair.brain.core.credibility as cred

    monkeypatch.setattr(cred, "LEGACY_REAL_DISPUTE_SHARE", 0.1)
    old = {"records": {"ويكيبيديا": {"claims": 15, "confirmed": 22, "disputed": 1525, "corrected": 0, "requests": 6258, "failures": 28}}}
    ledger = Credibility()
    ledger.load(old, now=DAY)
    (row,) = ledger.report(now=DAY)
    assert (row.claims, row.confirmed, row.disputed, row.requests) == (15, 22, 1525, 6258), "العدّاداتُ للعرض كما كانت"
    assert row.errors == pytest.approx(1525 * 0.1 / 2)
    assert row.reliability == pytest.approx(23 / (22 + 76.25 + 2))
    again = Credibility()
    again.load(json.loads(json.dumps(ledger.save(), ensure_ascii=False)))
    assert again.report(now=DAY) == ledger.report(now=DAY), "ويُحفَظ بالصيغة الجديدة فلا يُرحَّل ثانيةً"


async def test_الدماغُ_يرى_الجنسَ_الأعلى_توافقاً() -> None:
    z = await newborn(0xCA, heritage=True)
    await z.hear("الثدييات حيوان")
    assert z.relate_genera("ثدييات", "حيوان") == "related"
    assert z.relate_genera("الحيوانات", "حيوان") == "same"
    assert z.relate_genera("حيوان", "نبات") == "incompatible"
    assert z.genus_domain("ثدييات") != z.genus_domain("مدينة")
