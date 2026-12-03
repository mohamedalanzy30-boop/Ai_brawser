"""استدلالٌ مدفوعٌ على دفعةٍ لأوزان `Mlp` المشروع — لا شبكةً ثانية.

لماذا: التخطيطُ يقيّم ٣٢ تسلسلاً متخيَّلاً معاً في كلّ خطوة، و`Dense.forward` يقبل متّجهاً واحداً (يحفظ `_last_x/_last_y` للانتشار الخلفي).
فالتعلّمُ كلُّه (الانتشارُ الخلفي وAdam والانحدار البسيط) يجري على `Mlp` المشروع نفسِه كما هو، والاستدلالُ الدفعيّ هنا **يقرأ أوزانَه** (`w` و`b`
والتنشيط) ويحسب `X·W + b` على مصفوفةٍ — فلا نسخةَ ثانيةً من الأوزان ولا شبكةً مكتوبةً من جديد. ويحرس تطابقَه مع `Mlp.forward` اختبار.
"""

from __future__ import annotations

import numpy as np

from ..core.net import Dense, Mlp


def forward_batch(net: Mlp, x: np.ndarray) -> np.ndarray:
    """خرجُ الشبكة لكلّ صفٍّ من `x` (دفعة × مدخل). الطبقاتُ `Dense` وحدها (شبكاتُ العامل لا تنمو)."""
    h = np.asarray(x, dtype=np.float32)
    for layer in net.layers:
        if not isinstance(layer, Dense):
            raise TypeError("الاستدلالُ الدفعيّ للطبقات الموصولة وحدها")
        h = h @ layer.w.reshape(layer.in_dim, layer.out_dim) + layer.b
        match layer.activation:
            case "tanh":
                np.tanh(h, out=h)
            case "relu":
                np.maximum(h, np.float32(0), out=h)
            case "sigmoid":
                h = 1.0 / (1.0 + np.exp(-h))
            case _:
                pass
    return h


def copy_weights(source: Mlp, target: Mlp) -> None:
    """ينسخ أوزان `source` إلى `target` (للشبكة الهدف في TD). الشكلُ واحد."""
    for a, b in zip(source.layers, target.layers, strict=True):
        if isinstance(a, Dense) and isinstance(b, Dense):
            b.w[:] = a.w
            b.b[:] = a.b
