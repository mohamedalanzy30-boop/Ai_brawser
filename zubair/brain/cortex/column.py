"""العمودُ القشري: وحدةٌ واحدة تُنسَخ مراراً، والخوارزميةُ نفسُها أيّاً كان ما يصلها.

ثلاثُ طبقاتٍ بثلاثة أدوار:

 • **L4 — يستقبل ويتوقّع** (`SpatialPooler` + `SequenceMemory`): الأعمدةُ الصغرى تتنافس على المدخل فيربح ٢٪ منها (k-winners-take-all)،
   ووصلاتُها الأمامية تتعلّم بهيب. وفي كلّ عمودٍ صغير خلايا؛ ما توقّعته قطعُها الجانبية من اللحظة السابقة يشتعل وحده (توقّعٌ صدق: هدوء)،
   وإلا اشتعلت كلُّها (**انفجار** = مفاجأة) ونبتت قطعةٌ تتعلّم السياقَ الذي فاتها. فالمفاجأةُ نسبةُ الأعمدة الصغرى التي انفجرت.
 • **L2/3 — يفسّر ويصوّت** (`ObjectLayer`): تمثيلٌ ثابتٌ لما يُحَسّ عبر اللحظات (أيُّ «شيءٍ» هذا؟)، يضيق مع كلّ إحساسٍ بما يوافقه كلَّه،
   وتدعمه قطعٌ جانبية من أعمدةٍ جارة — فالأعمدةُ تتّفق على تفسيرٍ واحد أسرعَ ممّا يبلغه عمودٌ وحده.
 • **L5 — يُخرج** (`ColumnOutput`): ما يغادر العمود — التفسيرُ وضيقُه والمفاجأة. **منفذٌ لا طبقةُ تعلّم**: لا حركةَ عند زبير تتعلّمها L5
   (اختيارُ الفعل لإرادته `core/will.py` وعقده القاعدية)، فلم تُكتب لها قاعدةٌ تدّعي ما ليس فيها.

ولا كلام: لا جملةَ هنا ولا عتبةَ تُحوّل حالاً إلى عبارة (مبدأ «لا تمثيل، فقط آليات»).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .params import PARAMS, Params
from .segments import Segments


def _bool(size: int, on: np.ndarray) -> np.ndarray:
    mask = np.zeros(size, dtype=bool)
    if len(on):
        mask[on] = True
    return mask


class SpatialPooler:
    """L4 أمامياً: أيُّ الأعمدة الصغرى تربح المدخل — تنافسٌ وتعلّمٌ هيبيّ."""

    def __init__(self, params: Params, rng: np.random.Generator) -> None:
        self.p = params
        n, m = params.minicolumns, params.input_bits
        self.potential = rng.random((n, m)) < params.potential_pct
        start = np.clip(rng.normal(params.connected, 0.1, (n, m)), 0.0, 1.0)
        self.perm = np.where(self.potential, start, 0.0).astype(np.float32)
        self.duty = np.full(n, params.active_minicolumns / n, dtype=np.float64)
        self.boost = np.ones(n, dtype=np.float64)
        #: كسرُ التعادل ثابتٌ من البذرة: المدخلُ نفسُه يربحه الأعمدةُ نفسُها
        self._tie = rng.random(n) * 1e-3

    def overlap(self, sdr: np.ndarray) -> np.ndarray:
        if not len(sdr):
            return np.zeros(self.p.minicolumns, dtype=np.int32)
        return (self.perm[:, sdr] >= self.p.connected).sum(axis=1, dtype=np.int32)

    def compute(self, sdr: np.ndarray, learn: bool) -> np.ndarray:
        p = self.p
        overlap = self.overlap(sdr)
        score = overlap * self.boost + self._tie
        score[overlap < p.stimulus_threshold] = -np.inf
        eligible = int(np.isfinite(score).sum())
        k = min(p.active_minicolumns, eligible)
        if k == 0:
            return np.zeros(0, dtype=np.int32)
        winners = np.sort(np.argpartition(-score, k - 1)[:k]).astype(np.int32)
        if learn:
            block = self.perm[winners]
            pot = self.potential[winners]
            block -= p.ff_decrement * pot
            block[:, sdr] += (p.ff_increment + p.ff_decrement) * pot[:, sdr]
            np.clip(block, 0.0, 1.0, out=block)
            self.perm[winners] = block
            if p.boost_strength > 0.0:
                won = _bool(p.minicolumns, winners)
                self.duty += (won - self.duty) / p.duty_period
                target = p.active_minicolumns / p.minicolumns
                self.boost = np.exp(-p.boost_strength * (self.duty - target) / target)
        return winners


@dataclass(frozen=True, slots=True)
class SequenceStep:
    minicolumns: np.ndarray
    #: الخلايا النشطة والرابحة الآن
    active_cells: np.ndarray
    winner_cells: np.ndarray
    #: الأعمدةُ الصغرى التي انفجرت (لم يتوقّعها شيء)
    bursting: np.ndarray
    #: المفاجأة: نسبةُ ما انفجر من الرابحين — ٠ كلُّه متوقَّع، و١ لا شيءَ منه متوقَّع
    surprise: float
    #: الأعمدةُ الصغرى التي يتوقّعها للّحظة التالية
    predicted_next: np.ndarray


class SequenceMemory:
    """L4 بخلاياه: كلُّ خليةٍ في العمود الصغير سياقٌ، وقطعُها الجانبية تتوقّع من اللحظة السابقة."""

    def __init__(self, params: Params, rng: np.random.Generator) -> None:
        self.p = params
        self.rng = rng
        self.cells = params.minicolumns * params.cells_per_minicolumn
        self.distal = Segments(params.max_synapses_per_segment, params.max_segments_per_cell)
        self.active = np.zeros(self.cells, dtype=bool)
        #: ما اشتعل لأنه انفجر (لم يتوقّعه شيء) — سياقٌ غيرُ دقيق
        self.burst = np.zeros(self.cells, dtype=bool)
        self.winners = np.zeros(0, dtype=np.int32)
        self.t = 0
        self._seg_active = np.zeros(0, dtype=bool)
        self._seg_matching = np.zeros(0, dtype=bool)
        self._seg_potential = np.zeros(0, dtype=np.int32)

    def reset(self) -> None:
        """بدايةُ تسلسلٍ جديد: لا سياقَ قبله فلا توقّع."""
        self.active = np.zeros(self.cells, dtype=bool)
        self.burst = np.zeros(self.cells, dtype=bool)
        self.winners = np.zeros(0, dtype=np.int32)
        self._seg_active = np.zeros(0, dtype=bool)
        self._seg_matching = np.zeros(0, dtype=bool)
        self._seg_potential = np.zeros(0, dtype=np.int32)

    def predicted_minicolumns(self) -> np.ndarray:
        rows = self._rows(self._seg_active)
        if not len(rows):
            return np.zeros(0, dtype=np.int32)
        return np.unique(self.distal.cell[rows] // self.p.cells_per_minicolumn).astype(np.int32)

    def _rows(self, mask: np.ndarray) -> np.ndarray:
        rows = np.flatnonzero(mask)
        # صفوفٌ قد تكون أُعيد استعمالُها لقطعةٍ أخرى منذ حُسب القناع — تُستبعد ما صار فارغاً
        return rows[self.distal.cell[rows] >= 0] if len(rows) else rows

    def compute(self, minicolumns: np.ndarray, learn: bool) -> SequenceStep:
        p, cpm = self.p, self.p.cells_per_minicolumn
        self.t += 1
        prev_active = self.active
        prev_winners = self.winners
        seg_cell = self.distal.cell[: len(self._seg_active)]
        active_rows = self._rows(self._seg_active)
        matching_rows = self._rows(self._seg_matching)
        by_column_active: dict[int, list[int]] = {}
        for row in active_rows:
            by_column_active.setdefault(int(seg_cell[row]) // cpm, []).append(int(row))
        by_column_matching: dict[int, list[int]] = {}
        for row in matching_rows:
            by_column_matching.setdefault(int(seg_cell[row]) // cpm, []).append(int(row))

        new_active = np.zeros(self.cells, dtype=bool)
        winners: list[int] = []
        reinforce: list[int] = []
        create: list[int] = []
        bursting: list[int] = []
        for col in (int(c) for c in minicolumns):
            rows = by_column_active.get(col)
            if rows:
                cells = np.unique(self.distal.cell[rows])
                new_active[cells] = True
                winners.extend(int(c) for c in cells)
                reinforce.extend(rows)
                continue
            bursting.append(col)
            new_active[col * cpm : (col + 1) * cpm] = True
            candidates = by_column_matching.get(col)
            if candidates:
                best = max(candidates, key=lambda r: int(self._seg_potential[r]))
                winners.append(int(self.distal.cell[best]))
                reinforce.append(best)
            else:
                cells = np.arange(col * cpm, (col + 1) * cpm)
                load = self.distal.segments_of(cells)
                fewest = cells[load == load.min()]
                cell = int(self.rng.choice(fewest))
                winners.append(cell)
                create.append(cell)

        if learn:
            active_columns = _bool(p.minicolumns, minicolumns)
            for row in reinforce:
                self.distal.adapt(row, prev_active, p.increment, p.decrement, self.t)
                missing = p.new_synapses - int(self._seg_potential[row])
                self.distal.grow(row, prev_winners, missing, p.initial_permanence, self.rng)
            # العقابُ لتوقّعٍ خاطئ من سياقٍ دقيق وحده: في الانفجار تشتعل خلايا العمود كلُّها فتطابقها قطعُ كلّ سياقٍ عرفه الرمز،
            # وليس ذلك توقّعاً خاطئاً بل جهلاً بالسياق. قِيس: العقابُ فيه أوقف التعلّمَ عند الخطوة الثانية (مفاجأةٌ ٠٫٧٧ ثابتة
            # من التمريرة الخامسة، وقطعٌ تنبت بلا توقّف) — `docs/cortex/`.
            precise = prev_active if p.punish_in_burst else prev_active & ~self.burst
            if precise.any() and len(matching_rows):
                _, sure = self.distal.overlaps(precise, p.connected)
                for row in matching_rows:
                    if not active_columns[int(seg_cell[row]) // cpm] and sure[row] >= p.learning_threshold:
                        self.distal.punish(int(row), precise, p.predicted_decrement)
            if len(prev_winners):
                for cell in create:
                    self.distal.create(cell, prev_winners, p.initial_permanence, self.t, self.rng, p.new_synapses)
            self.distal.prune()

        self.active = new_active
        self.burst = np.zeros(self.cells, dtype=bool)
        for col in bursting:
            self.burst[col * cpm : (col + 1) * cpm] = True
        self.winners = np.array(sorted(set(winners)), dtype=np.int32)
        live, potential = self.distal.overlaps(self.active, p.connected)
        self._seg_active = (live >= p.activation_threshold) & (self.distal.cell >= 0)
        self._seg_matching = (potential >= p.learning_threshold) & (self.distal.cell >= 0)
        self._seg_potential = potential
        surprise = len(bursting) / len(minicolumns) if len(minicolumns) else 0.0
        return SequenceStep(
            minicolumns=np.asarray(minicolumns, dtype=np.int32),
            active_cells=np.flatnonzero(self.active).astype(np.int32),
            winner_cells=self.winners,
            bursting=np.array(bursting, dtype=np.int32),
            surprise=surprise,
            predicted_next=self.predicted_minicolumns(),
        )


class ObjectLayer:
    """L2/3: تفسيرٌ ثابتٌ عبر اللحظات يضيق بما يُحَسّ، وتدعمه الأعمدةُ الجارة."""

    def __init__(self, index: int, n_columns: int, params: Params, rng: np.random.Generator) -> None:
        self.p = params
        self.rng = rng
        self.index = index
        self.n = params.object_cells
        self.base = index * params.object_cells
        #: فضاءُ L2/3 العامّ بين الأعمدة كلِّها — منه مصادرُ القطع الجانبية
        self.global_width = n_columns * params.object_cells
        width = max(params.active_minicolumns, params.object_active)
        self.proximal = Segments(width, params.max_object_segments_per_cell)
        self.lateral = Segments(width, params.max_object_segments_per_cell * max(1, n_columns - 1))
        self.active = np.zeros(0, dtype=np.int32)
        self.candidates = np.zeros(0, dtype=np.int32)
        self.t = 0

    def reset(self) -> None:
        self.active = np.zeros(0, dtype=np.int32)
        self.candidates = np.zeros(0, dtype=np.int32)

    def new_object(self) -> np.ndarray:
        """بدايةُ تعلّم شيءٍ جديد: تمثيلٌ عشوائيٌّ متناثر يثبت ما دام يُحَسّ."""
        self.active = np.sort(self.rng.choice(self.n, size=self.p.object_active, replace=False)).astype(np.int32)
        return self.active

    def supported(self, minicolumns: np.ndarray) -> np.ndarray:
        """أيُّ خلايا L2/3 تدعمها قطعةٌ أمامية بما أحسّه L4 الآن."""
        live, _ = self.proximal.overlaps(_bool(self.p.minicolumns, minicolumns), self.p.connected)
        rows = np.flatnonzero((live >= self.p.proximal_threshold) & (self.proximal.cell >= 0))
        return np.unique(self.proximal.cell[rows]).astype(np.int32)

    def feedforward(self, minicolumns: np.ndarray) -> np.ndarray:
        """المرشَّحون: ما وافق كلَّ ما أُحسّ منذ البداية إن بقي منه شيء، وإلا كلُّ ما يوافق هذا الإحساس. وإحساسٌ لا يعرفه شيءٌ
        لا يهدم ما قبله."""
        support = self.supported(minicolumns)
        if len(self.active):
            kept = np.intersect1d(self.active, support, assume_unique=True)
            if len(kept):
                self.candidates = kept
                return kept
        self.candidates = support if len(support) else self.active
        return self.candidates

    def vote(self, others: np.ndarray) -> np.ndarray:
        """التصويت: من المرشَّحين يبقى من يدعمه أكثرُ الجيران، فإن لم يدعم أحدٌ أحداً بقوا كلُّهم."""
        candidates = self.candidates
        if not len(candidates) or not self.lateral.count():
            return candidates
        live, _ = self.lateral.overlaps(others, self.p.connected)
        rows = np.flatnonzero((live >= self.p.lateral_threshold) & (self.lateral.cell >= 0))
        if not len(rows):
            return candidates
        # الدعمُ عددُ **الجيران** الذين يدعمون الخلية لا عددُ قطعها النشطة: خليةٌ في تمثيل شيئين لها قطعةٌ لكلٍّ من كلّ جار،
        # فعدُّ القطع رفعها فوق تمثيل الشيء الصحيح (قِيس: دعمٌ ٦ لخليةٍ مشتركة مقابل ٤ لخلايا الشيء الصحيح بخمسة أعمدة).
        # وقطعةُ الجانب كلُّها من جارٍ واحد (تنبت من تمثيله) فمصدرُها جارُ أيّ مشبكٍ فيها.
        source = self.lateral.pre[rows].max(axis=1) // self.n
        pairs = np.unique(np.stack([self.lateral.cell[rows].astype(np.int64), source.astype(np.int64)]), axis=1)
        support = np.bincount(pairs[0], minlength=self.n)[candidates]
        best = int(support.max())
        return candidates if best == 0 else candidates[support == best]

    def learn(self, minicolumns: np.ndarray, others_by_column: list[np.ndarray]) -> None:
        """تعلّمُ ما يُحَسّ الآن على التمثيل الثابت: قطعةٌ أمامية لكلّ إحساسٍ جديد، وجانبيةٌ لكلّ جارٍ — هيبٌ من مرّةٍ واحدة."""
        p = self.p
        self.t += 1
        sensed = _bool(p.minicolumns, minicolumns)
        live, _ = self.proximal.overlaps(sensed, p.connected)
        for cell in (int(c) for c in self.active):
            matched = [r for r in self.proximal.of_cell(cell) if live[r] >= p.proximal_threshold]
            if matched:
                for row in matched:
                    self.proximal.adapt(row, sensed, p.increment, 0.0, self.t)
            elif len(minicolumns):
                self.proximal.create(
                    cell, minicolumns, p.object_initial_permanence, self.t, self.rng, len(minicolumns)
                )
        for neighbour in others_by_column:
            if not len(neighbour):
                continue
            present = _bool(self.global_width, neighbour)
            live_l, _ = self.lateral.overlaps(present, p.connected)
            for cell in (int(c) for c in self.active):
                matched = [r for r in self.lateral.of_cell(cell) if live_l[r] >= p.lateral_threshold]
                if matched:
                    for row in matched:
                        self.lateral.adapt(row, present, p.increment, 0.0, self.t)
                else:
                    self.lateral.create(
                        cell, neighbour, p.object_initial_permanence, self.t, self.rng, p.object_active
                    )


@dataclass(frozen=True, slots=True)
class ColumnOutput:
    """L5: ما يغادر العمود — للمطوّر وللطبقة التي تقرؤه، لا كلام."""

    column: int
    #: خلايا L2/3 النشطة (التفسير) بفهرسها العامّ بين الأعمدة
    interpretation: np.ndarray
    #: ضيقُ التفسير: ١ حين يطابق شيئاً واحداً بحجمه، ونحو ١/ن حين يبقى اتّحادَ ن أشياء
    confidence: float
    surprise: float
    predicted_next: np.ndarray


class Column:
    """العمودُ القشري: L4 وL2/3 وL5 — والخوارزميةُ نفسُها لكلّ نسخة."""

    def __init__(self, index: int, n_columns: int, params: Params = PARAMS, seed: int | None = None) -> None:
        self.p = params
        self.index = index
        self.n_columns = n_columns
        rng = np.random.default_rng([params.seed if seed is None else seed, index])
        self.pooler = SpatialPooler(params, rng)
        self.sequence = SequenceMemory(params, np.random.default_rng(rng.integers(1 << 62)))
        self.objects = ObjectLayer(index, n_columns, params, np.random.default_rng(rng.integers(1 << 62)))
        self.last: SequenceStep | None = None

    def reset(self) -> None:
        self.sequence.reset()
        self.objects.reset()
        self.last = None

    def sense(self, sdr: np.ndarray, learn: bool = True, sequence: bool = True) -> np.ndarray:
        """L4: المدخلُ ← الأعمدةُ الصغرى الرابحة (ومعها التوقّعُ والمفاجأة إن كان تسلسلاً)، ثم مرشَّحو L2/3."""
        minicolumns = self.pooler.compute(np.asarray(sdr, dtype=np.int32), learn)
        if sequence:
            self.last = self.sequence.compute(minicolumns, learn)
        else:
            self.last = SequenceStep(
                minicolumns, np.zeros(0, np.int32), np.zeros(0, np.int32), np.zeros(0, np.int32), 0.0,
                np.zeros(0, np.int32),
            )
        self.objects.feedforward(minicolumns)
        return minicolumns

    def state(self) -> dict[str, np.ndarray]:
        """ما تعلّمه العمود: الوصلاتُ الأمامية والقطعُ كلُّها (لا الحالُ اللحظية: تسلسلٌ جديد يبدأ بلا سياق)."""
        out: dict[str, np.ndarray] = {
            "ff_perm": self.pooler.perm.copy(),
            "ff_potential": self.pooler.potential.copy(),
            "duty": self.pooler.duty.copy(),
            "boost": self.pooler.boost.copy(),
        }
        for prefix, store in (
            ("distal", self.sequence.distal),
            ("proximal", self.objects.proximal),
            ("lateral", self.objects.lateral),
        ):
            for key, value in store.state().items():
                out[f"{prefix}.{key}"] = value
        return out

    def load(self, state: dict[str, np.ndarray]) -> None:
        perm = np.asarray(state["ff_perm"], dtype=np.float32)
        if perm.shape != self.pooler.perm.shape:
            raise ValueError("عمودٌ ببنيةٍ أخرى")
        self.pooler.perm = np.clip(np.nan_to_num(perm), 0.0, 1.0)
        self.pooler.potential = np.asarray(state["ff_potential"], dtype=bool)
        self.pooler.duty = np.asarray(state["duty"], dtype=np.float64)
        self.pooler.boost = np.asarray(state["boost"], dtype=np.float64)
        for prefix, store in (
            ("distal", self.sequence.distal),
            ("proximal", self.objects.proximal),
            ("lateral", self.objects.lateral),
        ):
            store.load({key: state[f"{prefix}.{key}"] for key in ("cell", "pre", "perm", "last_used")})
        self.reset()

    def output(self) -> ColumnOutput:
        active = self.objects.active
        size = len(active)
        confidence = min(1.0, self.p.object_active / size) if size else 0.0
        last = self.last
        return ColumnOutput(
            column=self.index,
            interpretation=active + self.objects.base,
            confidence=confidence,
            surprise=last.surprise if last else 0.0,
            predicted_next=last.predicted_next if last else np.zeros(0, np.int32),
        )
