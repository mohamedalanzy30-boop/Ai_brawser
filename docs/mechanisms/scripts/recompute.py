"""إعادةُ حساب ثقة المصادر والمحجورات الـ٤٨٢ بالقاعدة الجديدة، على نسخة دماغ الأب (في الذاكرة، لا يُكتب شيء).

الثقةُ: تُرحَّل العدّاداتُ القديمة بـ`LEGACY_REAL_DISPUTE_SHARE` (يُمرَّر هنا قيمةً مقيسة) ويُقارَن الصدقُ والحكمُ قبلُ وبعد.
المحجورات: كلُّ محجورةٍ تُعاد «مقروءاً» إلى نسخةٍ بمصدرها، ثم تُفحَص بـ`glia.fact_findings` نفسها — ما لا تعود تُحجَر يعود.
"""
import asyncio
import json
import os
import sys
from collections import Counter

ROOT, BRAIN, OUT, SHARE = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
sys.path.insert(0, ROOT)
os.environ.update(ZUBAIR_SOURCES="wikipedia", ZUBAIR_WEB_MODEL="off", ZUBAIR_LIFE="off")

import zubair.brain.core.credibility as cred  # noqa: E402

cred.LEGACY_REAL_DISPUTE_SHARE = SHARE

from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core import glia  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402


def old_reliability(r: dict) -> float:
    return (r["confirmed"] + 1) / (r["confirmed"] + r["disputed"] / 2 + r["corrected"] + 2)


def old_trusted(r: dict) -> bool:
    obs = r["confirmed"] + r["disputed"] + r["corrected"]
    return obs < 5 or old_reliability(r) >= 0.5


async def main() -> None:
    raw = json.loads(open(BRAIN, encoding="utf-8").read())
    z = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert z._restore(json.loads(json.dumps(raw)))
    old = raw["lobes"]["credibility"]["records"]
    trust = {}
    rows = {row.source: row for row in z.credibility.report()}
    for name, r in old.items():
        trust[name] = {
            "قبل": {"صدق": round(old_reliability(r), 3), "يُؤخذ_منه": old_trusted(r)},
            "بعد": {"صدق": round(rows[name].reliability, 3), "يُؤخذ_منه": rows[name].trusted},
        }

    items = raw["lobes"]["glia"]["quarantine"]
    old_why = Counter(i["why"] for i in items)
    tick = z.ticks
    for item in items:
        z.parietal.learn_fact(item["subject"], item["object"], tick, "المقروء", item["relation"])
        if item.get("source"):
            z.credibility._provenance[z.parietal.key_of(item["subject"])] = item["source"]
    findings = glia.fact_findings(z)
    flagged = {(f.subject, f.object, f.relation): f.why for f in findings}
    present = set()
    for record in z.parietal.memory_records():
        for fact in (record.main, record.alt):
            if fact is not None and fact.taught_by == "المقروء":
                present.add((fact.subject, fact.object, record.relation))
    stays, returns = Counter(), Counter()
    occupied = Counter()
    returned_examples = []
    for item in items:
        key = (z.parietal.key_of(item["subject"]), z.parietal.key_of(item["object"]), item["relation"])
        if key not in present:
            # الجُداريُّ لم يُدخلها مقروءاً: مكانُها مشغولٌ بما هو أقوى (كلام الأب أو الميراث، `READ_MARGIN`) — فلا تعود بحال
            occupied[item["why"]] += 1
            continue
        why = flagged.get(key)
        if why is None:
            returns[item["why"]] += 1
            if len(returned_examples) < 15:
                returned_examples.append(f"{item['subject']} ← {item['object']} (كان: {item['why']})")
        else:
            stays[(item["why"], why)] += 1
    report = {
        "LEGACY_REAL_DISPUTE_SHARE": SHARE,
        "الثقة": trust,
        "المحجورات": {
            "العدد": len(items),
            "أسبابها_قبل": dict(old_why),
            "تعود": sum(returns.values()),
            "تعود_حسب_سببها_القديم": dict(returns),
            "تبقى": sum(stays.values()),
            "تبقى_حسب_(القديم، الجديد)": {f"{a} ← {b}": n for (a, b), n in stays.items()},
            "لا_تدخل_مكانها_مشغول": dict(occupied),
            "أمثلة_ما_يعود": returned_examples,
        },
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


asyncio.run(main())
