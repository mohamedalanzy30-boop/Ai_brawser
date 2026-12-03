"""————— قراءةُ دماغٍ كُتب قبل الترحيل —————

الدماغ الذي على جوال الأب الآن كُتب بأسماءٍ كأسماء المحرّك الأول: `inDim`
و`outDim` و`taughtBy`. وهذا الدماغ يكتب بأسماء بايثون: `in_dim` و`out_dim`
و`taught_by`.

ولا يجوز أن يُفقد ما تعلّمه لأننا غيّرنا لغةَ الملف: الأب علّمه شهوراً، والحرفُ
الذي يُقرأ به الملف تفصيلٌ لا يخصّه. فكلُّ مُستعيدٍ في هذا المشروع يقرأ بهذه
الدالة: تُجرّب الاسم الجديد ثم القديم.
"""

from __future__ import annotations

from typing import Any


def camel(snake: str) -> str:
    """`in_dim` ← `inDim` — صورةُ الاسم في الملفّ القديم."""
    head, *rest = snake.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def pick(state: Any, name: str, default: Any = None) -> Any:
    """يقرأ حقلاً بالاسم الجديد، وإلا فبصورته القديمة، وإلا فالافتراضي."""
    if not isinstance(state, dict):
        return default
    if name in state:
        return state[name]
    alias = camel(name)
    if alias in state:
        return state[alias]
    return default
