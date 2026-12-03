"""————— قارئُ الحروف: ما يُختبر بلا أوزان —————

الرياضياتُ وتطبيعُ الصورة والنصّ. أمّا **القراءة نفسها** (هل تقرأ العينُ صفحةً؟)
فاختبارُها في `test_scan.py` لأنها تحتاج الأوزان المدرَّبة.

والتدرّجاتُ تُقارَن بالفرق العددي بدقّة float64: خطأٌ صامتٌ في الانتشار الخلفي أو
في CTC لا يُرى في أيّ رقم — يبدو التعليمُ سليماً ثم لا يتعلّم — وقد كلّف هذا في
مشاريع كثيرة أياماً. فيُقتَل هنا قبل أن يُدرَّب شيء.
"""

from __future__ import annotations

import numpy as np

from zubair.brain.core import letters as L


def _rel(a: float, b: float) -> float:
    return abs(a - b) / (abs(a) + abs(b) + 1e-3)


def test_تدرّج_CTC_يطابق_الفرق_العددي() -> None:
    rng = np.random.default_rng(1)
    b, t, c = 3, 14, L.CLASSES
    logits = rng.standard_normal((b, t, c)) * 0.7
    steps = np.array([14, 11, 9])
    labels = [[3, 5, 5, 9], [7, 2], [4, 4, 4]]  # ومنها تكرارٌ متتالٍ: يحتاج فراغاً بين الحرفين
    _, grad, chars = L.ctc_loss_grad(logits.astype(np.float32), steps, labels)
    assert chars == 9

    worst = 0.0
    for _ in range(30):
        i, j, k = rng.integers(b), rng.integers(steps[rng.integers(b)]), rng.integers(c)
        j = min(j, steps[i] - 1)
        up, down = logits.copy(), logits.copy()
        up[i, j, k] += 1e-2
        down[i, j, k] -= 1e-2
        numeric = (
            L.ctc_loss_grad(up.astype(np.float32), steps, labels)[0]
            - L.ctc_loss_grad(down.astype(np.float32), steps, labels)[0]
        ) / 2e-2
        worst = max(worst, abs(numeric - grad[i, j, k]))
    assert worst < 5e-3, f"أسوأ فرقٍ مطلق {worst}"
    assert np.abs(grad[2, 9:]).max() == 0.0, "ما بعد نهاية السطر بلا تدرّج"


def test_تدرّج_الشبكة_يطابق_الفرق_العددي_بدقّة_float64() -> None:
    rng = np.random.default_rng(11)
    net = L.LetterNet(seed=9)
    net.params = {k: v.astype(np.float64) for k, v in net.params.items()}
    x = rng.random((2, L.LINE_H, 40))
    widths = np.array([40, 30])
    weights = rng.standard_normal((2, net.steps_for(40), L.CLASSES))
    valid = np.array([net.steps_for(int(w)) for w in widths])
    mask = (np.arange(weights.shape[1])[None, :] < valid[:, None])[:, :, None]

    def objective() -> float:
        return float((net.forward(x, widths) * weights * mask).sum())

    net.forward(x, widths)
    grads = net.backward(weights * mask)
    assert set(grads) == set(net.params), "تدرّجٌ لكل مُعامِل"
    for name in ("W1", "W3", "W4", "Wo", "g1", "e2", "g3", "b4"):
        param = net.params[name]
        worst = 0.0
        for _ in range(25):
            at = tuple(rng.integers(s) for s in param.shape)
            old = param[at]
            param[at] = old + 1e-5
            up = objective()
            param[at] = old - 1e-5
            down = objective()
            param[at] = old
            worst = max(worst, _rel((up - down) / 2e-5, grads[name][at]))
        assert worst < 1e-3, f"{name}: خطأٌ نسبيٌّ {worst}"


def test_الشبكة_تحفظ_أسطراً_قليلة_فتثبت_قدرتها_على_التعلّم() -> None:
    """أدنى ما يُطلَب: أن تنخفض الخسارة على أمثلةٍ ثابتة. شبكةٌ لا تفعل هذا مكسورة."""
    rng = np.random.default_rng(5)
    net = L.LetterNet(seed=2)
    strips = [(rng.random((L.LINE_H, 60)) > 0.8).astype(np.float32) for _ in range(4)]
    labels = [[3, 9, 12], [5, 5, 8], [20, 2], [7, 14, 6]]
    x = np.stack(strips)
    widths = np.full(4, 60)
    steps = np.full(4, net.steps_for(60))

    def loss() -> float:
        total, _, chars = L.ctc_loss_grad(net.forward(x, widths), steps, labels)
        return total / chars

    before = loss()
    m = {k: np.zeros_like(v) for k, v in net.params.items()}
    for _ in range(60):
        logits = net.forward(x, widths)
        _, dlogits, chars = L.ctc_loss_grad(logits, steps, labels)
        for k, g in net.backward(dlogits / chars).items():
            m[k] = 0.9 * m[k] + g
            net.params[k] -= (0.01 * m[k]).astype(np.float32)
    assert loss() < before * 0.5, f"الخسارة لم تنزل: {before} ← {loss()}"


def test_تطبيع_النصّ_يُسقط_ما_لا_يُقرأ_ولا_يُصلحه_صامتاً() -> None:
    assert L.clean("الشَّمْسُ نَجْمٌ") == "الشمس نجم", "التشكيل يسقط"
    assert L.clean("سنة ٢٠٠٦") == "سنة 2006", "الأرقام الهندية تُردّ إلى اللاتينية"
    assert L.clean("  كلمة   وكلمة  ") == "كلمة وكلمة", "الفراغات تُطوى"
    assert L.clean("زبير Zubair") is None, "لاتينيةٌ لا تُقرأ: يسقط السطر كلُّه"
    assert L.clean("كتاب ★") is None, "رمزٌ غريب كذلك"
    assert L.clean("   ") is None


def test_ترتيب_الصورة_عوديّ_ويُبقي_الأرقام_ويُبدّل_الأقواس() -> None:
    """أخطرُ اختبارٍ هنا. العربيةُ تُقرأ من اليمين والشبكةُ تمسح من اليسار، فتسميةٌ بترتيب
    القراءة تعكس ما تراه الشبكة: لا محاذاةَ CTC رتيبة، فتحفظ الأسطر ولا تقرأ (CER ٠٫٧٧ بدل
    ٠٫٠٥ بعد ٥٠٠ خطوة على البيانات نفسها — وأُهدرت ساعاتٌ قبل أن يُكتشف)."""
    for logical in (
        "عدد سكان هذه القرية هو 304 في سنة 2006",
        "كلمة (بين قوسين) و«اقتباس» 3.5 و10:30",
        "بسيط",
        "",
    ):
        assert L.visual(L.visual(logical)) == logical, "عوديّة: الذهابُ والإيابُ عمليةٌ واحدة"

    # الحرفُ الأوّل في القراءة هو الأيمنُ في الصورة، فهو **الأخير** في ترتيب الصورة
    assert L.visual("اب")[-1] == "ا" and L.visual("اب")[0] == "ب"
    # الأرقامُ تبقى بترتيبها: تُكتب من اليسار إلى اليمين حتى داخل العربية
    assert "2006" in L.visual("سنة 2006") and "304" in L.visual("هو 304 في")
    assert "3.5" in L.visual("و 3.5 و") and "10:30" in L.visual("الساعة 10:30")
    # القوسُ الأوّل منطقياً يُرسَم مقلوباً في اليمين
    assert L.visual("(س)") == "(س)"
    assert L.visual("(سب)") == "(بس)"


def test_فكّ_CTC_يطوي_المكرَّر_ويحذف_الفراغ() -> None:
    a, b = L.CHARS.index("ا") + 1, L.CHARS.index("ب") + 1
    assert L.decode_greedy(np.array([a, a, 0, a, b, b, 0, 0])) == "ااب"
    assert L.decode_greedy(np.array([0, 0, 0])) == ""


def test_التصغير_بمتوسّط_المساحة_يحفظ_متوسّط_الحبر() -> None:
    rng = np.random.default_rng(3)
    img = rng.random((37, 101)).astype(np.float32)
    for h, w in ((20, 50), (74, 202), (37, 101), (11, 13)):
        out = L.area_resize(img, h, w)
        assert out.shape == (h, w)
        assert abs(out.mean() - img.mean()) < 0.02, (h, w)


def test_شريط_السطر_بارتفاع_ثابت_ووسطُ_حبره_في_وسطه() -> None:
    ink = np.zeros((120, 400), np.float32)
    ink[40:80, 30:370] = 1.0  # سطرٌ حبرُه ٤٠ صفّاً
    strip = L.fit_line(ink, scale=0.5)
    assert strip is not None and strip.shape[0] == L.LINE_H
    rows = np.flatnonzero(strip.max(axis=1) > 0.2)
    assert abs((rows[0] + rows[-1]) / 2 - (L.LINE_H - 1) / 2) <= 1.0
    assert L.fit_line(np.zeros((50, 50), np.float32), 1.0) is None, "صفحةٌ بلا حبر لا شريط لها"


def test_سطرٌ_أطول_من_الشريط_يُصغَّر_ولا_يُقصّ() -> None:
    ink = np.zeros((200, 300), np.float32)
    ink[10:190, 10:290] = 1.0
    strip = L.fit_line(ink, scale=1.0)
    assert strip is not None and strip.shape[0] == L.LINE_H
    assert strip.max() > 0.9, "الحبرُ كلُّه حاضر بعد التصغير"
