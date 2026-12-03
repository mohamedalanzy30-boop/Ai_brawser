"""المرحلة ٤، قبل أي كود: هل تحمل متجهاتُ المعجم الـ٤٨ معنىً؟ — على نسخة دماغ الأب.

لكلّ موضوعٍ له جنسٌ من غير «المقروء» (الأب والميراث): أقربُ موضوعٍ آخر بالمتجه المتعلَّم، وبملامح الحروف وحدها، وبالمصادفة —
وكم مرّةً يشترك الجارُ مع الموضوع في جنسه. إن لم يزد المتعلَّمُ على الحروف فالتشابهُ بها شكلٌ لا معنى.
"""
import asyncio
import json
import os
import random
import sys
from collections import Counter

import numpy as np

ROOT, BRAIN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, ROOT)
os.environ.update(ZUBAIR_SOURCES="wikipedia", ZUBAIR_WEB_MODEL="off", ZUBAIR_LIFE="off")
from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402
from zubair.brain.core.tensor import vec  # noqa: E402
from zubair.brain.core.text import hash_char_features  # noqa: E402


def unit(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.maximum(n, 1e-9)


async def main() -> None:
    raw = json.loads(open(BRAIN, encoding="utf-8").read())
    z = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    z._restore(raw)
    p, lex = z.parietal, z.lexicon
    rows = [f for f in raw["lobes"]["parietal"]["facts"] if f["relation"] == "جنس"]
    pools = {
        "الأب والميراث": [f for f in rows if f["taught_by"] in ("أبوه", "الميراث")],
        "المقروء (عيّنة)": random.Random(5).sample([f for f in rows if f["taught_by"] == "المقروء"], 600),
    }
    report = {}
    for label, facts in pools.items():
        subjects = [f["subject"] for f in facts]
        genus = {f["subject"]: p.key_of(f["object"]) for f in facts}
        learned, letters, known = [], [], []
        for s in subjects:
            v = p._word_vector(s, lex, vec(48))
            known.append(lex.id_of(s) >= 0)
            learned.append(np.asarray(v, dtype=float))
            letters.append(np.asarray(hash_char_features(s, vec(48)), dtype=float))
        result = {"موضوعات": len(subjects), "يعرفها المعجم بصورتها": sum(known)}
        for name, m in (("المتجه المتعلَّم", np.stack(learned)), ("ملامح الحروف", np.stack(letters))):
            u = unit(m)
            sims = u @ u.T
            np.fill_diagonal(sims, -2)
            nearest = sims.argmax(axis=1)
            agree = sum(genus[subjects[i]] == genus[subjects[j]] for i, j in enumerate(nearest))
            result[name] = round(agree / len(subjects), 3)
        rng = random.Random(9)
        chance = sum(genus[s] == genus[rng.choice(subjects)] for s in subjects) / len(subjects)
        result["المصادفة"] = round(chance, 3)
        result["أكثر الأجناس"] = Counter(genus.values()).most_common(5)
        report[label] = result

    # أمثلةٌ من الأب والميراث: الجيرانُ الثلاثة بالمتجه المتعلَّم
    facts = pools["الأب والميراث"]
    subjects = [f["subject"] for f in facts]
    u = unit(np.stack([np.asarray(p._word_vector(s, lex, vec(48)), dtype=float) for s in subjects]))
    sims = u @ u.T
    np.fill_diagonal(sims, -2)
    examples = {}
    for s in ("قطه", "كلب", "تفاحه", "شمس", "فيل", "بحر", "سياره", "ورده"):
        if s in subjects:
            i = subjects.index(s)
            top = np.argsort(-sims[i])[:3]
            examples[s] = [(subjects[j], round(float(sims[i, j]), 2)) for j in top]
    report["أمثلة"] = examples
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


asyncio.run(main())
