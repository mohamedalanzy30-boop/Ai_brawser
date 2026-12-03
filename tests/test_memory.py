"""————— اختبار الذاكرة: الحُصين والمهاد —————

القاعدة هنا أن كل اختبار يُثبت وظيفةً برقم لا بوجود دالة: الاستدعاء يُثبت بتشابه
أعلى من عتبة، والنسيان بذكرى بقيت وأخرى ذهبت، والتعزيز بفرق بين رقمٍ قبل ورقمٍ
بعد. ولذلك كل عشوائية هنا من `Rng` ببذرة ثابتة: لو دخلت عشوائيةُ النظام صار
«زبير يتعلّم» انطباعاً لا يُبرهَن.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence

import numpy as np

from zubair.brain.core.tensor import (
    Activation,
    Rng,
    Vec,
    matvec,
    relu_into,
    sigmoid_into,
    tanh_into,
    vec,
)
from zubair.brain.core.text import Percept
from zubair.brain.core.types import DIMS, Episode, Interoception
from zubair.brain.lobes.hippocampus import Hippocampus
from zubair.brain.lobes.thalamus import Thalamus

GATE_IN = DIMS.word + 6


# ————— منافذ حساب اختبارية —————
# نكتبها هنا لا في `core/npu.py` كي لا يعتمد اختبار الذاكرة على فص غيره.


class DotPort:
    """منفذ يحسب التشابه ضرباً داخلياً عارياً بلا قسمة — وهذا ما تفترضه مفاتيح الحُصين."""

    unit = "cpu"
    describe_ar = "منفذ اختباري: ضرب داخلي عارٍ"

    def dense(
        self, x: Vec, w: Vec, b: Vec | None, in_dim: int, out_dim: int, activation: Activation
    ) -> Vec:
        y = vec(out_dim)
        matvec(y, x, w, in_dim, out_dim)
        if b is not None:
            y += b[:out_dim]
        if activation == "tanh":
            tanh_into(y)
        elif activation == "sigmoid":
            sigmoid_into(y)
        elif activation == "relu":
            relu_into(y)
        return y

    def similarities(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        out = vec(count)
        for i in range(count):
            out[i] = float(np.dot(query[:dim], keys[i * dim : (i + 1) * dim]))
        return out


class CosineAccelerator:
    """مسرّع يحسب التشابه الجيبي كاملاً بالقسمة على الطولين — عكس المنفذ أعلاه بقصد.

    وبه يُثبَت أن تسوية المفاتيح في الحُصين تُغني عن القسمة: الطريقان يجب أن
    يُخرجا الترتيب نفسه.
    """

    unit = "cpu"
    describe_ar = "مسرّع اختباري: تشابه جيبي بالقسمة"
    details = "يُستخدم لإثبات أن تسوية المفاتيح تُغني عن القسمة"

    async def similarities(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        out = vec(count)
        q = query[:dim].astype(np.float64)
        query_norm = math.sqrt(float(np.dot(q, q)))
        for i in range(count):
            k = keys[i * dim : (i + 1) * dim].astype(np.float64)
            key_norm = math.sqrt(float(np.dot(k, k)))
            out[i] = (
                0.0
                if query_norm == 0 or key_norm == 0
                else float(np.dot(q, k)) / (query_norm * key_norm)
            )
        return out

    def dispose(self) -> None:
        """لا موارد خارجية في المسرّع الاختباري."""


# ————— مولّدات مدخلات ثابتة —————


def random_meaning(rng: Rng) -> list[float]:
    return [rng.gauss() for _ in range(DIMS.meaning)]


def to_vec(values: Sequence[float]) -> Vec:
    return np.asarray(values, dtype=np.float32)


def perturb(values: Sequence[float], rng: Rng, scale: float) -> Vec:
    """معنى مشوَّش قليلاً: هكذا يعود المعنى فعلاً — أب يقول الجملة بصيغة قريبة."""
    return np.asarray([v + scale * rng.gauss() for v in values], dtype=np.float32)


def store_episode(
    h: Hippocampus, said: str, meaning: Sequence[float], tick: int, reward: float
) -> Episode:
    return h.store(
        said=said,
        tokens=tuple(said.split(" ")),
        meaning=meaning,
        intent="TEACH_FACT",
        subject=None,
        object=None,
        relation=None,
        replied=None,
        reward=reward,
        tick=tick,
    )


def random_word_vec(rng: Rng) -> Vec:
    """تنبيه لمن يزيد اختباراً هنا: كل تمثيلات كلمات الجملة الواحدة تُسحَب من
    مجرى `Rng` واحد لا من `Rng(base + i)`. السبب أن باني `Rng` يُجبر البت الأدنى
    في كلماته الأربع، فالبذرتان ٢ن و٢ن+١ تُنتجان المجرى نفسه حرفياً — أي كلمتين
    بتمثيل واحد، وهو ما يُفسد أي اختبار تمييز بصمت.
    """
    out = vec(DIMS.word)
    scale = 1 / math.sqrt(DIMS.word)
    for i in range(DIMS.word):
        out[i] = rng.gauss() * scale
    return out


def percept_of(words: Sequence[str], token_vecs: list[Vec]) -> Percept:
    return Percept(
        raw=" ".join(words),
        tokens=list(words),
        ids=list(range(len(words))),
        unknown=[],
        token_vecs=token_vecs,
        char_bag=vec(DIMS.word),
        is_question=False,
    )


def sample_percept(words: Sequence[str], rng: Rng) -> Percept:
    return percept_of(words, [random_word_vec(rng) for _ in words])


def base_intero() -> Interoception:
    return Interoception(
        arousal=0.8, fatigue=0.2, curiosity=0.5, familiarity=0.3, boredom=0.1, confidence=0.4
    )


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def all_finite(v: Vec) -> bool:
    return bool(np.isfinite(v).all())


# ————— الحُصين —————


def test_الذكرى_تُستدعى_بمعناها_فتتصدّر() -> None:
    rng = Rng(0xA11CE)
    h = Hippocampus()

    cat = random_meaning(rng)
    car = random_meaning(rng)
    rain = random_meaning(rng)
    stored = store_episode(h, "القطة حيوان", cat, 10, 0)
    store_episode(h, "السيارة تمشي", car, 11, 0)
    store_episode(h, "المطر ينزل", rain, 12, 0)

    assert h.count == 3

    # نفس المعنى بالضبط: التشابه يجب أن يبلغ الواحد تقريباً
    exact = h.recall(to_vec(cat), 3, DotPort())
    assert exact.best.id == stored.id
    assert exact.best_score > 0.999, f"التشابه بنفس المعنى {exact.best_score}"

    # معنى قريب لا مطابق: هذا هو الاستدعاء الحقيقي
    near = h.recall(perturb(cat, Rng(0xB0B), 0.15), 3, DotPort())
    assert near.best.id == stored.id, "الأشبه يجب أن يكون الذكرى نفسها"
    assert near.best_score > 0.9, f"تشابه المعنى القريب {near.best_score} يجب أن يفوق ٠٫٩"

    # الترتيب تنازلي، والمعنى المختلف تماماً أدنى بفارق واضح
    assert len(near.scores) == 3
    for i in range(1, len(near.scores)):
        assert near.scores[i - 1] >= near.scores[i], "النتائج يجب أن تكون مرتّبة تنازلياً"
    worst = near.scores[-1]
    assert worst < 0.5, f"المعنى الغريب {worst} يجب أن يبقى بعيداً"
    assert near.best_score - worst > 0.5, "الفرق بين المعنى نفسه والغريب يجب أن يكون فاصلاً"

    # k أكبر من عدد الذكريات يُقصَر ولا يرمي
    assert len(h.recall(to_vec(cat), 99, DotPort()).episodes) == 3


async def test_الاستدعاء_من_ذاكرة_فارغة_لا_يرمي() -> None:
    h = Hippocampus()
    empty = h.recall(to_vec(random_meaning(Rng(1))), 5, DotPort())
    assert empty.best is None
    assert empty.best_score == 0
    assert empty.episodes == []
    assert empty.scores == []

    empty_fast = await h.recall_fast(to_vec(random_meaning(Rng(2))), 5, CosineAccelerator())
    assert empty_fast.best is None
    assert empty_fast.best_score == 0

    # ذاكرة فارغة لا تُعيد شيئاً في النوم ولا تنسى شيئاً
    assert h.replay_batch(5, Rng(3)) == []
    assert h.annotate(1, "شيء", 1) is None


async def test_المسرّع_غير_المتزامن_يعطي_ترتيب_المنفذ_نفسه() -> None:
    rng = Rng(0x5EED)
    h = Hippocampus(32)
    meanings: list[list[float]] = []
    for i in range(12):
        m = random_meaning(rng)
        meanings.append(m)
        store_episode(h, f"درس {i}", m, 100 + i, 0)

    query = perturb(meanings[7], Rng(0xFEED), 0.2)
    slow = h.recall(query, 5, DotPort())
    fast = await h.recall_fast(query, 5, CosineAccelerator())

    assert [e.id for e in fast.episodes] == [e.id for e in slow.episodes], (
        "ضرب داخلي وتشابه جيبي يجب أن يتساويا لأن المفاتيح مُسوّاة"
    )
    for a, b in zip(slow.scores, fast.scores, strict=True):
        assert abs(a - b) < 1e-5, "الفرق بين الطريقين يجب أن يكون خطأ تقريب فقط"
    assert fast.best_score > 0.9, f"تشابه المسرّع {fast.best_score}"


def test_annotate_يثبّت_حكم_الأب_في_الذكرى_الصحيحة_وحدها() -> None:
    rng = Rng(0xC0DE)
    h = Hippocampus(16)
    first = store_episode(h, "واحد", random_meaning(rng), 5, 0)
    middle = store_episode(h, "اثنان", random_meaning(rng), 6, 0)
    last = store_episode(h, "ثلاثة", random_meaning(rng), 7, 0)

    marked = h.annotate(6, "قلتُ اثنان", -1)
    assert marked.id == middle.id
    assert marked.reward == -1
    assert marked.replied == "قلتُ اثنان"

    # الوسم يجب أن يظهر في الذاكرة نفسها لا في نسخة عابرة
    assert h.all[1].reward == -1
    assert h.all[1].replied == "قلتُ اثنان"
    # والذكريتان الأخريان لم تُلمسا
    assert h.all[0].reward == 0
    assert h.all[0].replied is None
    assert h.all[2].reward == 0

    assert h.annotate(6, "صححتُ", 1).id == middle.id
    assert h.all[1].reward == 1

    # نبضة لا ذكرى لها: None لا استثناء
    assert h.annotate(999, "شيء", 1) is None
    assert first.id < middle.id < last.id, "الأرقام تتزايد بترتيب التعليم"


def test_النوم_يُعيد_الخطأ_أكثر_من_الصحيح() -> None:
    # عشر ذكريات: الزوجية مكافأتها ‎-1 والفردية +1، والنبضات متزايدة بالترتيب،
    # فالحداثة تُحسب لصالح الموجبة (آخرها فردي) — أي أنها تعمل ضدّ ما نُثبته،
    # وهذا مقصود: لو نجح الاختبار رغم ذلك فالأولوية للخطأ حقيقية لا أثر ترتيب.
    shares: list[float] = []
    for seed in (0x1, 0x22, 0x333, 0x4444, 0x55555):
        rng = Rng(0x9A9A + seed)
        h = Hippocampus(64)
        for i in range(10):
            store_episode(h, f"درس {i}", random_meaning(rng), 200 + i, -1 if i % 2 == 0 else 1)

        batch = h.replay_batch(20, Rng(seed))
        assert len(batch) == 20, "عدد الإعادات المطلوب يجب أن يُسلَّم كاملاً"

        negative = sum(1 for e in batch if e.reward < 0)
        positive = len(batch) - negative
        assert negative > positive, f"بذرة {seed}: السلبية {negative} يجب أن تفوق الموجبة {positive}"
        shares.append(negative / len(batch))

        # عدّاد الإعادات يجب أن يرتفع لكل ما أُعيد، ومجموعه يساوي حجم الدفعة
        total_replays = sum(e.replays for e in h.all)
        negative_replays = sum(e.replays for e in h.all if e.reward < 0)
        positive_replays = sum(e.replays for e in h.all if e.reward >= 0)
        assert total_replays == 20
        assert negative_replays > positive_replays, "نصيب الخطأ من الإعادة يجب أن يكون أعلى"

    # النصيب المتوسط للخطأ يجب أن يفوق النصف بفارق واضح لا بحدّ الصدفة
    assert mean(shares) > 0.6, f"نصيب الخطأ المتوسط {mean(shares):.3f} يجب أن يفوق ٠٫٦"


def test_النسيان_يُبقي_المكافأة_القوية_وينسى_المحايد_القديم() -> None:
    rng = Rng(0xF0F0)
    h = Hippocampus(4)
    meanings: list[list[float]] = []
    for i in range(1, 8):
        m = random_meaning(rng)
        meanings.append(m)
        # الأولى وحدها موسومة بمكافأة قوية وهي أقدم الكل: لو كان النسيان
        # بالأقدمية لذهبت أولاً، وهي بالضبط ما لا يجوز أن يُنسى
        store_episode(h, f"درس {i}", m, i, 1 if i == 1 else 0)
        assert h.count <= 4, "السعة لا تُتجاوز أبداً"

    assert h.count == 4
    assert [e.id for e in h.all] == [1, 5, 6, 7], (
        "تبقى ذات المكافأة القوية والأحدث ثلاثاً، وتُنسى المحايدة القديمة"
    )

    # الاختبار الحقيقي للحذف: هل بقي تقابل الفهرس بين الذكريات وكتلة المفاتيح؟
    # لو انزلق المفتاح لصار الاستدعاء يُخرج ذكرى بمفتاح غيرها.
    first = h.recall(to_vec(meanings[0]), 1, DotPort())
    assert first.best.id == 1
    assert first.best_score > 0.999, f"مفتاح الذكرى الباقية بعد ثلاث عمليات نسيان {first.best_score}"
    newest = h.recall(to_vec(meanings[6]), 1, DotPort())
    assert newest.best.id == 7
    assert newest.best_score > 0.999

    # ذكرى أُعيدت كثيراً في النوم تصير راسخة فلا تُنسى وإن كانت محايدة
    persistent = Hippocampus(3)
    store_episode(persistent, "محايدة مُعادة", random_meaning(rng), 1, 0)
    store_episode(persistent, "محايدة عادية", random_meaning(rng), 2, 0)
    store_episode(persistent, "محايدة أحدث", random_meaning(rng), 3, 0)
    persistent.all[0].replays += 5
    store_episode(persistent, "جديدة", random_meaning(rng), 4, 0)
    assert [e.id for e in persistent.all] == [1, 3, 4], (
        "الرسوخ بالإعادة يحمي الذكرى كما تحميها المكافأة"
    )


def test_الحفظ_والاستعادة_يُبقيان_الذاكرة() -> None:
    rng = Rng(0x1DEA)
    source = Hippocampus(8)
    meanings: list[list[float]] = []
    for i in range(5):
        m = random_meaning(rng)
        meanings.append(m)
        store_episode(source, f"درس {i}", m, 50 + i, 0)
    source.annotate(52, "جوابي", -1)

    wire = json.loads(json.dumps(source.save(), ensure_ascii=False))
    restored = Hippocampus(8)
    restored.load(wire)

    assert restored.count == 5
    assert restored.all[2].reward == -1
    assert restored.all[2].replied == "جوابي"
    found = restored.recall(perturb(meanings[3], Rng(0x2DEA), 0.1), 3, DotPort())
    assert found.best.id == source.all[3].id, "المفاتيح تُبنى من المعنى عند الاستعادة"
    assert found.best_score > 0.9, f"تشابه بعد الاستعادة {found.best_score}"

    # ذكرى جديدة بعد الاستعادة لا يجوز أن تُصادم رقم ذكرى محفوظة
    fresh = store_episode(restored, "بعد الاستعادة", random_meaning(rng), 60, 0)
    assert fresh.id > 5, f"الرقم الجديد {fresh.id} يجب أن يتجاوز أرقام المحفوظ"

    # حالات معطوبة: كلها يجب أن تُتجاهل بصمت وتُبقي ما في الرأس
    before = restored.count
    restored.load({"capacity": 8, "meaning_dim": 7, "next_id": 1, "episodes": []})
    assert restored.count == before, "بُعد معنى مختلف يُرفض كله"
    restored.load(
        {"capacity": 8, "meaning_dim": DIMS.meaning, "next_id": 1, "episodes": "خربان"}
    )
    assert restored.count == before, "حقل ليس مصفوفة يُرفض"
    restored.load(None)
    assert restored.count == before, "حالة معدومة تُرفض"

    # ذكرى واحدة بأبعاد غريبة تُترك وحدها لا تُسقط البقية
    mixed = Hippocampus(8)
    half = json.loads(json.dumps(source.save(), ensure_ascii=False))
    # معنىً لا يُفكّ: ذكرى واحدة تسقط ولا تُسقط البقية
    half["episodes"][1]["m"] = "@@@"
    mixed.load(half)
    assert mixed.count == 4, "الذكرى المعطوبة وحدها تُتجاهل"
    assert not any(e.id == source.all[1].id for e in mixed.all)

    # دماغ محفوظ بسعة أكبر يُقرأ في سعة أصغر فيُبقى الأحدث
    narrow = Hippocampus(3)
    narrow.load(json.loads(json.dumps(source.save(), ensure_ascii=False)))
    assert narrow.count == 3
    assert [e.id for e in narrow.all] == [3, 4, 5]
    assert narrow.recall(to_vec(meanings[4]), 1, DotPort()).best.id == 5


# ————— المهاد —————


def test_البوابة_مفتوحة_نسبياً_عند_الميلاد() -> None:
    port = DotPort()
    thalamus = Thalamus(Rng(0x7A1A))

    silence = thalamus.gate(percept_of([], []), base_intero(), port)
    assert silence.weights == [], "جملة فارغة: أوزان فارغة"
    assert silence.bag.size == DIMS.word
    assert all_finite(silence.bag), "الحصيلة على الفراغ يجب أن تبقى منتهية"
    assert bool((silence.bag == 0).all())
    thalamus.reinforce(1)  # تعزيز بلا بوابة سابقة: لا شيء ولا استثناء

    percept = sample_percept(["بابا", "قطة", "حلوة"], Rng(0x4242))
    opened = thalamus.gate(percept, base_intero(), port)
    assert len(opened.weights) == 3
    for w in opened.weights:
        assert math.isfinite(w)
        # الانحياز الموجب في b هو ما يضمن هذا: وليدٌ بوابته مغلقة لا يتعلّم شيئاً
        assert 0.5 < w < 1, f"وزن الميلاد {w} يجب أن يكون فوق النصف"
    assert all_finite(opened.bag)

    # تمثيلات أقل من الرموز (إدراك ناقص) لا تُقرأ ما بعد النهاية
    short = thalamus.gate(
        percept_of(["واحد", "اثنان", "ثلاثة"], [random_word_vec(Rng(9))]), base_intero(), port
    )
    assert len(short.weights) == 1
    assert all_finite(short.bag)


def test_الحصيلة_متوسط_موزون_بأوزان_البوابة_بالضبط() -> None:
    port = DotPort()
    thalamus = Thalamus(Rng(0x9001))
    words = ["تفاحة", "حمراء", "على", "الطاولة"]
    word_rng = Rng(0x3001)
    vecs = [random_word_vec(word_rng) for _ in words]
    percept = percept_of(words, vecs)

    weights, bag = thalamus.gate(percept, base_intero(), port)
    total = sum(weights)
    assert total > 0

    for d in range(DIMS.word):
        expected = sum(weights[i] * float(vecs[i][d]) for i in range(len(words))) / total
        assert abs(float(bag[d]) - expected) < 1e-5, f"البُعد {d}: {bag[d]} مقابل {expected}"

    # أوزان متساوية معناها متوسط بسيط — حالة مرجعية تكشف أي خطأ في المقام
    if max(weights) - min(weights) < 1e-6:
        flat = vec(DIMS.word)
        for v in vecs:
            flat += v / len(words)
        assert bool((np.abs(bag - flat) < 1e-5).all())
    assert all_finite(bag)


def test_التعزيز_الموجب_يرفع_الانتباه_والسالب_يخفضه() -> None:
    port = DotPort()
    intero = base_intero()
    word_rng = Rng(0x777)
    words = ["تفاحة", "حمراء"]
    percept = percept_of(words, [random_word_vec(word_rng) for _ in words])

    praised = Thalamus(Rng(0x1111))
    before = mean(praised.gate(percept, intero, port).weights)
    for _ in range(40):
        praised.gate(percept, intero, port)
        praised.reinforce(1)
    after_praise = mean(praised.gate(percept, intero, port).weights)
    assert after_praise > before + 0.1, (
        f"المدح المتكرّر: الانتباه {before:.4f} ← {after_praise:.4f}"
    )
    assert after_praise <= 1

    # نفس البذرة كي يكون رقم «قبل» واحداً في الاتجاهين: الفرق أثر الحكم لا أثر التهيئة
    scolded = Thalamus(Rng(0x1111))
    before_scold = mean(scolded.gate(percept, intero, port).weights)
    assert abs(before_scold - before) < 1e-9, "التهيئة نفسها بنفس البذرة"
    for _ in range(40):
        scolded.gate(percept, intero, port)
        scolded.reinforce(-1)
    after_scold = mean(scolded.gate(percept, intero, port).weights)
    assert after_scold < before_scold - 0.1, (
        f"الخطأ المتكرّر: الانتباه {before_scold:.4f} ← {after_scold:.4f}"
    )
    assert after_scold >= 0

    # مدحٌ كلُّه مدح يرفع البوابة على كل كلمة، وهذا هو الصواب لا عيب فيه:
    # المكافأة إشارة على الدور كله لا على كلمة بعينها. التمييز لا يمكن أن
    # يُتعلَّم إلا من تعارض، ولذلك يُختبر في الاختبار التالي لا هنا.
    other = sample_percept(["مطر", "بارد"], Rng(0xABC))
    naive = Thalamus(Rng(0x1111))
    assert mean(praised.gate(other, intero, port).weights) > mean(
        naive.gate(other, intero, port).weights
    )


def test_البوابة_تُميّز_كلمات_المدح_ترتفع_فوق_كلمات_الخطأ() -> None:
    port = DotPort()
    intero = base_intero()
    # جملتان مختلفتا الكلمات: إحداهما يُمدح عليها دائماً والأخرى يُخطَّأ عليها
    # دائماً. هذا هو التعارض الذي يجعل الانتباه انتقائياً بدل أن يكون فتحاً عاماً.
    word_rng = Rng(0x901)
    good = percept_of(["بابا", "حبيبي"], [random_word_vec(word_rng), random_word_vec(word_rng)])
    bad = percept_of(["بلا", "معنى"], [random_word_vec(word_rng), random_word_vec(word_rng)])

    thalamus = Thalamus(Rng(0x5150))
    good_before = mean(thalamus.gate(good, intero, port).weights)
    bad_before = mean(thalamus.gate(bad, intero, port).weights)
    gap_before = good_before - bad_before

    for _ in range(60):
        thalamus.gate(good, intero, port)
        thalamus.reinforce(1)
        thalamus.gate(bad, intero, port)
        thalamus.reinforce(-1)

    good_after = mean(thalamus.gate(good, intero, port).weights)
    bad_after = mean(thalamus.gate(bad, intero, port).weights)
    gap_after = good_after - bad_after

    assert good_after > bad_after, f"{good_after:.4f} يجب أن يفوق {bad_after:.4f}"
    assert gap_after > gap_before + 0.3, (
        f"فرق الانتباه بين المدح والخطأ: {gap_before:.4f} ← {gap_after:.4f}"
    )
    assert good_after > good_before, "كلمات المدح ترتفع"
    assert bad_after < bad_before, "كلمات الخطأ تنخفض"
    # الانحياز المشترك بقي متوازناً لأن المدح والخطأ تساويا عدداً
    assert abs(good_after + bad_after - (good_before + bad_before)) < gap_after


def test_قيم_غير_منتهية_لا_تُنتج_NaN_في_الحصيلة() -> None:
    port = DotPort()
    thalamus = Thalamus(Rng(0x2222))

    poisoned = vec(DIMS.word)
    poisoned.fill(0.1)
    poisoned[0] = math.nan
    poisoned[1] = math.inf
    poisoned[2] = -math.inf
    zeroed = vec(DIMS.word)
    percept = percept_of(
        ["مسموم", "صفري", "سليم"], [poisoned, zeroed, random_word_vec(Rng(0x3333))]
    )

    gated = thalamus.gate(percept, base_intero(), port)
    assert len(gated.weights) == 3
    for w in gated.weights:
        assert math.isfinite(w) and 0 <= w <= 1, f"وزن {w}"
    assert all_finite(gated.bag), "الحصيلة يجب أن تخلو من NaN مهما كان الدخل"

    # حالة داخلية معطوبة كذلك: البوابة تُقصّ لا تنفجر
    broken = Interoception(
        arousal=math.nan,
        fatigue=math.inf,
        curiosity=-5,
        familiarity=12,
        boredom=-math.inf,
        confidence=0.5,
    )
    survived = thalamus.gate(percept, broken, port)
    for w in survived.weights:
        assert math.isfinite(w)
    assert all_finite(survived.bag)

    # ثم تعزيز فوق هذا كله لا يجوز أن يفسد الأوزان
    thalamus.reinforce(-1)
    thalamus.reinforce(math.nan)
    thalamus.reinforce(1)
    after = thalamus.gate(percept, base_intero(), port)
    for w in after.weights:
        assert math.isfinite(w)
    assert all_finite(after.bag)


def test_حفظ_البوابة_واستعادتها_والمعطوب_لا_يُسقطها() -> None:
    port = DotPort()
    intero = base_intero()
    percept = sample_percept(["علّمني", "أكثر"], Rng(0x51))

    trained = Thalamus(Rng(0x6161))
    for _ in range(30):
        trained.gate(percept, intero, port)
        trained.reinforce(1)
    learned = mean(trained.gate(percept, intero, port).weights)

    wire = json.loads(json.dumps(trained.save(), ensure_ascii=False))
    # بذرة مختلفة كي يكون التشابه بعد الاستعادة أثر الحالة المحفوظة لا التهيئة
    revived = Thalamus(Rng(0xDEAD))
    naive = mean(revived.gate(percept, intero, port).weights)
    revived.load(wire)
    restored = mean(revived.gate(percept, intero, port).weights)
    assert abs(restored - learned) < 1e-6, f"{restored} مقابل {learned}"
    assert abs(restored - naive) > 1e-6, "الاستعادة يجب أن تغيّر شيئاً فعلاً"

    gate = wire["gate"]
    corrupt: list[object] = [
        {"in_dim": 3, "gate": gate},
        {"in_dim": GATE_IN, "gate": {**gate, "in_dim": 3}},
        {"in_dim": GATE_IN, "gate": {**gate, "w": [1, 2, 3]}},
        {"in_dim": GATE_IN, "gate": {**gate, "w": [0.1] * (GATE_IN + 5)}},
        {"in_dim": GATE_IN, "gate": {**gate, "w": [math.nan] * GATE_IN}},
        {"in_dim": GATE_IN, "gate": {**gate, "b": []}},
        {"in_dim": GATE_IN, "gate": {**gate, "steps": math.nan}},
        None,
        {"in_dim": GATE_IN},
    ]
    for state in corrupt:
        revived.load(state)
        survived = mean(revived.gate(percept, intero, port).weights)
        assert abs(survived - learned) < 1e-6, (
            "الحالة المعطوبة لا يجوز أن تُغيّر البوابة ولا أن ترمي"
        )


# ————— الطبقة التي لا تُنسى —————
#
# كان النسيان يُقيَّم بـ«المكافأة + الإعادات + الحداثة» ويُنسى الأدنى، وذاك بعينه
# ما يحذف **النادرَ المهمّ**: درسٌ قيل مرّةً، لم يُسأل عنه فلم يُحكَم عليه، ولم
# يُعَد في نومٍ لأنه لم يُذكر — فقيمتُه أدنى ما في الحُصين، وهو قد يكون اسم أمّه.


def meaning_of(n: int) -> list[float]:
    """معنىً مصطنعٌ ثابتٌ بطول العقد — لا عشوائيةَ فيه فتتكرّر النتيجة."""
    return [math.sin(n + i) * 0.1 for i in range(DIMS.meaning)]


def test_ما_حكم_عليه_الأب_لا_يُنسى() -> None:
    h = Hippocampus(10)
    h.store(
        said="أمي اسمها فاطمة", tokens=(), meaning=meaning_of(1), intent="TEACH_FACT",
        subject="امي", object="فاطمه", relation="جنس", replied=None, reward=1, tick=1,
    )
    for i in range(40):
        h.store(
            said=f"كلام {i}", tokens=(), meaning=meaning_of(i + 10), intent="CHITCHAT",
            subject=None, object=None, relation=None, replied=None, reward=0, tick=10 + i,
        )
    assert h.count == 10
    assert any("فاطمة" in e.said for e in h.all), (
        "نُسي أوّلُ ما حُكم عليه — وهو النادرُ المهمّ بعينه"
    )
    assert h.protected_count == 1


def test_وما_رسخ_بالتثبيت_يُرقّى_فوق_النسيان() -> None:
    h = Hippocampus(6)
    rare = h.store(
        said="الزقفوط نبات", tokens=(), meaning=meaning_of(2), intent="TEACH_FACT",
        subject="زقفوط", object="نبات", relation="جنس", replied=None, reward=0, tick=1,
    )
    # ثلاث إعاداتٍ في النوم تُصيّرها معرفةً لا حادثة
    rare.replays = 3
    for i in range(20):
        h.store(
            said=f"كلام {i}", tokens=(), meaning=meaning_of(i + 30), intent="CHITCHAT",
            subject=None, object=None, relation=None, replied=None, reward=0, tick=5 + i,
        )
    assert any("الزقفوط" in e.said for e in h.all)


def test_ولا_يمتنع_عن_التعلّم_لو_امتلأ_بالمحميّ() -> None:
    h = Hippocampus(4)
    for i in range(12):
        h.store(
            said=f"درس {i}", tokens=(), meaning=meaning_of(i), intent="TEACH_FACT",
            subject=None, object=None, relation=None, replied=None, reward=1, tick=i,
        )
    # دماغٌ يرفض أن يتعلّم لأن ذاكرته امتلأت بالمحميّ أسوأ من دماغٍ ينسى أقدم ما
    # حُمي: فالأقدم يسقط، ويبقى الأحدث.
    assert h.count == 4
    assert any(e.said == "درس 11" for e in h.all)


# ————— حجمُ ما يُكتب على الجهاز —————
#
# التطبيق يحفظ الدماغ كاملاً **بعد كل درس**، لأن جهازاً يُقفل فجأةً لا ينتظر
# إذناً. فحجمُ الملف كلفةٌ تُدفع في كل جملة لا مرّةً عند الإغلاق.


def test_الأوزان_تُكتب_بايتاتٍ_لا_نصّاً_عشرياً() -> None:
    h = Hippocampus(50)
    for i in range(50):
        h.store(
            said=f"الزقفوط{i} حيوان", tokens=(), meaning=meaning_of(i), intent="TEACH_FACT",
            subject=f"زقفوط{i}", object="حيوان", relation="جنس", replied=None, reward=0, tick=i,
        )
    size = len(json.dumps(h.save(), ensure_ascii=False)) / 50
    # قِيس قبل الضغط: ١٣٠٠ بايتاً للذكرى — أي أن سعة ١٦٣٨٤ تعني عشرين ميغابايت
    assert size < 700, f"الذكرى {round(size)} بايتاً على الجهاز"


def test_والدماغ_المحفوظ_بالصورة_القديمة_يُقرأ_ولا_يُفقَد() -> None:
    source = Hippocampus(8)
    source.store(
        said="القطة حيوان", tokens=("القطه", "حيوان"), meaning=meaning_of(3),
        intent="TEACH_FACT", subject="قطه", object="حيوان", relation="جنس",
        replied=None, reward=0, tick=1,
    )
    # صورةُ ما قبل الضغط: مصفوفةُ أرقامٍ باسم `meaning` لا حروفٌ باسم `m`
    legacy = json.loads(json.dumps(source.save(), ensure_ascii=False))
    legacy["episodes"][0].pop("m")
    legacy["episodes"][0]["meaning"] = meaning_of(3)
    revived = Hippocampus(8)
    revived.load(legacy)
    assert revived.count == 1, "ضاع دماغٌ قديم لأن صيغة الحفظ تغيّرت"
    assert revived.all[0].said == "القطة حيوان"
