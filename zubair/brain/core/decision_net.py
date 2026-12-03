"""————— شبكةُ قرارٍ تولد من قائمة شروطٍ مرتّبة ثم تتعلّم (2026-09-24) —————

أداةُ قاعدة الالتزام «تعلّمُ الآلة أوّلاً» في كل قرارٍ كان سلسلةَ شروط («إن صدق كذا فكذا، وإلا إن صدق…»): تُبنى
منه شبكةٌ **تولد تحسبه حرفاً بحرف** ثم تتعلّم من العالم. أوّلُ من بُني عليها قرارُ الطلب في النحو
(`core/request_net.py`)، ثم تصنيفُ الكلمة (`core/word_net.py`).

 ١) **طبقةُ الشروط** (`fire`، ReLU): لكل قاعدةٍ خليّة `ReLU(Σ إشاراتها − Σ نواقضها − (عددها − ١))` — ١ إن صدقت
    إشاراتُها كلُّها وغابت نواقضُها، وصفرٌ وإلا (الإشاراتُ ثنائية).
 ٢) **طبقةُ الأسبقية** (`first`، ReLU): `ReLU(خليّتها − Σ ما قبلها)` — تطلق واحدةٌ فقط: أوّلُ قاعدةٍ صدقت.
 ٣) **طبقةُ الخرج** (`out`): كلُّ خليّة أسبقيةٍ تدفع خرجَها بوزن `GAIN`، فاحتمالُه عند الميلاد قريبٌ من الواحد.
 ٤) **ممرُّ الصيغة** (`lex`، يبدأ أصفاراً): خاناتٌ مُجزّأة (crc32) يختارها صاحبُ الشبكة — ثنائياتُ ألفاظٍ لجملة، أو
    الكلمةُ وجذعُها لكلمة. به يتعلّم ما لا تعرفه الشروط: أن **هذه بعينها** كذا.

والتعلّمُ **يدويٌّ على الأوزان وحدها**: صفوفُ خانات الصيغة الحاضرة، وصفُّ القاعدة التي أطلقت في طبقة الخرج — ولا انحيازَ
يتعلّم (قِيس على قرار الطلب: انحيازٌ يتعلّم يدفع كلَّ شيءٍ نحو ما تعلّمه من مثالٍ واحد). وخطوةُ الممرّ تُقسَم على
خاناته، فالقصيرُ والطويلُ سواء. وبواباتُ الشروط والأسبقية ثابتة: هي منطقٌ لا أوزانُ ترجيح.

 ٥) **مداخلُ عدديةٌ جانبية** (`extra`، اختيارية، تبدأ أصفاراً — 2026-10-22): أعدادٌ حقيقية لا إشاراتٌ ثنائية ولا خاناتُ صيغة،
    تُضرَب بمصفوفةٍ تبدأ أصفاراً فتُضاف إلى درجات الخرج. فالشبكةُ تولد تحسب ما كانت تحسبه بالبايت، وتتعلّم بالخطوة نفسِها
    كم يزن كلُّ عددٍ في كلِّ خرج. **وليست جزءاً من التوقيع**: لا تغيّر ترتيبَ خلايا الشروط، فحالةٌ حُفظت قبلها تُحمَّل كما هي
    (وإلا ضاع تعلّمُ الأب كلُّه عند أوّل فتح) — وتُكتب في اللقطة تحت `extra` **حين يتعلّم فيها صفٌّ شيئاً فقط**.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Sequence
from typing import Any, NotRequired, TypedDict

import numpy as np

from .net import Dense, DenseState, softmax_cross_entropy_grad
from .tensor import Vec, checked_vec, pack_vec, softmax, vec

#: وزنُ خليّة الأسبقية في خرجها: احتمالُه عند الميلاد ≈ ٠٫٩٩٩ مع عشرين خرجاً
GAIN = 10.0
#: سقفُ وزنٍ في المداخل العددية: تحميهم من الانفلات لا من التعلّم (الخطوةُ نفسُها تتناقص بتشبّع softmax)
EXTRA_CAP = 20.0

type Rule = tuple[tuple[str, ...], tuple[str, ...], str]


class DecisionNetState(TypedDict):
    signature: int
    out: DenseState
    #: صفوفُ ممرّ الصيغة التي تعلّمت شيئاً فقط — والباقي أصفار
    lex: dict[str, str]
    lessons: int
    #: صفوفُ المداخل العددية التي تعلّمت شيئاً فقط — ويغيب المفتاحُ كلُّه إن لم يتعلّم شيء
    extra: NotRequired[dict[str, str]]


def hashed(keys: Sequence[str], dim: int) -> tuple[int, ...]:
    """خاناتُ ممرّ الصيغة لمفاتيح نصّية — crc32 ثابتٌ بين التشغيلات (بخلاف `hash` المملّح)."""
    return tuple(sorted({zlib.crc32(k.encode("utf-8")) % dim for k in keys if k}))


class DecisionNet:
    __slots__ = (
        "_extra", "_fire", "_first", "_index", "_lessons", "_lex", "_out", "_outputs", "inputs", "lexical_dim", "rules", "signature",
    )

    def __init__(
        self, inputs: Sequence[str], rules: Sequence[Rule], outputs: Sequence[str], *, lexical_dim: int, extra: int = 0
    ) -> None:
        self.inputs = tuple(inputs)
        self.rules = tuple(rules)
        self._outputs = tuple(outputs)
        self.lexical_dim = lexical_dim
        self._index = {name: i for i, name in enumerate(self.inputs)}
        k, f, r = len(self.rules), len(self.inputs), len(self._outputs)
        self._fire = Dense(f, k, "relu", zero=True)
        self._first = Dense(k, k, "relu", zero=True)
        self._out = Dense(k, r, "none", zero=True)
        self._lex = Dense(lexical_dim, r, "none", zero=True)
        #: المداخل العددية الجانبية: (عددها × الخرجات) أصفاراً، أو None لشبكةٍ بلا مداخل منها — فبايتاتُها كما كانت
        self._extra: np.ndarray | None = np.zeros((extra, r), dtype=np.float32) if extra > 0 else None
        self._lessons = 0
        #: توقيعُ البنية: حالةٌ حُفظت بقواعد أو مداخل أو مخارج غير هذه لا تُحمَّل (ترتيبُ الخلايا تغيّر)
        self.signature = zlib.crc32(repr((self.rules, self._outputs, self.inputs, lexical_dim)).encode("utf-8"))
        self._build_prior()

    @property
    def outputs(self) -> tuple[str, ...]:
        return self._outputs

    def _build_prior(self) -> None:
        k, r = len(self.rules), len(self._outputs)
        outputs = {name: i for i, name in enumerate(self._outputs)}
        for layer in (self._fire, self._first, self._out, self._lex):
            layer.w.fill(0)
            layer.b.fill(0)
        for rule, (positive, negative, output) in enumerate(self.rules):
            for name in positive:
                self._fire.w[self._index[name] * k + rule] = 1
            for name in negative:
                self._fire.w[self._index[name] * k + rule] = -1
            self._fire.b[rule] = 1 - len(positive)
            self._first.w[rule * k + rule] = 1
            for earlier in range(rule):
                self._first.w[earlier * k + rule] = -1
            self._out.w[rule * r + outputs[output]] = GAIN

    # ————— القرار —————

    def _side(self, extra: Sequence[float]) -> np.ndarray | None:
        """المداخلُ العددية الجانبية كما تدخل المصفوفة، أو None إن لم تكن للشبكة مداخلُ منها أو لم تُعطَ أو لم تكن منتهية."""
        if self._extra is None or not len(extra):
            return None
        x = np.asarray(extra, dtype=np.float32)[: self._extra.shape[0]]
        return x if bool(np.isfinite(x).all()) and bool(x.any()) else None

    def forward(
        self, signals: Sequence[float], phrase: Sequence[int], extra: Sequence[float] = ()
    ) -> tuple[Vec, Vec, Vec]:
        """يعيد: خليّةَ الأسبقية التي أطلقت، ودرجاتِ الشروط وحدها، ودرجاتِها مع ممرّ الصيغة والمداخل العددية."""
        x = vec(len(self.inputs))
        x[: len(signals)] = np.asarray(signals, dtype=np.float32)[: len(self.inputs)]
        fired = self._fire.forward(x).copy()
        first = self._first.forward(fired).copy()
        prior = self._out.forward(first).copy()
        # وممرُّ الصيغة متفرّقٌ بطبعه (خاناتٌ قليلةٌ من ألفين): مجموعُ صفوف الحاضر منها — لا ضربُ المصفوفة كلِّها. قِيس أن
        # الضربَ الكامل في كل كلمةٍ ضاعف زمنَ الامتحان، والناتجُ واحد.
        rows = self._lex.w.reshape(self.lexical_dim, len(self._outputs))
        active = [i for i in phrase if 0 <= i < self.lexical_dim]
        logits = (prior + rows[active].sum(axis=0)) if active else prior.copy()
        side = self._side(extra)
        if side is not None and self._extra is not None:
            logits = logits + side @ self._extra[: len(side)]
        return first, prior, logits

    def decide(
        self, signals: Sequence[float], phrase: Sequence[int], extra: Sequence[float] = ()
    ) -> tuple[str, float, str]:
        """(الخرج، ثقتُه، وما كانت تقرّره الشروطُ وحدها)."""
        _, prior, logits = self.forward(signals, phrase, extra)
        probs = softmax(logits)
        best = int(np.argmax(probs))
        return self._outputs[best], float(probs[best]), self._outputs[int(np.argmax(prior))]

    # ————— التعلّم —————

    def learn(
        self,
        signals: Sequence[float],
        phrase: Sequence[int],
        target: str,
        *,
        lex_rate: float,
        out_rate: float,
        extra: Sequence[float] = (),
        extra_rate: float = 0.0,
    ) -> float:
        """خطوةُ انحدار: هذه تُخرج `target`. يعيد الخسارة (صفرٌ إن لم يكن الهدفُ خرجاً معروفاً)."""
        if target not in self._outputs or not all(math.isfinite(s) for s in signals):
            return 0.0
        index = self._outputs.index(target)
        first, _, logits = self.forward(signals, phrase, extra)
        grad = vec(len(self._outputs))
        loss = softmax_cross_entropy_grad(softmax(logits), index, grad)
        lex = self._lex.w.reshape(self.lexical_dim, len(self._outputs))
        per_feature = np.float32(lex_rate / max(1, len(phrase)))
        for i in phrase:
            if 0 <= i < self.lexical_dim:
                lex[i] -= per_feature * grad
        out = self._out.w.reshape(len(self.rules), len(self._outputs))
        for rule in np.flatnonzero(first > 0.5):
            out[rule] -= np.float32(out_rate) * grad
        side = self._side(extra)
        if side is not None and self._extra is not None and extra_rate:
            # انحدارٌ على المصفوفة نفسها: كلُّ عددٍ يدفع خرجَ هذا الهدفِ بقدره — ومن صفرٍ لا يدفع شيئاً
            self._extra[: len(side)] -= np.float32(extra_rate) * np.outer(side, grad)
            np.clip(self._extra, -EXTRA_CAP, EXTRA_CAP, out=self._extra)
        self._lessons += 1
        return loss

    @property
    def lessons(self) -> int:
        return self._lessons

    def learned_phrases(self) -> int:
        """كم خانةً في ممرّ الصيغة تعلّمت شيئاً."""
        rows = self._lex.w.reshape(self.lexical_dim, len(self._outputs))
        return int(np.count_nonzero(np.any(rows != 0, axis=1)))

    def layers(self) -> tuple[Dense, Dense, Dense]:
        """طبقاتُ الشروط والأسبقية والخرج — للاختبار الذي يُثبت الميلادَ على كل تركيب."""
        return self._fire, self._first, self._out

    # ————— الحفظ —————

    def save(self) -> DecisionNetState:
        rows = self._lex.w.reshape(self.lexical_dim, len(self._outputs))
        state: DecisionNetState = {
            "signature": self.signature,
            "out": self._out.save(),
            "lex": {str(i): pack_vec(rows[i]) for i in np.flatnonzero(np.any(rows != 0, axis=1))},
            "lessons": self._lessons,
        }
        if self._extra is not None and self._extra.any():
            # ومن لم يتعلّم منها شيئاً لا مفتاحَ له: لقطةُ وليدٍ كما كانت قبلها بالبايت
            state["extra"] = {str(i): pack_vec(self._extra[i]) for i in np.flatnonzero(np.any(self._extra != 0, axis=1))}
        return state

    def load(self, state: Any) -> None:
        """يستعيد ما تعلّمه. وحالةٌ بتوقيعٍ آخر تُترك: الشبكةُ تبقى على ميلادها."""
        if not isinstance(state, dict) or state.get("signature") != self.signature:
            return
        self._out.load(state.get("out"))
        rows = self._lex.w.reshape(self.lexical_dim, len(self._outputs))
        lex = state.get("lex")
        if isinstance(lex, dict):
            for key, packed in lex.items():
                try:
                    i = int(key)
                except (TypeError, ValueError):
                    continue
                row = checked_vec(packed, len(self._outputs))
                if row is not None and 0 <= i < self.lexical_dim:
                    rows[i] = row
        extra = state.get("extra")
        if isinstance(extra, dict) and self._extra is not None:
            for key, packed in extra.items():
                try:
                    i = int(key)
                except (TypeError, ValueError):
                    continue
                row = checked_vec(packed, len(self._outputs))
                if row is not None and 0 <= i < self._extra.shape[0]:
                    self._extra[i] = np.clip(row, -EXTRA_CAP, EXTRA_CAP)
        lessons = state.get("lessons")
        if isinstance(lessons, int) and not isinstance(lessons, bool) and lessons >= 0:
            self._lessons = lessons
