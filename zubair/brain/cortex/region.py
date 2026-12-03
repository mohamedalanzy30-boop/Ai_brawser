"""القشرة: أعمدةٌ كثيرة بالخوارزمية نفسها، تتنافس في داخلها وتصوّت فيما بينها.

 • **كلُّ عمودٍ يفسّر وحده** ما وصله (L4 ← L2/3)، ثم **جولاتُ تصويت**: يرى كلُّ عمودٍ تفسيراتِ جيرانه في الجولة السابقة فيُبقي من مرشَّحيه
   من يدعمه أكثرُهم، حتى لا يتغيّر شيء أو تنفد الجولات. فالاتّفاقُ يُبلَغ بالآلية لا بقاعدةٍ تقول من يربح.
 • **والخرج** (`CortexStep`): خرجُ كلّ عمود (L5)، ومتوسّطُ المفاجأة، وجولاتُ التصويت. ولمن يقيس: `recognize` يقارن التفاسير بما سُجِّل
   عند التعلّم — أداةُ قراءةٍ للمطوّر لا جزءٌ من الآلية.

**ولا تقرؤها قرارات زبير بعد**: لا تستورد الدماغَ ولا يستوردها. ومكانُها فيه (أين تُغذّى، وإلى أين يذهب خرجُها، وهل تحلّ محلّ متنبّئ الجِدّة
في الانتورينالية) قرارٌ لصاحب المشروع بعد القياس — `docs/plans/cortex-columns-2026-12-03.md`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .column import Column, ColumnOutput, _bool
from .params import PARAMS, Params


@dataclass(frozen=True, slots=True)
class CortexStep:
    outputs: tuple[ColumnOutput, ...]
    #: متوسّطُ مفاجأة الأعمدة التي وصلها شيء
    surprise: float
    #: كم جولة تصويتٍ جرت حتى استقرّ التفسير
    rounds: int


class Cortex:
    def __init__(self, n_columns: int, params: Params = PARAMS, seed: int | None = None, voting: bool = True) -> None:
        if n_columns < 1:
            raise ValueError("عمودٌ واحد على الأقل")
        self.p = params
        self.voting = voting
        self.columns = [Column(i, n_columns, params, seed) for i in range(n_columns)]
        self.width = n_columns * params.object_cells
        #: ما سُجِّل عند التعلّم: الاسمُ ← تمثيلُه في كلّ عمود (لأداة القراءة وحدها)
        self.objects: dict[str, list[np.ndarray]] = {}

    def reset(self) -> None:
        for column in self.columns:
            column.reset()

    def _global(self, actives: Sequence[np.ndarray]) -> np.ndarray:
        return _bool(self.width, np.concatenate([a + c.objects.base for a, c in zip(actives, self.columns, strict=True)]))

    def sense(
        self, inputs: Sequence[np.ndarray | None], learn: bool = True, sequence: bool = True
    ) -> CortexStep:
        """لحظةٌ واحدة: كلُّ عمودٍ يأخذ مدخلَه (أو لا شيء)، ثم يتّفقون."""
        if len(inputs) != len(self.columns):
            raise ValueError("مدخلٌ لكلّ عمود")
        sensed = []
        for column, sdr in zip(self.columns, inputs, strict=True):
            if sdr is None:
                continue
            column.sense(sdr, learn=learn, sequence=sequence)
            sensed.append(column)
        actives = [c.objects.candidates if c in sensed else c.objects.active for c in self.columns]
        rounds = 0
        if self.voting and len(self.columns) > 1:
            for rounds in range(1, self.p.vote_rounds + 1):  # noqa: B007 — عددُ الجولات خرجٌ يُقاس
                others = self._global(actives)
                fresh = [c.objects.vote(others) if c in sensed else c.objects.active for c in self.columns]
                if all(np.array_equal(a, b) for a, b in zip(actives, fresh, strict=True)):
                    break
                actives = fresh
        for column, active in zip(self.columns, actives, strict=True):
            column.objects.active = active
        outs = tuple(c.output() for c in self.columns)
        surprise = float(np.mean([o.surprise for o, c in zip(outs, self.columns, strict=True) if c in sensed])) if sensed else 0.0
        return CortexStep(outputs=outs, surprise=surprise, rounds=rounds)

    def learn_object(self, name: str, sensations: Sequence[Sequence[np.ndarray | None]]) -> None:
        """يتعلّم شيئاً من إحساساتٍ متتالية (لكلّ عمودٍ في كلّ لحظةٍ ميزةٌ أو لا شيء): تمثيلٌ ثابتٌ لكلّ عمود، وعليه تُتعلَّم الميزاتُ
        والجيران. والحدُّ بين شيءٍ وشيء يُعطى هنا (`reset`) — لا يكتشفه العمودُ وحده بعد."""
        self.reset()
        sdrs = [c.objects.new_object() for c in self.columns]
        for moment in sensations:
            minicolumns = [
                c.sense(sdr, learn=True, sequence=False) if sdr is not None else None
                for c, sdr in zip(self.columns, moment, strict=True)
            ]
            for column, sdr in zip(self.columns, sdrs, strict=True):
                column.objects.active = sdr
            for i, (column, mc) in enumerate(zip(self.columns, minicolumns, strict=True)):
                if mc is None:
                    continue
                neighbours = [sdrs[j] + self.columns[j].objects.base for j in range(len(self.columns)) if j != i]
                column.objects.learn(mc, neighbours)
        self.objects[name] = [s.copy() for s in sdrs]
        self.reset()

    def recognize(self, column: int, overlap: float = 0.8) -> str | None:
        """أداةُ قراءة: أيُّ شيءٍ مسجَّلٍ يطابقه تفسيرُ هذا العمود وحده (تداخلٌ ≥ ٨٠٪ وحجمٌ لا يزيد على مرّةٍ ونصف)."""
        active = self.columns[column].objects.active
        if not len(active) or len(active) > 1.5 * self.p.object_active:
            return None
        for name, sdrs in self.objects.items():
            if len(np.intersect1d(active, sdrs[column])) >= overlap * self.p.object_active:
                return name
        return None
