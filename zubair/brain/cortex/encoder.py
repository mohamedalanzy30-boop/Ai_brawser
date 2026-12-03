"""ما يصل العمودَ: تمثيلٌ متناثر (SDR) — خاناتٌ قليلةٌ مشتعلة من كثيرة.

 • **الرمز** (`TokenEncoder`): كلمةٌ ← ٢٠ خانةً من ١٠٢٤ ببصمتها (blake2b)، ثابتةً في كلّ جهازٍ وكلّ فتح. كلمتان مختلفتان تتداخلان
   بالصدفة وحدها (نحو ٠٫٤ خانة) — فالرمزُ لا يحمل معنى، يحمل هويّةً؛ والمعنى تتعلّمه الأعمدةُ ممّا يجيء بعده وقبله.
 • **المتّجه الكثيف** (`DenseEncoder`): متّجهٌ (معنى الرسالة، أو تضمينٌ دلالي) ← إسقاطٌ عشوائيٌّ ثابت ثم أكبرُ k خانة. متّجهان متقاربان
   يتداخلان كثيراً، والمتباعدان قليلاً (تجزئةٌ حسّاسة للتشابه) — بلا تعلّم.
"""

from __future__ import annotations

import hashlib

import numpy as np

from .params import PARAMS, Params


class TokenEncoder:
    def __init__(self, params: Params = PARAMS) -> None:
        self.bits = params.input_bits
        self.active = params.input_active
        self._cache: dict[str, np.ndarray] = {}

    def encode(self, token: str) -> np.ndarray:
        cached = self._cache.get(token)
        if cached is not None:
            return cached
        seed = int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "little")
        rng = np.random.default_rng(seed)
        sdr = np.sort(rng.choice(self.bits, size=self.active, replace=False)).astype(np.int32)
        if len(self._cache) < 50_000:
            self._cache[token] = sdr
        return sdr


class DenseEncoder:
    def __init__(self, dims: int, params: Params = PARAMS, seed: int = 0x5D) -> None:
        rng = np.random.default_rng(seed)
        self.bits = params.input_bits
        self.active = params.input_active
        self.projection = rng.normal(0.0, 1.0, (params.input_bits, dims)).astype(np.float32)

    def encode(self, vector: np.ndarray) -> np.ndarray:
        v = np.nan_to_num(np.asarray(vector, dtype=np.float32))
        scores = self.projection @ v
        top = np.argpartition(-scores, self.active - 1)[: self.active]
        return np.sort(top).astype(np.int32)
