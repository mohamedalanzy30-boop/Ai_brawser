"""البند ٤: ديناميكيات المشاعر بالتشغيل على نسخةٍ من دماغ الأب (لا يُكتب شيءٌ على القرص).

أ. الغياب: رسالةٌ محايدة بعد دقيقة/ساعة/يوم/أسبوع من آخر حديث — هل ينزل الحبُّ والتعلّق والحزن نحو توازن؟
ب. التعوّد: المثيرُ نفسُه عشرين مرّة — هل تضعف الاستجابة؟
ج. ما يُنزل الحب: عشرون تصحيحاً متتالياً.
"""
import asyncio
import json
import os
import sys
import time

ROOT = sys.argv[1]
BRAIN = sys.argv[2]
OUT = open(sys.argv[3], "w", encoding="utf-8")
sys.path.insert(0, ROOT)
os.environ["ZUBAIR_SOURCES"] = "wikipedia"
os.environ["ZUBAIR_WEB_MODEL"] = "off"
os.environ["ZUBAIR_LIFE"] = "off"

from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402

RAW = json.loads(open(BRAIN, encoding="utf-8").read())


async def fresh():
    z = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert z._restore(json.loads(json.dumps(RAW))), "لم تُطبَّق النسخة"
    return z


def snap(z):
    e = z.emotion.save()
    h = z.hypothalamus.save()
    i = z.insula.save()
    basic = {k: round(v, 3) for k, v in e["basic"].items()}
    return {
        "basic": basic,
        "love": round(e["love"], 4), "att": round(e.get("attachment", float("nan")), 4),
        "longing": round(e["longing"], 4),
        "credit": round(e["credit"], 3),
        "blame": round(e["blame"], 3),
        "familiarity": round(h["intero"].get("familiarity", h["intero"].get("attachment", float("nan"))), 4),
        "confidence": round(h["intero"].get("confidence", float("nan")), 3) if "intero" in h else None,
        "boredom": round(h["intero"].get("boredom", float("nan")), 3) if "intero" in h else None,
        "mood": round(i["mood"]["valence"], 3) if "mood" in i else None,
    }


def say(*a):
    print(*a, file=OUT, flush=True)


async def main():
    z = await fresh()
    last = RAW["last_seen_at"]
    say("emotion.save keys:", sorted(z.emotion.save().keys()))
    say("hypothalamus.save keys:", sorted(z.hypothalamus.save().keys()))
    say("insula.save keys:", sorted(z.insula.save().keys()))
    say("\n# أ. لحظة النسخ:", json.dumps(snap(z), ensure_ascii=False))

    say("\n# أ. الغياب ثم «مرحبا» (نسخةٌ جديدة لكل مدّة، at = آخر حديث + المدّة)")
    for label, gap in (("دقيقة", 60e3), ("ساعة", 3600e3), ("يوم", 86400e3), ("أسبوع", 7 * 86400e3), ("شهر", 30 * 86400e3)):
        z = await fresh()
        await z.hear("مرحبا", at=last + gap)
        say(f"  بعد {label}:", json.dumps(snap(z), ensure_ascii=False))

    say("\n# أ٢. صمتٌ تامّ: ٢٠ رسالة «مرحبا» متباعدةً يوماً يوماً (لا مثيرَ عاطفيّ جديد)")
    z = await fresh()
    for d in range(1, 21):
        await z.hear("مرحبا", at=last + d * 86400e3)
        if d in (1, 2, 5, 10, 20):
            say(f"  اليوم {d}:", json.dumps(snap(z), ensure_ascii=False))

    say("\n# ب. التعوّد: الجملة نفسها ٢٠ مرّة («القطة حيوان») — قيمةُ اللوزة الخام والمشاعر بعد كلٍّ منها")
    z = await fresh()
    t0 = time.time() * 1000
    for k in range(1, 21):
        out = await z.hear("القطة حيوان", at=t0 + k * 20e3)
        raw = None
        for step in getattr(out, "trace", []) or []:
            pass
        if k in (1, 2, 3, 5, 10, 15, 20):
            say(f"  #{k}: {out.text[:40]!r}", json.dumps(snap(z), ensure_ascii=False))

    say("\n# ب٢. المدح المتكرّر: «شو القطة؟» ثم «أحسنت» ×٢٠ — السعادة والمفاجأة بعد كل مدح")
    z = await fresh()
    for k in range(1, 21):
        await z.hear("شو القطة؟")
        r = await z.judge_from_reply("أحسنت")
        await z.hear("أحسنت")
        if k in (1, 2, 3, 5, 10, 20):
            say(f"  #{k}: حكم={r[0] if r else None}", json.dumps(snap(z), ensure_ascii=False))

    say("\n# ج. ما يُنزل الحب: «شو القطة؟» ثم «لا غلط» ×٢٠")
    z = await fresh()
    for k in range(1, 21):
        await z.hear("شو القطة؟")
        r = await z.judge_from_reply("لا غلط")
        await z.hear("لا غلط")
        if k in (1, 2, 5, 10, 20):
            say(f"  #{k}: حكم={r[0] if r else None}", json.dumps(snap(z), ensure_ascii=False))


asyncio.run(main())
OUT.close()
