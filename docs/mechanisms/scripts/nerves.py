"""البند ٦: هل يغيّر الجهازُ العصبي قراراً؟ استئصالٌ على نسخةٍ من دماغ الأب، وكلفتُه، وهل يُنفَّذ هودجكن–هكسلي.

ثلاثة تشغيلات للحوار نفسه: A وA2 عاديّان (لقياس الضجيج: ساعةُ الجدار في judge)، وB بلا جهاز (جسدٌ ساكن: soma صفر،
ولا يدفع الشعورُ الجسدَ). نقارن نصوصَ الأجوبة واستراتيجياتها والمشاعر بعد كل رسالة.
"""
import asyncio
import json
import os
import sys
import time

ROOT, BRAIN, OUTP = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = open(OUTP, "w", encoding="utf-8")
sys.path.insert(0, ROOT)
os.environ["ZUBAIR_SOURCES"] = "wikipedia"
os.environ["ZUBAIR_WEB_MODEL"] = "off"
os.environ["ZUBAIR_LIFE"] = "off"

from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402
from zubair.brain.lobes.emotion import Soma  # noqa: E402

RAW = json.loads(open(BRAIN, encoding="utf-8").read())
DIALOGUE = [
    "مرحبا", "شو القطة؟", "أحسنت", "شو الفيل؟", "لا غلط", "كيفك؟", "القطة صغيرة", "شو الكلب؟", "أحسنت",
    "ليش الثلج بارد؟", "لا غلط", "لا غلط", "شو الشمس؟", "أحسنت", "هل انت حزين؟", "شو حاسس؟", "التفاحة فاكهة",
    "شو التفاحة؟", "أحسنت", "مين علّمك القطة؟", "شو البحر؟", "لا غلط", "كيفك؟", "شو بتعرف؟", "أحسنت",
    "الفيل كبير", "مين أكبر الفيل ولا القطة؟", "أحسنت", "تصبح على خير", "كيفك؟",
]


async def fresh():
    z = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert z._restore(json.loads(json.dumps(RAW)))
    return z


TIMING = {"nervous": 0.0, "hear": 0.0, "calls": 0}


def timed(obj, name):
    f = getattr(obj, name)

    def w(*a, **k):
        t = time.perf_counter()
        try:
            return f(*a, **k)
        finally:
            TIMING["nervous"] += time.perf_counter() - t
            TIMING["calls"] += 1
    setattr(obj, name, w)


async def run(ablate: bool, time_it: bool = False):
    z = await fresh()
    if ablate:
        z._soma = lambda moment: Soma(arousal=0.0, bond=0.0, relief=0.0)
        z.nervous.on_feelings = lambda *a, **k: None
        z.nervous.on_verdict = lambda *a, **k: None
    if time_it:
        for n in ("bodily", "on_feelings", "on_verdict", "vitals", "advance"):
            if hasattr(z.nervous, n):
                timed(z.nervous, n)
    t0 = RAW["last_seen_at"] + 3600e3
    rows = []
    for k, msg in enumerate(DIALOGUE):
        verdict = await z.judge_from_reply(msg)
        t = time.perf_counter()
        out = await z.hear(msg, at=t0 + k * 30e3)
        TIMING["hear"] += time.perf_counter() - t
        e = z.emotion.save()
        rows.append({
            "msg": msg,
            "verdict": verdict[0] if verdict else None,
            "text": out.text,
            "strategy": getattr(out, "strategy", None),
            "basic": {kk: round(v, 2) for kk, v in e["basic"].items()},
            "body": {kk: round(v, 1) for kk, v in z.nervous.save()["body"].items()} if not ablate else None,
        })
    return rows


async def main():
    a = await run(False)
    a2 = await run(False)
    b = await run(True)
    TIMING.update(nervous=0.0, hear=0.0, calls=0)
    await run(False, time_it=True)

    def diff(x, y, field):
        return [i for i, (p, q) in enumerate(zip(x, y)) if p[field] != q[field]]

    print("الضجيج (A مقابل A2): نصوص", diff(a, a2, "text"), "مشاعر", len(diff(a, a2, "basic")), file=OUT)
    print("الاستئصال (A مقابل B): نصوص", diff(a, b, "text"), "استراتيجيات", diff(a, b, "strategy"),
          "مشاعر تغيّرت في", len(diff(a, b, "basic")), "من", len(a), "رسالة", file=OUT)
    for i in diff(a, b, "text"):
        print(f"  [{i}] «{a[i]['msg']}»\n     معه: {a[i]['text']}\n     بلاه: {b[i]['text']}", file=OUT)
    worst = max(range(len(a)), key=lambda i: max(abs(a[i]["basic"][k] - b[i]["basic"][k]) for k in a[i]["basic"]))
    print("أكبر فرقٍ في المشاعر عند الرسالة", worst, a[worst]["msg"], "\n  معه", a[worst]["basic"], "\n  بلاه", b[worst]["basic"], file=OUT)
    print("الجسد على مدى الحوار (معه):", [r["body"]["heart_bpm"] for r in a][::3], file=OUT)
    print("أعلى كورتيزول:", max(r["body"]["cortisol_ug"] for r in a), file=OUT)
    loaded = sorted(m for m in sys.modules if m.startswith("zubair.brain.nervous"))
    print("وحداتُ الجهاز العصبي المحمَّلة بعد الحوارات:", loaded, file=OUT)
    print(f"الكلفة: {TIMING['calls']} نداءً للجهاز في {len(DIALOGUE)} رسالة = {1000*TIMING['nervous']/len(DIALOGUE):.2f} مث/رسالة،"
          f" من أصل {1000*TIMING['hear']/len(DIALOGUE):.1f} مث لـ hear (على الحاسوب)", file=OUT)


asyncio.run(main())
OUT.close()
