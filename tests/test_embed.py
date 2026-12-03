"""————— اختبار جسر التضمين الدلاليّ —————

نفس حساسية `test_hardware.py`: الصدق أولاً. لا جسر Kotlin حقيقياً خارج تطبيق
أندرويد، فأهمّ ما يُختبر هنا أن غيابه لا يُسقط شيئاً ويُقال صراحةً، وأن الخبّاء
والتعامل مع الأعطاب يعملان بمنطقٍ صحيح حين يُحاكى الجسر.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from conftest import newborn

from zubair.brain import brain as brain_module
from zubair.brain.core.embed import EMBED_DIM, Embedder, best_embedder, cosine, reset_embedder


class _FakeBridge:
    """يحاكي `TextEmbedder` في Kotlin: نصٌّ يدخل، متجهٌ بايتات يخرج."""

    def __init__(self, vector: np.ndarray | None = None, *, fails: bool = False) -> None:
        self.calls: list[str] = []
        self._vector = vector if vector is not None else np.ones(EMBED_DIM, dtype=np.float32)
        self._fails = fails

    def embed(self, text: str) -> bytes:
        self.calls.append(text)
        if self._fails:
            raise RuntimeError("تعثّر الجسر")
        return self._vector.astype("<f4").tobytes()

    def details(self) -> str:
        return "QNN/HTP — تضمينٌ بـ768 بُعداً"


async def test_بلا_جسر_أندرويد_يعود_None_صريحاً_ولا_يسقط() -> None:
    reset_embedder()
    embedder = await best_embedder()
    assert embedder is None, "خارج التطبيق لا تضمين دلاليّ — نفس مبدأ npu.py"
    reset_embedder()


async def test_الخبّاء_لا_يعيد_الجسر_ثانيةً_لنفس_المفتاح() -> None:
    bridge = _FakeBridge()
    embedder = Embedder(bridge)
    first = await embedder.embed("الذكاء الاصطناعي", cache_key="ذكاء اصطناعي")
    second = await embedder.embed("نصٌّ آخر تماماً", cache_key="ذكاء اصطناعي")
    assert first is not None and second is not None
    assert np.array_equal(first, second), "نفس المفتاح، ولو اختلف النصّ المُمرَّر"
    assert bridge.calls == ["الذكاء الاصطناعي"], "نداءٌ واحد فقط — الثاني من الخبّاء"


async def test_مفتاح_مختلف_يستدعي_الجسر_ثانيةً() -> None:
    bridge = _FakeBridge()
    embedder = Embedder(bridge)
    await embedder.embed("أ", cache_key="أ")
    await embedder.embed("ب", cache_key="ب")
    assert bridge.calls == ["أ", "ب"]


async def test_تعثّر_الجسر_يعيد_None_ولا_يرمي() -> None:
    embedder = Embedder(_FakeBridge(fails=True))
    result = await embedder.embed("أي نصّ")
    assert result is None


async def test_متجه_بطول_خاطئ_يُرفَض() -> None:
    bridge = _FakeBridge(vector=np.ones(10, dtype=np.float32))  # ليس ٧٦٨
    embedder = Embedder(bridge)
    assert await embedder.embed("نصّ") is None


def test_النسيان_يمحو_مفتاحاً_بعينه() -> None:
    embedder = Embedder(_FakeBridge())
    embedder._cache["ذكاء اصطناعي"] = np.ones(EMBED_DIM, dtype=np.float32)
    embedder.forget("ذكاء اصطناعي")
    assert "ذكاء اصطناعي" not in embedder._cache


def test_التفاصيل_تُقرأ_ولا_ترمي_عند_عطب() -> None:
    class _Broken:
        def details(self) -> str:
            raise RuntimeError("عطبٌ في الجسر")

    assert Embedder(_Broken()).details == "تعثّر الاستعلام عن الجسر"
    assert "768" in Embedder(_FakeBridge()).details


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (np.asarray([1, 0, 0], dtype=np.float32), np.asarray([1, 0, 0], dtype=np.float32), 1.0),
        (np.asarray([1, 0, 0], dtype=np.float32), np.asarray([0, 1, 0], dtype=np.float32), 0.0),
        (np.asarray([1, 0, 0], dtype=np.float32), np.asarray([-1, 0, 0], dtype=np.float32), -1.0),
    ],
)
def test_التشابه_الجيبي_صحيح_حسابياً(a: np.ndarray, b: np.ndarray, expected: float) -> None:
    assert abs(cosine(a, b) - expected) < 1e-6


def test_التشابه_الجيبي_مع_متجه_صفري_لا_يرمي() -> None:
    zero = np.zeros(4, dtype=np.float32)
    one = np.asarray([1, 0, 0, 0], dtype=np.float32)
    assert cosine(zero, one) == 0.0
    assert cosine(zero, zero) == 0.0


# ————— الدمج الحقيقي في hear(): المعنى يُقدَّم على الحروف —————
#
# حادثةٌ حقيقية قِيست على جهاز S25 Ultra فعلياً 2026-09-18: سُئل زبير «شو
# الهرّ؟» — و«الهر» يشبه «ظهر» في حروفه الأخيرة فقط لا في معناه، فعمّم التشابهُ
# الإملائي خطأً إلى «وقت» بثقةٍ (0.46) تعبر عتبة `Parietal.generalize` (0.3)،
# فأُغلق الباب أمام الدلاليّ الذي كان يُجرَّب حينها بعد الإملائي لا قبله. هذه
# المحاكاة تثبّت الحادثة اختباراً بلا حاجة لجهازٍ حقيقي في كل مرّة.


class _KeyedFakeBridge:
    """يحاكي `TextEmbedder` الحقيقي: متجهٌ يعتمد على النصّ، لا ثابتٌ دائماً.

    والمطابقةُ بالمساواة التامّة مع مجموعة نصوصٍ معلومة — لا بالاحتواء، الذي
    يصطدم بكلماتٍ موروثة أخرى تشارك حروفاً («شهر»/«ظهر» يحويان «هر» أيضاً).
    """

    def __init__(self, near: frozenset[str], far_default: np.ndarray, near_vector: np.ndarray) -> None:
        self._near = near
        self._far = far_default
        self._near_vector = near_vector
        self.calls: list[str] = []

    def embed(self, text: str) -> bytes:
        self.calls.append(text)
        vector = self._near_vector if text in self._near else self._far
        return vector.astype("<f4").tobytes()

    def details(self) -> str:
        return "محاكاة اختبار"


def _orthogonal_pair() -> tuple[np.ndarray, np.ndarray]:
    """متجهان متعامدان تماماً (تشابههما صفر بالضبط) — أوضح من عشوائيّين قد يتقاطعان صدفة."""
    a = np.ones(EMBED_DIM, dtype=np.float32)
    b = np.array([1.0 if i % 2 == 0 else -1.0 for i in range(EMBED_DIM)], dtype=np.float32)
    return a / np.linalg.norm(a), b / np.linalg.norm(b)


async def test_الدلاليّ_يصحّح_تعميماً_إملائياً_خاطئاً(monkeypatch: pytest.MonkeyPatch) -> None:
    """يختبر `Zubair._semantic_generalize` مباشرةً — الحدّ الذي بنيناه اليوم
    فعلاً — لا مسار `hear()` كاملاً: اختيار الاستراتيجية النهائي في
    `basal_ganglia` شبكةٌ متعلَّمة، واختبارها بمُدخلٍ واحد غير حتميّ بطبعه (قد
    تُفضّل ADMIT على ANSWER_GENERAL باحتمالٍ حتى مع تعميمٍ صحيح — وهذا سلوكٌ
    متعلَّم منفصل عن صحّة الفهم الدلاليّ نفسه، الذي هذا الاختبار يثبّته).
    """
    from zubair.brain.lobes.parietal import fact_key

    zubair = await newborn(heritage=True)

    same, other = _orthogonal_pair()
    # موضوع سؤالنا («الهر» كما يكتبه الأب) ومفتاح «القطة» المخزَّن (بعد تطبيع
    # `fact_key` نفسِه) كلاهما يُقارَب من المتجه نفسه — فيتشابهان بالمعنى
    # المُحاكى بدقّة (1.0)، ويبقى كل ما عداهما على المتجه المتعامد تماماً (0.0).
    bridge = _KeyedFakeBridge(
        near=frozenset({"الهر", fact_key("القطة")}), far_default=other, near_vector=same
    )

    async def fake_best_embedder() -> Embedder:
        return Embedder(bridge)

    monkeypatch.setattr(brain_module, "best_embedder", fake_best_embedder)

    generalized = await zubair._semantic_generalize("الهر", "جنس")
    assert generalized is not None, "لم يجد التضمين الدلاليّ شيئاً"
    assert generalized.fact.object == "حيوان", f"موضوعٌ خاطئ: «{generalized.fact.object}»"
    assert generalized.similarity > 0.99, f"تشابهٌ أضعف من المتوقَّع: {generalized.similarity}"
    assert generalized.source == "semantic", f"مصدرٌ خاطئ: «{generalized.source}» — لا يُميَّز رتبةً"
    assert "دلاليّ" in generalized.fact.taught_by, "ولا يُفصح عن مصدره بلسانه أيضاً"


# ————— الترادف (`_semantic_synonym`): ينقل أيّ علاقة، بعتبةٍ أصرم —————
#
# «هرّ»/«قطة» ليسا شبيهين بالمعنى بل الشيء نفسه بلفظٍ آخر، فحقُّهما أن ينتقل
# معهما أيّ ما يُعرَف عن أحدهما — لا الجنس وحده كما في `_semantic_generalize`.
# وعتبته (0.85) أصرم من عتبة التعميم (0.6) بقصد: تشابهٌ متوسط يكفي ليقال
# «يشبهه بالجنس» لا يكفي ليقال «هو هو».


def _mixed_vector(similarity: float, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """متجهٌ وحدويّ تشابهه الجيبي مع `a` مضبوطٌ حرفياً بالقيمة المطلوبة —
    مزيجٌ من متجهين متعامدين (`_orthogonal_pair`)، لا تخميناً عشوائياً.
    """
    other = math.sqrt(max(0.0, 1.0 - similarity * similarity))
    return (similarity * a + other * b).astype(np.float32)


async def test_الترادف_ينقل_صفةً_لا_تنتقل_بالتشابه_العادي(monkeypatch: pytest.MonkeyPatch) -> None:
    """«القطة صغيرة» — صفةٌ لا تُنقَل بالشبه العادي (انظر تعليق `Parietal.generalize`)،
    لكنها تنتقل من «قطة» إلى «هرّ» لأنهما نفسُ الموضوع بلفظٍ آخر لا موضوعان متشابهان.
    """
    from zubair.brain.lobes.parietal import fact_key

    zubair = await newborn(heritage=True)
    await zubair.hear("القطة صغيرة")

    same, other = _orthogonal_pair()
    bridge = _KeyedFakeBridge(
        near=frozenset({"الهر", fact_key("القطة")}), far_default=other, near_vector=same
    )

    async def fake_best_embedder() -> Embedder:
        return Embedder(bridge)

    monkeypatch.setattr(brain_module, "best_embedder", fake_best_embedder)

    generalized = await zubair._semantic_synonym("الهر", "صفة")
    assert generalized is not None, "لم يجد الترادف الدلاليّ شيئاً"
    assert "صغير" in generalized.fact.object, f"موضوعٌ خاطئ: «{generalized.fact.object}»"
    assert generalized.source == "semantic"
    assert "مرادف" in generalized.fact.taught_by, "لا يُفصح عن أنه ترادفٌ لا تعميم"


async def test_الترادف_لا_يقبل_تشابهاً_يكفي_للتعميم_ولا_يكفي_له(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """تشابهٌ 0.7: يعبر عتبة `SEMANTIC_THRESHOLD` (0.6) فيكفي تعميماً بالجنس،
    ولا يعبر عتبة `SYNONYM_THRESHOLD` (0.85) فلا يكفي ترادفاً — والفرق مقصود.
    """
    from zubair.brain.lobes.parietal import fact_key

    zubair = await newborn(heritage=True)
    await zubair.hear("القطة صغيرة")

    a, b = _orthogonal_pair()
    mixed = _mixed_vector(0.7, a, b)

    class _TwoWayBridge:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def embed(self, text: str) -> bytes:
            self.calls.append(text)
            vector = mixed if text == "الهر" else a if text == fact_key("القطة") else b
            return vector.astype("<f4").tobytes()

        def details(self) -> str:
            return "محاكاة اختبار"

    async def fake_best_embedder() -> Embedder:
        return Embedder(_TwoWayBridge())

    monkeypatch.setattr(brain_module, "best_embedder", fake_best_embedder)

    generalized = await zubair._semantic_synonym("الهر", "صفة")
    assert generalized is None, f"تشابهٌ 0.7 لا يبلغ عتبة الترادف: {generalized}"


async def test_الترادف_لا_يتجاوز_معرفةً_مباشرةً_بنفس_اللفظ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """«الهرّ» له صفتُه الخاصة («ذكي») — فلا يُستبدَل بصفة «القطة» ولو تشابها
    تشابهاً تاماً، لأن معرفةً مباشرةً تُغني عن ترادفٍ مخمَّن.
    """
    from zubair.brain.lobes.parietal import fact_key

    zubair = await newborn(heritage=True)
    await zubair.hear("القطة صغيرة")
    await zubair.hear("الهر ذكي")

    same, other = _orthogonal_pair()
    bridge = _KeyedFakeBridge(
        near=frozenset({"الهر", fact_key("القطة")}), far_default=other, near_vector=same
    )
    async def fake_best_embedder() -> Embedder:
        return Embedder(bridge)

    monkeypatch.setattr(brain_module, "best_embedder", fake_best_embedder)

    generalized = await zubair._semantic_synonym("الهر", "صفة")
    assert generalized is None, "معرفةٌ مباشرةٌ عن «الهر» تُغني عن الترادف"


async def test_الترادف_بلا_جسرٍ_يعيد_None_بلا_كسر(monkeypatch: pytest.MonkeyPatch) -> None:
    zubair = await newborn(heritage=True)
    await zubair.hear("القطة صغيرة")

    async def absent_embedder() -> None:
        return None

    monkeypatch.setattr(brain_module, "best_embedder", absent_embedder)
    assert await zubair._semantic_synonym("الهر", "صفة") is None


async def test_بلا_دلاليّ_يبقى_السلوك_القديم_بلا_كسر(monkeypatch: pytest.MonkeyPatch) -> None:
    """خارج أندرويد — أو حين يتعثّر الجسر — لا يجوز أن ينهار شيء، والامتحان
    المجمَّد نفسُه دليلٌ على هذا الفرع بعينه أصلاً (بلا مِحاكاة على الحاسوب).
    """
    zubair = await newborn(heritage=True)

    async def absent_embedder() -> None:
        return None

    monkeypatch.setattr(brain_module, "best_embedder", absent_embedder)

    out = await zubair.hear("شو الهر؟")
    # بلا دلاليّ ودون شبهٍ إملائي يبلغ عتبة الكلام: صدقٌ بالجهل لا اختراع
    assert "وقت" not in out.text, f"اخترع تعميماً إملائياً ضعيفاً: «{out.text}»"
