"""المرحلة ٤: أيصير لمتجهات المعجم معنى إن قرّبها النومُ من حقائقه؟ — تجربةٌ على نسخة دماغ الأب في الذاكرة.

لكلّ حقيقة «جنس»: يُقرَّب متجهُ الموضوع ومتجهُ جنسه بقاعدة هيب نفسها (`Embedding.associate`)، بمعدّلٍ وعددِ مرّات. ثم يُقاس كم
مرّةً يشترك أقربُ جارٍ في الجنس — على موضوعاتٍ **محجوزة**: نصفُ حقائق الأب والميراث لا يُمرَّر عليها التقريب، فالقياسُ تعميمٌ لا حفظ.
"""
import asyncio
import copy
import json
import os
import random
import sys

import numpy as np

ROOT, BRAIN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, ROOT)
os.environ.update(ZUBAIR_SOURCES="wikipedia", ZUBAIR_WEB_MODEL="off", ZUBAIR_LIFE="off")
from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402


def lex_id(lex, key: str) -> int:
    for form in (key, "ال" + key):
        i = lex.id_of(form)
        if i >= 0:
            return i
    return -1


def agreement(lex, subjects, genus) -> tuple[float, int]:
    ids = [lex_id(lex, s) for s in subjects]
    keep = [(s, i) for s, i in zip(subjects, ids) if i >= 0]
    m = np.stack([np.asarray(lex.embedding.get(i), dtype=float) for _, i in keep])
    m /= np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
    sims = m @ m.T
    np.fill_diagonal(sims, -2)
    near = sims.argmax(axis=1)
    hits = sum(genus[keep[a][0]] == genus[keep[b][0]] for a, b in enumerate(near))
    return round(hits / len(keep), 3), len(keep)


async def main() -> None:
    raw = json.loads(open(BRAIN, encoding="utf-8").read())
    base = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    base._restore(raw)
    p = base.parietal
    facts = [f for f in raw["lobes"]["parietal"]["facts"] if f["relation"] == "جنس"]
    trusted = [f for f in facts if f["taught_by"] in ("أبوه", "الميراث")]
    random.Random(3).shuffle(trusted)
    held = trusted[: len(trusted) // 2]
    train = [f for f in facts if f not in held]
    genus = {f["subject"]: p.key_of(f["object"]) for f in facts}
    subjects = [f["subject"] for f in held]
    out = {"محجوزة": len(subjects), "قبل": agreement(base.lexicon, subjects, genus)}
    for rate, epochs in ((0.05, 1), (0.2, 1), (0.2, 5), (0.5, 5)):
        z = copy.deepcopy(base)
        lex = z.lexicon
        pairs = [(lex_id(lex, f["subject"]), lex_id(lex, p.key_of(f["object"]))) for f in train]
        pairs = [(a, b) for a, b in pairs if a >= 0 and b >= 0]
        # والمحجوزةُ نفسُها تُقرَّب من جنسها؟ لا — وإلا قِيس الحفظ. لكن جنسُها (الكلمة) يتعلّم من غيرها فقط.
        for _ in range(epochs):
            for a, b in pairs:
                lex.embedding.associate(a, b, rate)
        out[f"معدّل {rate} × {epochs}"] = agreement(lex, subjects, genus)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


asyncio.run(main())
