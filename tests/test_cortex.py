"""الأعمدةُ القشرية (2026-12-03) — آلياتٌ لا نتائجُ مكتوبة، ولكلّ آليةٍ نسخةٌ محذوفة تسقط بلاها.

ما يحرسه هذا الملف:
 ١) **التناثر**: ٢٪ من الأعمدة الصغرى في كلّ لحظة، ورموزٌ مختلفة لا تتداخل، والضجيجُ لا يمحو الرمز.
 ٢) **التوقّع بالسياق**: «ج» بعد «أ ب» غيرُ «ج» بعد «س ب» — وعمودٌ بخليةٍ واحدة (بلا سياق) لا يفرّق.
 ٣) **المفاجأة**: تهبط على ما تعلّمه وتبقى على الجديد؛ وبلا تعلّم لا تهبط.
 ٤) **النموّ والتقليم**: تنبت الوصلاتُ حين يخطئ التوقّع وحده، ويُقلَّم ما توقّع ما لم يأتِ؛ وبلا عقاب لا يُقلَّم.
    والعقابُ في الانفجار (نسخةُ الإزالة `punish_in_burst`) يوقف التعلّم — العطبُ الذي قِيس فبُني عليه.
 ٥) **التصويت**: أعمدةٌ كثيرة تتّفق على الشيء أسرعَ من عمودٍ وحده، وبلا تصويت لا تسرع.
 ٦) **الحفظ والاستقلال**: ما تعلّمه يُحفَظ ويُستعاد، ولا تستورد الدماغَ ولا يستوردها (لا يقرؤها قرارٌ بعد).
"""

from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.cortex import PARAMS, Column, Cortex, DenseEncoder, Params, Segments, TokenEncoder

ROOT = Path(__file__).resolve().parent.parent / "zubair"
ENC = TokenEncoder(PARAMS)

#: تسلسلاتٌ من الدرجة العليا: الوسطُ مشترك، والنهايةُ تحدّدها البداية وحدها
HIGH_ORDER = [list("أبجده"), list("سبجدي"), list("كبجدل")]


def _settle(col: Column, seqs: list[list[str]], passes: int = 5) -> None:
    for _ in range(passes):
        for seq in seqs:
            for t in seq:
                col.pooler.compute(ENC.encode(t), learn=True)


def _train(col: Column, seqs: list[list[str]], passes: int) -> None:
    for _ in range(passes):
        for seq in seqs:
            col.sequence.reset()
            for t in seq:
                col.sense(ENC.encode(t), learn=True)


def _code(col: Column, token: str) -> np.ndarray:
    return col.pooler.compute(ENC.encode(token), learn=False)


def _predicts(col: Column, prefix: list[str], token: str) -> float:
    """أيُّ نسبةٍ من أعمدة `token` الصغرى يتوقّعها العمودُ بعد `prefix`."""
    col.sequence.reset()
    for t in prefix:
        col.sense(ENC.encode(t), learn=False)
    target = _code(col, token)
    return len(np.intersect1d(col.last.predicted_next, target)) / len(target)


def _trained(params: Params = PARAMS, passes: int = 30, seqs: list[list[str]] = HIGH_ORDER) -> Column:
    col = Column(0, 1, params, seed=7)
    _settle(col, seqs)
    _train(col, seqs, passes)
    return col


# ————— ١) التناثر —————


def test_في_كلّ_لحظةٍ_يشتعل_جزءان_من_مئة_من_الأعمدة_الصغرى() -> None:
    col = Column(0, 1, PARAMS, seed=1)
    for i in range(200):
        mc = col.sense(ENC.encode(f"ر{i % 60}"), learn=True)
        assert len(mc) == PARAMS.active_minicolumns
    assert PARAMS.active_minicolumns / PARAMS.minicolumns == pytest.approx(0.02, abs=0.002)


def _noise_kept(col: Column, tokens: list[str]) -> float:
    """نسبةُ ما يبقى من ترميز الرمز حين تُستبدل ٣٠٪ من خانات مدخله بخاناتٍ عشوائية."""
    rng = np.random.default_rng(0)
    kept = []
    for t in tokens:
        clean = _code(col, t)
        sdr = ENC.encode(t).copy()
        swap = rng.choice(len(sdr), size=6, replace=False)
        sdr[swap] = rng.choice(np.setdiff1d(np.arange(PARAMS.input_bits), sdr), size=6, replace=False)
        kept.append(len(np.intersect1d(col.pooler.compute(np.sort(sdr), learn=False), clean)) / len(clean))
    return float(np.mean(kept))


def test_رموزٌ_مختلفة_لا_تتداخل_والضجيج_لا_يمحو_الرمز_بعد_التعلّم_وحده() -> None:
    """والإزالة: بلا تعلّمٍ هيبيٍّ في الوصلات الأمامية يبقى من الرمز نحو ثلثه (قِيس ٠٫٣١ على بذور التطوير)."""
    tokens = [f"ر{i}" for i in range(200)]
    naive = Column(0, 1, PARAMS, seed=2)
    col = Column(0, 1, PARAMS, seed=2)
    _settle(col, [tokens])
    codes = [_code(col, t) for t in tokens]
    assert len({tuple(c) for c in codes}) == len(tokens)
    overlaps = [len(np.intersect1d(a, b)) for i, a in enumerate(codes) for b in codes[i + 1 :]]
    assert np.mean(overlaps) < 0.1 * PARAMS.active_minicolumns
    assert _noise_kept(col, tokens) >= 0.85
    assert _noise_kept(naive, tokens) <= 0.5


def test_المتّجهان_المتقاربان_يتداخلان_والمتباعدان_لا() -> None:
    enc = DenseEncoder(64)
    rng = np.random.default_rng(3)
    v = rng.normal(size=64)
    near = enc.encode(v + 0.1 * rng.normal(size=64))
    far = enc.encode(rng.normal(size=64))
    base = enc.encode(v)
    assert len(np.intersect1d(base, near)) > 3 * len(np.intersect1d(base, far))


# ————— ٢) التوقّع بالسياق —————


def test_يتوقّع_ما_بعد_الرمز_بسياقه_لا_بالرمز_وحده() -> None:
    col = _trained()
    assert _predicts(col, list("أبجد"), "ه") >= 0.8
    assert _predicts(col, list("أبجد"), "ي") <= 0.2
    assert _predicts(col, list("سبجد"), "ي") >= 0.8
    assert _predicts(col, list("سبجد"), "ه") <= 0.2


def test_بلا_خلايا_للسياق_لا_يعرف_أيَّ_نهايةٍ_تأتي() -> None:
    """نسخةُ الإزالة: عمودٌ بخليةٍ واحدة في كلّ عمودٍ صغير لا يعرف إلا الرمزَ السابق. و«د» يتبعها ثلاثُ نهاياتٍ بالتساوي، فكلُّ
    توقّعٍ منها يصدق مرّةً ويخطئ مرّتين، والعقابُ (٠٫٠٥ مرّتين) يغلب التقويةَ (٠٫١ مرّة): فلا يتوقّع شيئاً — يتوقّع العمودُ ما يصدق
    أكثرَ من ثلث المرّات وحده."""
    col = _trained(replace(PARAMS, cells_per_minicolumn=1))
    for prefix, ending in (("أبجد", "ه"), ("سبجد", "ي"), ("كبجد", "ل")):
        assert _predicts(col, list(prefix), ending) < 0.8, "بلا سياقٍ لا يفرّق"
    assert _predicts(col, list("أبج"), "د") >= 0.8, "وما لا يحتاج سياقاً يتعلّمه"


# ————— ٣) المفاجأة —————


def _surprise(col: Column, seqs: list[list[str]]) -> float:
    values = []
    for seq in seqs:
        col.sequence.reset()
        for i, t in enumerate(seq):
            col.sense(ENC.encode(t), learn=False)
            if i:
                values.append(col.last.surprise)
    return float(np.mean(values))


def test_المفاجأة_تهبط_على_ما_تعلّمه_وتبقى_على_الجديد() -> None:
    col = _trained()
    assert _surprise(col, HIGH_ORDER) <= 0.1
    assert _surprise(col, [list("دجبأه"), list("يدجبس")]) >= 0.6


def test_بلا_تعلّمٍ_لا_تهبط_المفاجأة() -> None:
    col = Column(0, 1, PARAMS, seed=7)
    _settle(col, HIGH_ORDER)
    for _ in range(12):
        for seq in HIGH_ORDER:
            col.sequence.reset()
            for t in seq:
                col.sense(ENC.encode(t), learn=False)
    assert _surprise(col, HIGH_ORDER) == 1.0


# ————— ٤) النموّ والتقليم —————


def test_الوصلات_تنبت_حين_يخطئ_التوقّع_وحده() -> None:
    col = _trained()
    growth = col.sequence.distal.growth
    before = (growth.segments_created, growth.synapses_grown)
    assert before[0] > 0
    _train(col, HIGH_ORDER, 3)
    assert (growth.segments_created, growth.synapses_grown) == before, "توقّعٌ صدق لا يُنبت شيئاً"
    _train(col, [list("أبجدز")], 1)
    assert growth.segments_created > before[0], "نهايةٌ لم يتوقّعها تُنبت قطعة"


@pytest.mark.parametrize("punish", [True, False])
def test_ما_توقّع_ما_لم_يأتِ_يُقلَّم_وبلا_عقابٍ_يبقى(punish: bool) -> None:
    params = PARAMS if punish else replace(PARAMS, predicted_decrement=0.0)
    old = [list("أبجده")]
    new = [list("أبجدو")]
    col = Column(0, 1, params, seed=7)
    _settle(col, old + new)
    _train(col, old, 30)
    assert _predicts(col, list("أبجد"), "ه") >= 0.8
    pruned = col.sequence.distal.growth.synapses_pruned
    _train(col, new, 30)
    assert _predicts(col, list("أبجد"), "و") >= 0.8
    if punish:
        assert _predicts(col, list("أبجد"), "ه") <= 0.2
        assert col.sequence.distal.growth.synapses_pruned > pruned
    else:
        assert _predicts(col, list("أبجد"), "ه") >= 0.8, "بلا عقابٍ تبقى النهايةُ القديمة متوقَّعة"


def test_العقاب_في_الانفجار_يوقف_التعلّم() -> None:
    """العطبُ الذي قِيس: في الانفجار تشتعل خلايا الرمز كلُّها فتطابقها قطعُ كلّ سياقاته، وعقابُها يغلب تقويتَها."""
    seqs = [[f"ب{s}", *(f"م{int(i)}" for i in np.random.default_rng(s).integers(0, 4, 6))] for s in range(8)]
    good = _trained(seqs=seqs, passes=30)
    bad = _trained(replace(PARAMS, punish_in_burst=True), seqs=seqs, passes=30)
    assert _surprise(good, seqs) <= 0.15
    assert _surprise(bad, seqs) >= 2 * _surprise(good, seqs) + 0.2


def test_الخلية_الممتلئة_تُسقط_أقدمَ_قطعها_استعمالاً() -> None:
    seg = Segments(width=4, max_per_cell=2)
    rng = np.random.default_rng(0)
    first = seg.create(5, np.array([1, 2]), 0.6, t=1, rng=rng, limit=4)
    second = seg.create(5, np.array([3, 4]), 0.6, t=2, rng=rng, limit=4)
    seg.adapt(first, np.ones(10, bool), 0.1, 0.1, t=3)  # الأولى استُعملت بعد الثانية
    seg.create(5, np.array([6, 7]), 0.6, t=4, rng=rng, limit=4)
    kept = {tuple(int(x) for x in seg.pre[r] if x >= 0) for r in seg.of_cell(5)}
    assert kept == {(1, 2), (6, 7)}, "سقطت {3، 4} الأقدمُ استعمالاً"
    assert seg.count() == 2 and second != first and seg.growth.segments_evicted == 1


def test_المشبك_الذي_بلغ_الصفر_يُحذف_والقطعة_الفارغة_معه() -> None:
    seg = Segments(width=4, max_per_cell=4)
    row = seg.create(0, np.array([1, 2]), 0.05, t=1, rng=np.random.default_rng(0), limit=4)
    active = np.zeros(4, bool)
    active[1] = True
    seg.punish(row, active, 0.1)
    assert seg.prune() == (1, 0)
    seg.punish(row, np.ones(4, bool), 0.1)
    assert seg.prune() == (1, 1)
    assert seg.count() == 0


# ————— ٥) التصويت —————

OBJECTS = {
    "ش0": ["ف0", "ف1", "ف2", "ف3", "ف4"],
    "ش1": ["ف0", "ف1", "ف2", "ف5", "ف6"],
    "ش2": ["ف0", "ف3", "ف5", "ف7", "ف8"],
    "ش3": ["ف1", "ف4", "ف6", "ف8", "ف9"],
    "ش4": ["ف2", "ف3", "ف6", "ف7", "ف9"],
}


def _steps_to_agree(columns: int, voting: bool = True) -> list[int]:
    cortex = Cortex(columns, PARAMS, seed=11, voting=voting)
    for name, feats in OBJECTS.items():
        cortex.learn_object(name, [[ENC.encode(feats[(s + j) % 5]) for j in range(columns)] for s in range(5)])
    steps = []
    for name, feats in OBJECTS.items():
        cortex.reset()
        for step in range(8):
            cortex.sense([ENC.encode(feats[(step + j) % 5]) for j in range(columns)], learn=False, sequence=False)
            names = {cortex.recognize(c) for c in range(columns)}
            if names == {name}:
                steps.append(step + 1)
                break
        else:
            steps.append(99)
    return steps


def test_الأعمدة_تتّفق_بالتصويت_أسرعَ_من_عمودٍ_وحده() -> None:
    alone = _steps_to_agree(1)
    together = _steps_to_agree(5)
    assert max(together) == 1, "خمسةُ أعمدة تلمس خمسَ ميزاتٍ معاً تعرف الشيءَ من اللمسة الأولى"
    assert np.mean(alone) >= 2.0 and max(alone) < 99
    assert np.mean(_steps_to_agree(5, voting=False)) >= np.mean(alone) - 0.5, "بلا تصويتٍ لا يسرع العددُ وحده"


# ————— ٦) الحفظ والاستقلال —————


def test_ما_تعلّمه_العمودُ_يُحفَظ_ويُستعاد() -> None:
    col = _trained()
    state = col.state()
    fresh = Column(0, 1, PARAMS, seed=99)
    fresh.load({k: np.array(v) for k, v in state.items()})
    assert _predicts(fresh, list("أبجد"), "ه") >= 0.8
    assert _predicts(fresh, list("سبجد"), "ي") >= 0.8
    with pytest.raises(ValueError):
        Column(0, 1, replace(PARAMS, minicolumns=256, active_minicolumns=5), seed=1).load(state)


def _imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(("." * node.level) + node.module)
        elif isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
    return found


def test_القشرة_لا_تستورد_الدماغ_ولا_يستوردها_قرارٌ_بعد() -> None:
    cortex = sorted((ROOT / "brain" / "cortex").glob("*.py"))
    assert cortex
    for path in cortex:
        outside = {m for m in _imports(path) if m.startswith(("zubair", "..")) and "cortex" not in m}
        assert not outside, f"{path.name} يستورد {outside}"
    for path in ROOT.rglob("*.py"):
        if "cortex" in path.relative_to(ROOT).parts:
            continue
        found = [m for m in _imports(path) if "cortex" in m.lstrip(".").split(".")]
        assert not found, f"{path} يستورد القشرة قبل قرار صاحب المشروع"
