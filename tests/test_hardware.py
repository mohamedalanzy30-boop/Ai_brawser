"""————— اختبار العتاد والحفظ والنمو —————

موضع حساسية خاصة: الأب طلب أن يعمل الدماغ على المعالج العصبي. فأهم ما يُختبر هنا
ليس السرعة بل **الصدق**: أن لا يُسمّى المعالج العادي معالجاً عصبياً في نصّ يقرؤه،
وأن لا يقول سجل النمو تقدّماً حيث وقع تراجع.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from zubair.brain.core.growth import WINDOW, accuracy_of, summarize
from zubair.brain.core.npu import best_accelerator, cpu_compute, reset_accelerator
from zubair.brain.core.persist import MemoryStorage, device_storage, quota_hint
from zubair.brain.core.tensor import cosine, vec
from zubair.brain.core.types import MAX_SENTENCE_WORDS, GrowthMetrics

ARABIC = re.compile("[؀-ۿ]")


# ————— نواة الحساب على المعالج —————


def test_ضرب_المصفوفة_يطابق_حساباً_مرجعياً_محسوباً_بيدنا() -> None:
    compute = cpu_compute()
    # W شكلها (٣ دخل × ٢ خرج) بترتيب الصفوف
    w = np.asarray([1, 2, 3, 4, 5, 6], dtype=np.float32)
    b = np.asarray([0.5, -0.5], dtype=np.float32)
    x = np.asarray([1, 0, 2], dtype=np.float32)

    # بالحساب اليدوي: y0 = 1×1 + 0×3 + 2×5 + 0.5 = 11.5، وy1 = 1×2 + 0×4 + 2×6 − 0.5 = 13.5
    linear = compute.dense(x, w, b, 3, 2, "none")
    assert abs(float(linear[0]) - 11.5) < 1e-5, f"y0 = {linear[0]}"
    assert abs(float(linear[1]) - 13.5) < 1e-5, f"y1 = {linear[1]}"

    tanh_out = compute.dense(x, w, b, 3, 2, "tanh")
    assert abs(float(tanh_out[0]) - math.tanh(11.5)) < 1e-5, "وtanh مطبّق على النتيجة"

    sigmoid_out = compute.dense(x, w, b, 3, 2, "sigmoid")
    assert 0.999 < float(sigmoid_out[0]) <= 1, "وsigmoid في مجاله"

    negative = compute.dense(np.asarray([-1, 0, -2], dtype=np.float32), w, b, 3, 2, "relu")
    assert float(negative[0]) == 0, "وrelu تقصّ السالب"


def test_البحث_في_الذاكرة_يطابق_التشابه_الجيبي_مفتاحاً_مفتاحاً() -> None:
    compute = cpu_compute()
    dim = 4
    count = 5
    keys = vec(count * dim)
    query = np.asarray([1, 0, 0, 0], dtype=np.float32)

    # مفاتيح مُسوّاة الطول كما يخزّنها الحُصين، فالضرب الداخلي يساوي التشابه الجيبي
    rows = [[1, 0, 0, 0], [0, 1, 0, 0], [0.7071, 0.7071, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1]]
    for i, row in enumerate(rows):
        keys[i * dim : (i + 1) * dim] = row

    scores = compute.similarities(query, keys, count, dim)
    assert scores.size == count
    for i, row in enumerate(rows):
        expected = cosine(query, np.asarray(row, dtype=np.float32))
        assert abs(float(scores[i]) - expected) < 1e-4, (
            f"المفتاح {i}: {scores[i]} والمنتظر {expected}"
        )


def test_البحث_في_ذاكرة_فارغة_لا_ينهار() -> None:
    compute = cpu_compute()
    assert compute.similarities(vec(4), vec(0), 0, 4).size == 0


# ————— المعالج العصبي: الصدق أولاً —————


async def test_بلا_معالج_عصبي_يقول_ذلك_صريحاً_ولا_يزعم_غيره() -> None:
    # خارج تطبيق أندرويد لا جسرَ Hexagon: هذه هي الحال في كل اختبار
    reset_accelerator()
    accelerator = await best_accelerator()
    assert accelerator.unit == "cpu", "يُفصح أنه المعالج العادي"

    report = accelerator
    assert report.unit == "cpu"
    assert "معالج جهازك" in report.describe_ar, f"يسمّيه بما هو: «{report.describe_ar}»"
    assert "لا معالج عصبي" in report.describe_ar, (
        f"وينفي المعالج العصبي صراحةً: «{report.describe_ar}»"
    )
    assert report.details, "ويشرح السبب للتشخيص"
    assert ARABIC.search(report.describe_ar), "بالعربية كي يقرأه الأب"

    accelerator.dispose()
    reset_accelerator()


async def test_المسرّع_البديل_يعطي_نفس_أرقام_المعالج_بالضبط() -> None:
    reset_accelerator()
    accelerator = await best_accelerator()
    compute = cpu_compute()
    dim = 8
    count = 12
    keys = np.asarray([math.sin(i * 0.37) for i in range(count * dim)], dtype=np.float32)
    query = np.asarray([math.cos(i * 0.11) for i in range(dim)], dtype=np.float32)

    via_accel = await accelerator.similarities(query, keys, count, dim)
    via_cpu = compute.similarities(query, keys, count, dim)
    assert via_accel.size == via_cpu.size
    for i in range(count):
        assert abs(float(via_accel[i]) - float(via_cpu[i])) < 1e-5, (
            f"المفتاح {i}: المسرّع {via_accel[i]} والمعالج {via_cpu[i]}"
        )
    accelerator.dispose()
    reset_accelerator()


async def test_استدعاء_المسرّع_مرتين_لا_يُفسد_حالته() -> None:
    reset_accelerator()
    accelerator = await best_accelerator()
    keys = vec(4 * 3)
    keys.fill(0.5)
    query = np.asarray([1, 0, 0], dtype=np.float32)
    first = await accelerator.similarities(query, keys, 4, 3)
    second = await accelerator.similarities(query, keys, 4, 3)
    assert np.array_equal(first, second), "نتيجة ثابتة"
    accelerator.dispose()
    accelerator.dispose()  # والتحرير مرتين لا يرمي
    reset_accelerator()


# ————— الحفظ —————


async def test_التخزين_في_الذاكرة_يحفظ_ويقرأ_ويمحو() -> None:
    storage = MemoryStorage()
    assert await storage.read("لا يوجد") is None, "مفتاح غائب يعيد None لا يرمي"
    await storage.write("دماغ", '{"نسخة":1}')
    assert await storage.read("دماغ") == '{"نسخة":1}'
    await storage.write("دماغ", "جديد")
    assert await storage.read("دماغ") == "جديد", "والكتابة تستبدل"
    await storage.remove("دماغ")
    assert await storage.read("دماغ") is None
    await storage.remove("غير موجود")  # ومحو غير الموجود لا يرمي
    assert "مؤقتة" in storage.describe_ar, "ويُفصح أنه لا يبقى بعد الإغلاق"


async def test_تخزين_الجهاز_يعمل_فعلاً_لا_أن_يسقط_صامتاً(tmp_path: Path) -> None:
    # الشرط الذي يجعل الدماغ قابلاً للاختبار: طبقة الحفظ لا تفترض متصفّحاً
    storage = device_storage(tmp_path / "زبير")
    await storage.write("اختبار", "قيمة")
    assert await storage.read("اختبار") == "قيمة", "ويعمل فعلاً لا أن يسقط صامتاً"
    await storage.remove("اختبار")
    assert await storage.read("اختبار") is None
    assert storage.describe_ar, "ويقول للأب أين حُفظ دماغ ابنه"


async def test_الكتابة_ذرّية_فلا_يبقى_نصفُ_دماغ(tmp_path: Path) -> None:
    """جوالٌ يُقفل في منتصف كتابةٍ عادية يترك ملفاً نصفه دماغ — والاستبدال الذرّي
    يمنع ذلك: إمّا القديم كاملاً أو الجديد كاملاً.
    """
    storage = device_storage(tmp_path / "ذرّي")
    await storage.write("دماغ", "الأول")
    await storage.write("دماغ", "الثاني")
    assert await storage.read("دماغ") == "الثاني"
    # ولا يبقى ملفٌّ مؤقّت بعد الاستبدال
    leftovers = list((tmp_path / "ذرّي").glob("*.tmp"))
    assert leftovers == [], f"بقيت ملفات مؤقّتة: {leftovers}"


async def test_قياس_الحجم_لا_يرمي(tmp_path: Path) -> None:
    storage = device_storage(tmp_path / "حجم")
    await storage.write("دماغ", "x" * 1000)
    used, note = await quota_hint(storage)
    assert used is None or isinstance(used, int)
    assert note and ARABIC.search(note), f"يشرح بالعربية: «{note}»"
    # وتخزينٌ في الذاكرة لا حجمَ له على القرص، ويُقال ذلك لا يُخترَع رقم
    _, memory_note = await quota_hint(MemoryStorage())
    assert ARABIC.search(memory_note)


# ————— سجل النمو —————


def test_حدُّ_الجملة_واحدٌ_لا_سُلَّم_أطوار() -> None:
    # كان هنا اختبارُ حدود المراحل — وليدٌ إلى اثنتي عشرة كلمة، ثم مُهد، ثم طفل.
    # وقد حُذف السُّلّم كلُّه بطلب الأب: النموّ في ما يعرف لا في رخصةٍ ينالها
    # بعدد كلماته. فبقي حدٌّ واحد للوضوح.
    assert MAX_SENTENCE_WORDS >= 20, f"جملةٌ تامّة لا مقصوصة ({MAX_SENTENCE_WORDS} كلمة)"
    assert MAX_SENTENCE_WORDS <= 40, "وحدٌّ للوضوح: ما تجاوزه ثرثرة"


def test_نسبة_الإصابة_تُحسب_من_نافذتين_لا_من_واحدة() -> None:
    assert accuracy_of([]) == (0, 0), "الفارغ صفر لا NaN"

    # أقلّ من نافذة: كلها حديثة ولا سابقة لها
    few = accuracy_of([1, 1, -1, 1])
    assert abs(few.recent - 0.75) < 1e-9, f"٣ من ٤ = {few.recent}"
    assert few.previous == 0

    # نافذتان تامّتان: عشرون خطأ ثم عشرون صواباً
    exact = accuracy_of([-1] * WINDOW + [1] * WINDOW)
    assert exact.recent == 1, "الحديثة كلها صواب"
    assert exact.previous == 0, "والسابقة كلها خطأ"

    # خمسة وأربعون حكماً: تُقرأ النافذتان الأخيرتان لا الأولى
    long = accuracy_of([1] * 25 + [-1] * WINDOW)
    assert long.recent == 0, "آخر عشرين خطأ"
    assert long.previous == 1, "والعشرون قبلها صواب"


def metrics(recent: float, previous: float, lessons: int = 30, vocab: int = 34) -> GrowthMetrics:
    return GrowthMetrics(
        ticks=100, lessons=lessons, vocab=vocab, facts=12, facts_inherited=8,
        facts_from_father=4, facts_read=0, objects_seen=3, episodes=80,
        episodes_protected=12, questions_asked=9,
        recent_accuracy=recent, previous_accuracy=previous, sleeps=2,
    )


def test_سجل_النمو_يقول_التراجع_ولا_يُجمّله() -> None:
    falling = summarize(metrics(0.4, 0.65))
    assert re.search("هبطت|تراجع", falling), f"يقول الهبوط: «{falling}»"
    assert not re.search("أعلى|تقدّم", falling), "ولا يزعم تقدّماً"
    assert "40" in falling and "65" in falling, "ويعرض الرقمين للمقارنة"

    rising = summarize(metrics(0.7, 0.45))
    assert "أعلى" in rising, f"ويقول الارتفاع حين يقع: «{rising}»"

    flat = summarize(metrics(0.5, 0.5))
    assert re.search("ثابتة|بلا تقدّم", flat), f"والثبات ثبات: «{flat}»"

    untaught = summarize(metrics(0, 0, 0, 0))
    assert "لم تُعلّمه" in untaught, f"ومن لم يُعلَّم يُقال له ذلك: «{untaught}»"


def test_الجملة_التي_يقرؤها_الأب_صحيحة_عربية_وفيها_أرقامه() -> None:
    text = summarize(metrics(0.55, 0.3))
    assert ARABIC.search(text), "عربية"
    assert "34" in text, "وفيها عدد كلماته"
    assert "حقيقة" in text or "كلمة" in text, "وما يعرفه لا اسمَ طورٍ"
    assert text.strip().endswith("."), "وجملة تامة"
    assert "NaN" not in text and "None" not in text, "ولا قيمة عطبة"
