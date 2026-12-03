"""كم من «التعارضات» كانت وهمية؟ — إعادةُ الشهادة على عيّنةٍ من حقائق «المقروء» في نسخة دماغ الأب.

لا تُحفَظ أزواجُ التعارض في دماغه (عدّاداتٌ وحدها)، فيُعاد ما كان يحدث: يُسأل النموذجُ على الويب عن **الموضوع وحده**
(كما يفعل التطبيق، `sources._model_answer`)، ويُقارَن جنسُه بجنس الحقيقة المحفوظة مرّتين: بالقاعدة القديمة (`same_genus`:
لفظٌ مختلف = نزاع) وبالجديدة (`Zubair.relate_genera`: نفسُه/أعلى/أدنى = توافق، ومتنافيان = نزاع، ولا يُدرى = لا شيء).
"""
import asyncio
import json
import os
import random
import sys
import time
from collections import Counter

ROOT, BRAIN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
N = int(sys.argv[4]) if len(sys.argv) > 4 else 160
sys.path.insert(0, ROOT)
os.environ["ZUBAIR_LIFE"] = "off"

import httpx  # noqa: E402

from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core import sources  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402


async def main() -> None:
    raw = json.loads(open(BRAIN, encoding="utf-8").read())
    child = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert child._restore(raw)
    rows = [f for f in raw["lobes"]["parietal"]["facts"] if f["taught_by"] == "المقروء" and f["relation"] == "جنس"]
    random.Random(20261016).shuffle(rows)
    sample = rows[:N]

    # أعمقُ سلسلة «جنس» عنده — لضبط GENUS_CHAIN_DEPTH بالقياس لا بالظنّ
    depths = Counter(len(child._genus_ancestors(f["subject"])) for f in rows[:2000])

    sem = asyncio.Semaphore(1)
    results = []

    async def one(client: httpx.AsyncClient, fact: dict) -> None:
        async with sem:
            got, answered = await sources._model_answer(client, fact["subject"])
            await asyncio.sleep(31)
        theirs = got.definition.object if got is not None and got.definition is not None else None
        if not theirs or not sources.genus_key(theirs):
            results.append({"answered": answered, "said": None})
            return
        old_agree = sources.same_genus(fact["object"], theirs)
        new = child.relate_genera(fact["object"], theirs)
        results.append({
            "answered": True, "said": theirs, "claimed": fact["object"], "subject": fact["subject"],
            "old": "agree" if old_agree else "dispute", "new": new,
        })

    t0 = time.time()
    async with httpx.AsyncClient(timeout=sources.MODEL_TIMEOUT_SECONDS, follow_redirects=True) as client:
        await asyncio.gather(*(one(client, f) for f in sample))
    compared = [r for r in results if r.get("said")]
    old_disputes = [r for r in compared if r["old"] == "dispute"]
    by_new = Counter(r["new"] for r in old_disputes)
    spurious = sum(n for k, n in by_new.items() if k != "incompatible")
    report = {
        "sampled": len(sample),
        "model_answered_with_genus": len(compared),
        "model_failed_or_no_genus": len(results) - len(compared),
        "model_did_not_answer": sum(not r["answered"] for r in results),
        "old_agree": sum(r["old"] == "agree" for r in compared),
        "old_dispute": len(old_disputes),
        "old_disputes_by_new_rule": dict(by_new),
        "spurious": spurious,
        "spurious_share": round(spurious / len(old_disputes), 3) if old_disputes else None,
        "new_rule_on_all": dict(Counter(r["new"] for r in compared)),
        "chain_depths_of_2000_read_facts": dict(sorted(depths.items())),
        "seconds": round(time.time() - t0, 1),
        "examples": {
            k: [f"{r['subject']}: {r['claimed']} ↔ {r['said']}" for r in old_disputes if r["new"] == k][:12]
            for k in ("same", "related", "unknown", "incompatible")
        },
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


asyncio.run(main())


