"""قياسُ الأعمدة القشرية (2026-12-03): سبعُ تجارب، ولكلٍّ نسخةٌ محذوفةُ المكوّن أو خطُّ أساس.

يُشغَّل:  python docs/cortex/scripts/measure.py --seeds 100,101,102,103,104 --out تقرير.json
البذورُ ≥ ١٠٠ للتطوير، و٠–٤ للتشغيل المسجَّل بعد أن تُثبَّت العتباتُ في `docs/plans/cortex-columns-2026-12-03.md`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from zubair.brain.cortex import PARAMS, Column, Cortex, Params, TokenEncoder

# ————— المعطيات —————


def sequences(seed: int, count: int = 8, length: int = 8, shared: int = 6) -> list[list[str]]:
    """تسلسلاتٌ يبدأ كلٌّ منها برمزٍ يخصّه ثم رموزٌ من حوضٍ مشترك صغير: كلُّ ما بعد الأوّل محدَّدٌ بالبداية وحدها،
    والرمزُ الواحد يتبعه في تسلسلاتٍ مختلفة رموزٌ مختلفة — فما يتوقّع من الرمز السابق وحده يحار."""
    rng = np.random.default_rng([seed, 1])
    pool = [f"م{i}" for i in range(shared)]
    out = []
    for s in range(count):
        body = [pool[int(i)] for i in rng.integers(0, shared, length - 1)]
        out.append([f"ب{s}", *body])
    return out


class Bigram:
    """خطُّ أساسٍ من الدرجة الأولى: الرمزُ التالي الأكثرُ تكراراً بعد الرمز الحالي (كمتنبّئ الكلمة في الانتورينالية)."""

    def __init__(self) -> None:
        self.counts: dict[str, Counter[str]] = defaultdict(Counter)

    def train(self, seq: list[str]) -> None:
        for a, b in pairwise(seq):
            self.counts[a][b] += 1

    def predict(self, token: str) -> str | None:
        c = self.counts.get(token)
        return c.most_common(1)[0][0] if c else None


def _column_of(enc: TokenEncoder, column: Column, token: str) -> np.ndarray:
    return column.pooler.compute(enc.encode(token), learn=False)


def _correct(predicted: np.ndarray, target: np.ndarray, recall: float = 0.8, precision: float = 0.8) -> bool:
    if not len(predicted) or not len(target):
        return False
    hit = len(np.intersect1d(predicted, target))
    return hit >= recall * len(target) and hit >= precision * len(predicted)


# ————— ١) التناثر —————


def sparsity(seed: int, params: Params) -> dict[str, float]:
    enc, col = TokenEncoder(params), Column(0, 1, params, seed)
    rng = np.random.default_rng([seed, 2])
    fractions = []
    for _ in range(500):
        mc = col.sense(enc.encode(f"ر{int(rng.integers(0, 300))}"), learn=True)
        fractions.append(len(mc) / params.minicolumns)
    return {"min": float(min(fractions)), "max": float(max(fractions)), "mean": float(np.mean(fractions))}


# ————— ٢) السعة والضجيج —————


def capacity_noise(seed: int, params: Params, symbols: int = 200, noise: float = 0.3) -> dict[str, float]:
    enc, col = TokenEncoder(params), Column(0, 1, params, seed)
    tokens = [f"ر{i}" for i in range(symbols)]
    for _ in range(5):
        for t in tokens:
            col.pooler.compute(enc.encode(t), learn=True)
    codes = [col.pooler.compute(enc.encode(t), learn=False) for t in tokens]
    k = params.active_minicolumns
    pair = []
    for i in range(symbols):
        for j in range(i + 1, symbols):
            pair.append(len(np.intersect1d(codes[i], codes[j])) / k)
    distinct = len({tuple(c) for c in codes})
    rng = np.random.default_rng([seed, 3])
    kept = []
    for t, clean in zip(tokens, codes, strict=True):
        sdr = enc.encode(t).copy()
        n = round(noise * len(sdr))
        swap = rng.choice(len(sdr), size=n, replace=False)
        outside = np.setdiff1d(np.arange(params.input_bits), sdr)
        sdr[swap] = rng.choice(outside, size=n, replace=False)
        noisy = col.pooler.compute(np.sort(sdr), learn=False)
        kept.append(len(np.intersect1d(noisy, clean)) / k)
    return {
        "distinct": distinct / symbols,
        "pair_overlap_mean": float(np.mean(pair)),
        "pair_overlap_max": float(np.max(pair)),
        "noise_overlap_mean": float(np.mean(kept)),
        "noise_overlap_min": float(np.min(kept)),
    }


# ————— ٣ و٤ و٥) التسلسل: التوقّع والمفاجأة والنموّ والتقليم —————


def _train(col: Column, enc: TokenEncoder, seqs: list[list[str]], passes: int) -> list[dict[str, int]]:
    log = []
    for _ in range(passes):
        before = col.sequence.distal.growth
        created0, grown0, pruned0 = before.segments_created, before.synapses_grown, before.synapses_pruned
        for seq in seqs:
            col.sequence.reset()
            for t in seq:
                col.sense(enc.encode(t), learn=True)
        g = col.sequence.distal.growth
        log.append(
            {
                "segments_created": g.segments_created - created0,
                "synapses_grown": g.synapses_grown - grown0,
                "synapses_pruned": g.synapses_pruned - pruned0,
                "segments": col.sequence.distal.count(),
                "synapses": col.sequence.distal.synapse_count(),
            }
        )
    return log


def _evaluate(col: Column, enc: TokenEncoder, seqs: list[list[str]], start: int = 2) -> tuple[float, float]:
    """دقّةُ توقّع الرمز التالي من الموضع `start`، ومتوسّطُ المفاجأة من الموضع ١ — بلا تعلّم."""
    right, total, surprise = 0, 0, []
    for seq in seqs:
        col.sequence.reset()
        for i, t in enumerate(seq):
            col.sense(enc.encode(t), learn=False)
            if i >= 1:
                surprise.append(col.last.surprise)
            if i + 1 < len(seq) and i + 1 >= start:
                total += 1
                right += _correct(col.last.predicted_next, _column_of(enc, col, seq[i + 1]))
    return right / max(total, 1), float(np.mean(surprise))


def _bigram_accuracy(seqs: list[list[str]], start: int = 2) -> float:
    bg = Bigram()
    for s in seqs:
        bg.train(s)
    right = total = 0
    for seq in seqs:
        for i in range(len(seq) - 1):
            if i + 1 >= start:
                total += 1
                right += bg.predict(seq[i]) == seq[i + 1]
    return right / max(total, 1)


def sequence_experiment(seed: int, params: Params, passes: int = 30) -> dict[str, object]:
    enc = TokenEncoder(params)
    seqs = sequences(seed)
    col = Column(0, 1, params, seed)
    for _ in range(5):  # الأعمدةُ الصغرى تستقرّ على رموزها قبل أن تتعلّم الخلايا تسلسلاتها
        for seq in seqs:
            for t in seq:
                col.pooler.compute(enc.encode(t), learn=True)
    log = _train(col, enc, seqs, passes)
    acc, s_known = _evaluate(col, enc, seqs)
    rng = np.random.default_rng([seed, 4])
    alphabet = sorted({t for s in seqs for t in s})
    novel = [[alphabet[int(i)] for i in rng.integers(0, len(alphabet), 8)] for _ in range(8)]
    _, s_novel = _evaluate(col, enc, novel)

    first = Column(0, 1, replace(params, cells_per_minicolumn=1), seed)
    for _ in range(5):
        for seq in seqs:
            for t in seq:
                first.pooler.compute(enc.encode(t), learn=True)
    _train(first, enc, seqs, passes)
    acc_first, _ = _evaluate(first, enc, seqs)

    naive = Column(0, 1, params, seed)
    for _ in range(5):
        for seq in seqs:
            for t in seq:
                naive.pooler.compute(enc.encode(t), learn=True)
    _, s_untrained = _evaluate(naive, enc, seqs)

    return {
        "accuracy": acc,
        "accuracy_one_cell": acc_first,
        "accuracy_bigram": _bigram_accuracy(seqs),
        "surprise_known": s_known,
        "surprise_novel": s_novel,
        "surprise_untrained": s_untrained,
        "growth_first_pass": log[0],
        "growth_last_pass": log[-1],
    }


def pruning_experiment(seed: int, params: Params, passes: int = 30) -> dict[str, object]:
    """يتعلّم تسلسلاتٍ، ثم تتغيّر نهاياتُها: هل تُقلَّم الوصلاتُ التي تتوقّع النهايةَ القديمة؟ (والنسخةُ المحذوفة: بلا عقاب)."""
    enc = TokenEncoder(params)
    old = sequences(seed)
    rng = np.random.default_rng([seed, 5])
    new = [s[:5] + [f"ج{int(i)}" for i in rng.integers(0, 4, 3)] for s in old]
    for s_old, s_new in zip(old, new, strict=True):  # كلُّ نهايةٍ جديدة تختلف عن القديمة في موضعها الأوّل
        if s_new[5] == s_old[5]:
            s_new[5] = "ج_"
    result = {}
    for name, p in (("pruning", params), ("no_punish", replace(params, predicted_decrement=0.0))):
        col = Column(0, 1, p, seed)
        for _ in range(5):
            for seq in old + new:
                for t in seq:
                    col.pooler.compute(enc.encode(t), learn=True)
        _train(col, enc, old, passes)
        log = _train(col, enc, new, passes)
        stale = total = 0
        for s_old, s_new in zip(old, new, strict=True):
            col.sequence.reset()
            for t in s_new[:5]:
                col.sense(enc.encode(t), learn=False)
            total += 1
            stale_cols = _column_of(enc, col, s_old[5])
            hit = len(np.intersect1d(col.last.predicted_next, stale_cols))
            stale += hit >= 0.5 * len(stale_cols)
        pruned = sum(e["synapses_pruned"] for e in log)
        result[name] = {"old_ending_still_predicted": stale / total, "synapses_pruned": pruned}
    return result


# ————— ٦) التصويت —————


def objects(seed: int, count: int = 10, pool: int = 10, size: int = 5) -> dict[str, list[str]]:
    """أشياءُ كلٌّ منها خمسُ ميزاتٍ من حوضٍ من عشر — مشتركةٌ كثيراً، فميزةٌ واحدة لا تكفي لمعرفة الشيء."""
    rng = np.random.default_rng([seed, 6])
    feats = [f"ف{i}" for i in range(pool)]
    out, seen = {}, set()
    while len(out) < count:
        chosen = tuple(sorted(int(i) for i in rng.choice(pool, size=size, replace=False)))
        if chosen in seen:
            continue
        seen.add(chosen)
        out[f"ش{len(out)}"] = [feats[i] for i in chosen]
    return out


def voting_experiment(seed: int, params: Params, columns: int, voting: bool = True, max_steps: int = 10) -> dict[str, float]:
    enc = TokenEncoder(params)
    objs = objects(seed)
    cortex = Cortex(columns, params, seed, voting=voting)
    for name, feats in objs.items():
        moments = []
        for step in range(len(feats)):
            moments.append([enc.encode(feats[(step + j) % len(feats)]) for j in range(columns)])
        cortex.learn_object(name, moments)
    rng = np.random.default_rng([seed, 7])
    steps, right = [], 0
    for name, feats in objs.items():
        cortex.reset()
        order = list(rng.permutation(len(feats)))
        done = None
        for step in range(max_steps):
            # العمودُ j يلمس في الخطوة s الميزةَ (s + j): الأعمدةُ تلمس ميزاتٍ مختلفة معاً، وكلٌّ منها يمرّ على الميزات كلِّها
            moment = [enc.encode(feats[order[(step + j) % len(feats)]]) for j in range(columns)]
            cortex.sense(moment, learn=False, sequence=False)
            names = [cortex.recognize(c) for c in range(columns)]
            if all(n is not None for n in names) and len(set(names)) == 1:
                done = step + 1
                right += names[0] == name
                break
        steps.append(done if done is not None else max_steps + 1)
    return {"steps_mean": float(np.mean(steps)), "correct": right / len(objs)}


# ————— ٧) الكلفة —————


def cost(seed: int, params: Params) -> dict[str, float]:
    enc = TokenEncoder(params)
    col = Column(0, 1, params, seed)
    seqs = sequences(seed, count=20)
    _train(col, enc, seqs, 3)
    times = []
    for seq in seqs:
        col.sequence.reset()
        for t in seq:
            sdr = enc.encode(t)
            t0 = time.perf_counter()
            col.sense(sdr, learn=True)
            times.append((time.perf_counter() - t0) * 1000)
    seg = col.sequence.distal
    nbytes = (
        col.pooler.perm.nbytes + col.pooler.potential.nbytes + seg.cell.nbytes + seg.pre.nbytes + seg.perm.nbytes
        + seg.last_used.nbytes
    )
    return {"step_ms_mean": float(np.mean(times)), "step_ms_p95": float(np.percentile(times, 95)), "column_mb": nbytes / 2**20}


def run(seed: int, params: Params = PARAMS) -> dict[str, object]:
    return {
        "seed": seed,
        "sparsity": sparsity(seed, params),
        "capacity_noise": capacity_noise(seed, params),
        "sequence": sequence_experiment(seed, params),
        "pruning": pruning_experiment(seed, params),
        "voting": {
            "one": voting_experiment(seed, params, 1),
            "three": voting_experiment(seed, params, 3),
            "five": voting_experiment(seed, params, 5),
            "five_no_vote": voting_experiment(seed, params, 5, voting=False),
        },
        "cost": cost(seed, params),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", default="100,101,102,103,104")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    results = []
    for s in (int(x) for x in args.seeds.split(",")):
        t0 = time.time()
        r = run(s)
        r["seconds"] = round(time.time() - t0, 1)
        results.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    if args.out:
        Path(args.out).write_text(
            json.dumps({"seeds": args.seeds, "params": repr(PARAMS), "results": results}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
