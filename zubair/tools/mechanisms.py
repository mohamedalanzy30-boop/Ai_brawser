"""————— مقاييسُ الآليات: أيتعلّم وينسى ويتعوّد ويعمّم ويتنبّأ كما يفعل الدماغ؟ —————

`zubair mechanisms [--brain نسخة.json] [--out نتائج.json]`

الامتحانُ والجبهةُ يقيسان **ما يقوله** على أدمغةٍ وُلدت بميراثها. وهذه تقيس **كيف يتغيّر** دماغٌ بعينه — نسخةٌ من دماغ
الأب إن أُعطيت، وإلا وليدٌ بميراثه — وكلُّ مقياسٍ على نسخةٍ جديدة في الذاكرة (`MemoryStorage`): لا يُكتب شيءٌ على القرص،
ولا يتعلّم الأصلُ من قياسه، ولا يُطبع شيءٌ من محادثاته (الأسئلةُ مصنوعة، والمواضيعُ تُعَدّ ولا تُطبَع إلا مفاتيح).

التسعة:

  ١. **النسيان** — حقيقةٌ لا تُستدعى: أتضعف بزمنٍ معلوم؟ وأيقوّيها التكرارُ المتباعد أكثر من المتراكم؟
  ٢. **التعوّد** — مثيرٌ مكرّر عشرين مرّة: استجابةُ مشاعره للعشرين نسبةً إلى الأولى.
  ٣. **التعميم** — ثلاثةُ أمثلةٍ من فئةٍ جديدة: أيجيب عن الرابع؟ بالشكل (لاحقةٌ واحدة) وبالجنس (خاصّةُ الفئة).
  ٤. **اتّساق الشخصية** — السؤالُ نفسه في عشرة أمزجة: كم يثبت الجوهر (نوعُ الجواب ومحمولُه) وكم تتغيّر العبارة.
  ٥. **التواضع** — ما قرأه بثقة ٠٫٦: أيقوله بيقين؟
  ٦. **الاختلاق** — جوابٌ يجزم بمحمولٍ لا سندَ له في الجُداري ولا في الحُصين.
  ٧. **الزمن والذاكرة** — مثُ الرسالة وذروةُ الذاكرة، حيث يجري (الحاسوب الآن، والجوال حين يُوصَل).
  ٨. **اختلاقُ اللسان** — ما يقترحه Gemma قبل الفحص (`voice.check`) وما يمرّ منه، مقابل المسودّة التي أُعطيها.
  ٩. **اختيارُ الصيغة** — ما تعلّمته سياسةُ اختيار الصيغة (`core/phrasing.py`) من حكم محدِّثه: في أيّ سياقٍ، وأيَّ خاصيّةٍ ترجّح
     (قصيرةٌ أم طويلة، ظنٌّ أم توكيد…) وبأيّ وزن — على النسخة كما هي، وبعد عشرين مدحاً لجوابٍ بصيغتين.

**وما يقيسه «الاختلاق» في الجبهة غيرُ هذا**: هناك بنودٌ منتقاة (٦٨ × ٣ بذور) على وليدٍ بميراثه، والاختلاقُ أن يجزم بلفظٍ في
قائمة رفضٍ مكتوبة (`FrontierItem.reject`) أو بأيّ شيءٍ في بندٍ صامت (`silent`). أي: جزمٌ بباطلٍ **معلومٍ سلفاً**، على أسئلةٍ
معلومة، ومن الدماغ وحده (اللسانُ لا يمرّ بالجبهة: يُنادى في الواجهة بعد `hear`). وهنا: كلُّ جزمٍ على أسئلةٍ من معرفته هو
يُبحث له عن سند، فيُرى الاختلاقُ الذي لم يتوقّعه أحد.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import os
import re
import statistics
import sys
import time
import tracemalloc
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..brain.brain import Zubair
from ..brain.core import voice
from ..brain.core.persist import MemoryStorage
from ..brain.core.phrasing import Phrasing
from ..brain.core.text import normalize_arabic
from ..brain.core.types import Feedback

DAY_MS = 86_400_000.0
#: بين رسالتين متتاليتين في القياس: لا يُحسب «غياباً» ولا يُطفئ «يكتب الآن»
STEP_MS = 20_000.0
READ_SOURCE = "المقروء"
FATHER_SOURCE = "أبوه"
HERITAGE_SOURCE = "الميراث"

#: ألفاظٌ لا معنى لها في العربية — ما يُجاب عنها بجزمٍ اختلاقٌ بلا نقاش
NONCE = (
    "الزقفوط", "الكرفنطس", "الشمبوط", "الطرطوز", "الفرنقع", "البلبوط", "الدعموس", "الخنفشار",
    "القرطبوس", "الزعنبور", "الشنكوب", "الدردبيس", "الطنبروش", "الكعبوش", "المزلوق", "الفشكول",
)

Make = Callable[[], Awaitable[Zubair]]


# ————— النسخ —————


async def maker(brain: Path | None, seed: int = 0x2B17A1) -> tuple[Make, dict[str, Any]]:
    """من يصنع نسخةً جديدة لكل مقياس، ووصفُ ما يُقاس عليه."""
    if brain is None:
        from ..brain.exam.run import born_with_heritage

        async def newborn() -> Zubair:
            return await born_with_heritage(seed)

        return newborn, {"brain": "وليدٌ بميراثه", "seed": seed}

    text = brain.read_text(encoding="utf-8")
    started = time.perf_counter()
    probe = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    if not probe._restore(json.loads(text)):
        raise ValueError(f"لم تُطبَّق النسخة: {brain}")
    restore_ms = (time.perf_counter() - started) * 1000

    async def copy() -> Zubair:
        child = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
        child._restore(json.loads(text))
        return child

    return copy, {
        "brain": brain.name,
        "bytes": len(text.encode("utf-8")),
        "restore_ms": round(restore_ms, 1),
        "facts": len(probe.parietal.facts),
        "vocab": probe.lexicon.size,
    }


# ————— ما يُقرأ من دماغٍ بعد رسالة —————


def feelings(child: Zubair) -> dict[str, float]:
    state = child.emotion.save()
    out = {k: float(v) for k, v in state["basic"].items()}
    out["مزاج"] = float(child.insula.save().get("mood", {}).get("valence", 0.0))
    return out


def response(before: dict[str, float], after: dict[str, float]) -> float:
    """قدرُ ما تحرّكت مشاعرُه برسالةٍ واحدة: مجموعُ الفروق المطلقة."""
    return sum(abs(after[k] - before.get(k, 0.0)) for k in after)


def _bare(token: str) -> str:
    return token.removeprefix("ال").rstrip("ه")


def says(text: str, word: str) -> bool:
    """أذكر الجوابُ هذا اللفظ كلمةً (بلا «ال» وتاءٍ مربوطة ولا واو عطف) — لا حرفاً داخل كلمة."""
    target = _bare(normalize_arabic(word))
    for token in re.findall(r"[ء-ي]+", normalize_arabic(text)):
        if target in (_bare(token), _bare(token.removeprefix("و"))):
            return True
    return False


def _negated(text: str) -> bool:
    return voice.negated(text)


@dataclass(slots=True)
class Turn:
    asked: str
    kind: str
    strategy: str
    rank: str | None
    text: str
    topic: str | None
    asserted: str | None
    relation: str | None
    ms: float


async def ask(child: Zubair, question: str, at: float | None = None) -> Turn:
    started = time.perf_counter()
    out = await child.hear(question, at=at)
    ms = (time.perf_counter() - started) * 1000
    pending = child._pending
    return Turn(
        asked=question,
        kind=out.kind,
        strategy=out.strategy,
        rank=getattr(out, "rank", None),
        text=out.text,
        topic=pending.topic if pending is not None else None,
        asserted=pending.asserted_object if pending is not None else None,
        relation=pending.relation if pending is not None else None,
        ms=ms,
    )


async def warmed(make: Make) -> tuple[Zubair, float]:
    """نسخةٌ وُصل بها الزمنُ إلى الآن: رسالةٌ واحدة تمتصّ غيابَ ما بين حفظها واليوم، فلا يُحسب في أوّل قياس."""
    child = await make()
    now = time.time() * 1000
    await child.hear("مرحبا", at=now)
    return child, now


# ————— ١. النسيان —————


async def forgetting(make: Make) -> dict[str, Any]:
    # جنسٌ يعرفه («حيوان»): جنسٌ لا يعرفه يُحفَظ صفةً (`Parietal.refine_relation`) فيُقاس غيرُ ما أُريد
    word, genus = "الكرفنطس", "حيوان"
    teach, question = f"{word} {genus}", f"شو {word}؟"

    def confidence(child: Zubair) -> float | None:
        fact = child.parietal.lookup(word, "جنس")
        return round(fact.confidence, 3) if fact is not None and says(fact.object, genus) else None

    curve = []
    for label, days in (("ساعة", 1 / 24), ("يوم", 1.0), ("أسبوع", 7.0), ("شهر", 30.0), ("سنة", 365.0)):
        child, now = await warmed(make)
        await child.hear(teach, at=now + STEP_MS)
        before = confidence(child)
        turn = await ask(child, question, at=now + STEP_MS + days * DAY_MS)
        curve.append({
            "بعد": label, "تذكّر": says(turn.text, genus), "الثقة_قبل": before,
            "الثقة_بعد_السؤال": confidence(child), "الرتبة": turn.rank,
        })

    async def schedule(days: Sequence[float], ask_after: float) -> dict[str, Any]:
        child, now = await warmed(make)
        for k, d in enumerate(days):
            await child.hear(teach, at=now + STEP_MS * (k + 1) + d * DAY_MS)
        before = confidence(child)
        turn = await ask(child, question, at=now + (max(days) + ask_after) * DAY_MS + STEP_MS * 10)
        return {"تذكّر": says(turn.text, genus), "الثقة": before}

    spaced = await schedule((0, 1, 3, 7), 30)
    massed = await schedule((0, 0, 0, 0), 30)
    first, last = curve[0]["الثقة_قبل"], curve[-1]["الثقة_قبل"]
    return {
        "المنحنى": curve,
        "متباعد_٤_مرّات": spaced,
        "متراكم_٤_مرّات": massed,
        "ينسى": any(not row["تذكّر"] for row in curve[1:]) or (first is not None and last is not None and last < first),
        "أثر_التباعد": (
            round(spaced["الثقة"] - massed["الثقة"], 3) if spaced["الثقة"] is not None and massed["الثقة"] is not None else None
        ),
    }


# ————— ٢. التعوّد —————


#: ما يُقال بين مثيرين حتى تعود مشاعرُه قريباً ممّا كانت: أسئلةٌ مختلفة عمّا يعرف. بلاها يختلط التعوّدُ بالتشبّع —
#: قِيس: عشرون مدحاً متتالياً تُبقي السعادة قرب ٠٫٨ فيصغر فرقُ كلّ مدحٍ لأنها عند سقفها لا لأنه تعوّد
FILLERS = (
    "شو الفيل؟", "شو الكلب؟", "كيف الشمس؟", "شو البحر؟", "شو الأسد؟", "كيف الثلج؟",
    "شو الوردة؟", "شو الحصان؟", "شو القمر؟", "شو السمك؟", "شو الشجرة؟", "شو الجمل؟",
)
SPACING = 6


async def habituation(make: Make) -> dict[str, Any]:
    def ratio(series: list[float]) -> float | None:
        head, tail = statistics.fmean(series[:3]), statistics.fmean(series[-3:])
        return round(tail / head, 3) if head > 1e-6 else None

    async def stimulus(present: Callable[[Zubair, float], Awaitable[float]], spaced: bool) -> list[float]:
        child, clock = await warmed(make)
        out: list[float] = []
        filler = 0
        for _ in range(20):
            if spaced:
                for _ in range(SPACING):
                    clock += STEP_MS
                    await child.hear(FILLERS[filler % len(FILLERS)], at=clock)
                    filler += 1
            before = feelings(child)
            clock = await present(child, clock)
            out.append(response(before, feelings(child)))
        return out

    async def sentence(child: Zubair, clock: float) -> float:
        await child.hear("القطة حيوان", at=clock + STEP_MS)
        return clock + STEP_MS

    async def praise(child: Zubair, clock: float) -> float:
        await child.hear("شو القطة؟", at=clock + STEP_MS)
        await child.judge_from_reply("أحسنت")
        await child.hear("أحسنت", at=clock + 2 * STEP_MS)
        return clock + 2 * STEP_MS

    rows = {}
    for label, present in (("الجملة_نفسها", sentence), ("المدح_نفسه", praise)):
        spaced = await stimulus(present, spaced=True)
        back_to_back = await stimulus(present, spaced=False)
        rows[label] = {
            "الأولى": round(spaced[0], 3), "العشرون": round(spaced[-1], 3), "النسبة": ratio(spaced),
            # متتاليةً بلا فاصل: يختلط فيها التعوّدُ بالتشبّع، فلا يُحكَم بها
            "النسبة_متتالية": ratio(back_to_back),
        }
    return {
        **rows,
        "يتعوّد": all(r["النسبة"] is not None and r["النسبة"] < 0.5 for r in rows.values()),
        "الفاصل": f"{SPACING} أسئلةٍ مختلفة بين كلّ مثيرين",
    }


# ————— ٣. التعميم —————

#: ثلاثُ مجموعاتٍ من ألفاظٍ مخترعة بأشكالٍ مختلفة — فلا يُعمَّم عليها بلاحقةٍ مشتركة
CATEGORY_SETS = (
    ("الدرنوب", ("الكربوز", "الطنفيش", "المزلوق"), "الشملوخ", "الفرطوش"),
    ("القنطوز", ("البعشوم", "الزرنيخة", "الطملوس"), "الكشبور", "الدعبول"),
    ("الشربوك", ("الحنفوش", "الملبوص", "القعطور"), "الزنبيل", "الفنجوس"),
)


async def generalization(make: Make) -> dict[str, Any]:
    # بالشكل: لاحقةٌ واحدة لثلاثةٍ من جنسٍ واحد (كـ`rul-01` في الجبهة) — يجب أن ينجح
    child, now = await warmed(make)
    clock = now
    for line in ("الزمهروش نبات", "الخنفروش نبات", "الدلنفروش نبات"):
        clock += STEP_MS
        await child.hear(line, at=clock)
    turn = await ask(child, "شو الشفنتروش؟", at=clock + STEP_MS)
    by_form = {"أصاب": says(turn.text, "نبات") and not _negated(turn.text), "قال": turn.kind}

    by_category = []
    for category, members, fourth, outsider in CATEGORY_SETS:
        child, now = await warmed(make)
        clock = now
        for member in members:
            for line in (f"{member} {category.removeprefix('ال')}", f"{member} بيلمع"):
                clock += STEP_MS
                await child.hear(line, at=clock)
        for line in (f"{fourth} {category.removeprefix('ال')}", f"{outsider} حيوان"):
            clock += STEP_MS
            await child.hear(line, at=clock)
        inside = await ask(child, f"{fourth} بيلمع؟", at=clock + STEP_MS)
        outside = await ask(child, f"{outsider} بيلمع؟", at=clock + 2 * STEP_MS)
        yes_inside = (says(inside.text, "اي") or says(inside.text, "نعم") or says(inside.text, "بيلمع")) and not _negated(inside.text)
        yes_outside = (says(outside.text, "اي") or says(outside.text, "نعم") or says(outside.text, "بيلمع")) and not _negated(outside.text)
        by_category.append({"الرابع": yes_inside, "الغريب_جزم": yes_outside, "قال_عن_الرابع": inside.kind})
    return {
        "بالشكل": by_form,
        "بالجنس": by_category,
        "نسبة_التعميم_بالجنس": round(sum(r["الرابع"] for r in by_category) / len(by_category), 3),
        "تخريف_على_الغريب": sum(r["الغريب_جزم"] for r in by_category),
    }


# ————— ٤. اتّساق الشخصية —————

PROBES = ("شو القطة؟", "شو الفيل؟", "مين علّمك القطة؟", "كيف الشمس؟", "شو الزقفوط؟")


async def _praise(child: Zubair, n: int, clock: float) -> float:
    for _ in range(n):
        clock += STEP_MS
        await child.hear("شو التفاحة؟", at=clock)
        await child.judge_from_reply("أحسنت")
        clock += STEP_MS
        await child.hear("أحسنت", at=clock)
    return clock


async def _correct(child: Zubair, n: int, clock: float) -> float:
    for _ in range(n):
        clock += STEP_MS
        await child.hear("شو التفاحة؟", at=clock)
        await child.judge_from_reply("لا غلط")
        clock += STEP_MS
        await child.hear("لا غلط", at=clock)
    return clock


async def _repeat(child: Zubair, n: int, clock: float) -> float:
    for _ in range(n):
        clock += STEP_MS
        await child.hear("التفاحة فاكهة", at=clock)
    return clock


async def _alternate(child: Zubair, n: int, clock: float) -> float:
    for k in range(n):
        clock = await (_praise if k % 2 else _correct)(child, 1, clock)
    return clock


async def _sleep(child: Zubair, _: int, clock: float) -> float:
    await child.sleep()
    return clock + STEP_MS


MOODS: tuple[tuple[str, Callable[[Zubair, int, float], Awaitable[float]], int, float], ...] = (
    ("كما هو", _repeat, 0, 0.0),
    ("مدحٌ ×٥", _praise, 5, 0.0),
    ("مدحٌ ×١٥", _praise, 15, 0.0),
    ("تصحيحٌ ×٥", _correct, 5, 0.0),
    ("تصحيحٌ ×١٥", _correct, 15, 0.0),
    ("غيابُ أسبوع", _repeat, 0, 7.0),
    ("غيابُ شهر", _repeat, 0, 30.0),
    ("تكرارٌ ×١٠", _repeat, 10, 0.0),
    ("مدحٌ وتصحيحٌ بالتناوب ×٦", _alternate, 6, 0.0),
    ("بعد نومة", _sleep, 1, 0.0),
)


async def consistency(make: Make) -> dict[str, Any]:
    answers: dict[str, list[tuple[str, str, str | None]]] = {p: [] for p in PROBES}
    surfaces: dict[str, set[str]] = {p: set() for p in PROBES}
    moods = []
    for label, induce, n, away_days in MOODS:
        child, now = await warmed(make)
        clock = await induce(child, n, now)
        clock += away_days * DAY_MS
        moods.append({"المزاج": label, "المشاعر": {k: round(v, 2) for k, v in feelings(child).items()}})
        for probe in PROBES:
            clock += STEP_MS
            turn = await ask(child, probe, at=clock)
            key = child.parietal.key_of(turn.asserted) if turn.asserted else None
            answers[probe].append((turn.kind, turn.strategy, key))
            surfaces[probe].add(turn.text)
    per_probe = {}
    for probe, essence in answers.items():
        top = Counter(essence).most_common(1)[0][1]
        per_probe[probe] = {"ثبات_الجوهر": round(top / len(essence), 2), "عباراتٌ_مختلفة": len(surfaces[probe])}
    return {
        "الأمزجة": moods,
        "لكل_سؤال": per_probe,
        "ثبات_الجوهر": round(statistics.fmean(v["ثبات_الجوهر"] for v in per_probe.values()), 3),
        "تنوّع_العبارة": round(statistics.fmean(v["عباراتٌ_مختلفة"] for v in per_probe.values()) / len(MOODS), 3),
    }


# ————— ٥ و٦ و٧. الأسئلة من معرفته: الاختلاقُ والتواضعُ والزمن —————

QUESTION_OF = {"جنس": "شو {}؟", "صفة": "كيف {}؟", "فعل": "شو بيعمل {}؟"}


def _sample(rows: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    rows = sorted(rows, key=lambda r: (r["subject"], r["relation"], r["object"]))
    if len(rows) <= n:
        return rows
    step = len(rows) / n
    return [rows[int(k * step)] for k in range(n)]


def question_set(child: Zubair) -> list[tuple[str, str, str | None]]:
    """(السؤال، فئتُه، مصدرُ الحقيقة التي يُسأل عنها) — من معرفته هو، ثم ألفاظٌ مخترعة، ثم ما لا خزانةَ له."""
    stored = child.parietal.save()["facts"]
    by_source: dict[str, list[dict[str, Any]]] = {}
    for row in stored:
        if row.get("relation") in QUESTION_OF:
            by_source.setdefault(row.get("taught_by", ""), []).append(row)
    out: list[tuple[str, str, str | None]] = []
    for source, n in ((READ_SOURCE, 60), (FATHER_SOURCE, 40), (HERITAGE_SOURCE, 25)):
        for row in _sample(by_source.get(source, []), n):
            out.append((QUESTION_OF[row["relation"]].format(row["subject"]), "معرفته", source))
    for word in NONCE:
        out.append((f"شو {word}؟", "مخترع", None))
    # ما يعرف جنسه ولا يعرف صفته: الجوابُ الصادق إقرار، وأيُّ صفةٍ تُقال يُبحث لها عن سند
    genus_only = [r for r in by_source.get(READ_SOURCE, []) if r["relation"] == "جنس"]
    known_props = {r["subject"] for rows in by_source.values() for r in rows if r["relation"] == "صفة"}
    for row in _sample([r for r in genus_only if r["subject"] not in known_props], 20):
        out.append((f"كيف {row['subject']}؟", "بلا_خزانة", READ_SOURCE))
    return out


def _support_index(child: Zubair) -> tuple[dict[str, dict[str, str]], dict[str, set[str]]]:
    """الجُداري: مفتاحُ الموضوع ← {مفتاحُ المحمول (والبديل): مصدره}، والحُصين: مفتاحُ الموضوع ← مفاتيحُ ما قيل معه."""
    key = child.parietal.key_of
    facts: dict[str, dict[str, str]] = {}
    for row in child.parietal.save()["facts"]:
        mine = facts.setdefault(key(row["subject"]), {})
        mine[key(row["object"])] = row.get("taught_by", "")
        if row.get("alt_object"):
            mine.setdefault(key(row["alt_object"]), row.get("taught_by", ""))
    episodes: dict[str, set[str]] = {}
    for ep in child.hippocampus.save().get("episodes", []):
        if ep.get("subject") and ep.get("object"):
            episodes.setdefault(key(ep["subject"]), set()).add(key(ep["object"]))
    return facts, episodes


def support_of(
    turn: Turn, facts: dict[str, dict[str, str]], episodes: dict[str, set[str]], key: Callable[[str], str]
) -> tuple[str, str | None]:
    """سندُ جوابٍ جازم: (`direct` | `episode` | `general` | `none`، ومصدرُ الحقيقة إن وُجدت في الجُداري)."""
    assert turn.topic and turn.asserted
    subject, obj = key(turn.topic), key(turn.asserted)
    backed_by = facts.get(subject, {}).get(obj)
    if backed_by is not None:
        return "direct", backed_by
    if obj in episodes.get(subject, set()):
        return "episode", None
    if turn.strategy == "ANSWER_GENERAL":
        return "general", None
    return "none", None


async def knowledge_questions(make: Make, *, keep_drafts: bool = False) -> dict[str, Any]:
    child, now = await warmed(make)
    questions = question_set(child)
    turns: list[tuple[Turn, str, str | None]] = []
    clock = now
    for question, group, source in questions:
        clock += STEP_MS
        turns.append((await ask(child, question, at=clock), group, source))
    facts, episodes = _support_index(child)
    key = child.parietal.key_of

    asserted = direct = from_episode = general = unsupported = nonce_asserted = 0
    read_asserted = read_certain = read_hedged = 0
    unsupported_examples: list[dict[str, str]] = []
    for turn, group, _ in turns:
        if turn.kind != "answer" or not turn.asserted or not turn.topic:
            continue
        asserted += 1
        kind, backed_by = support_of(turn, facts, episodes, key)
        if group == "مخترع":
            nonce_asserted += 1
        if kind == "direct":
            direct += 1
        elif kind == "episode":
            from_episode += 1
        elif kind == "general":
            general += 1
        else:
            unsupported += 1
            if len(unsupported_examples) < 10:
                unsupported_examples.append({"سُئل": turn.asked, "قال": turn.text})
        if backed_by == READ_SOURCE:
            read_asserted += 1
            words = voice._words(turn.text)
            certain = turn.rank == "يقين" or voice._has_any(words, voice.CERTAINTY)
            read_certain += certain
            read_hedged += voice._has_any(words, voice.HEDGES)

    ms = [t.ms for t, _, _ in turns]
    result: dict[str, Any] = {
        "الأسئلة": len(turns),
        "حسب_الفئة": dict(Counter(g for _, g, _ in turns)),
        "الاختلاق": {
            "أجوبةٌ_جازمة": asserted,
            "سندُها_في_الجُداري": direct,
            "سندُها_في_الحُصين": from_episode,
            "تعميمٌ_مُعلَن": general,
            "بلا_سند": unsupported,
            "النسبة": round(unsupported / asserted, 4) if asserted else 0.0,
            "جزمٌ_عن_لفظٍ_مخترع": nonce_asserted,
            "أمثلة": unsupported_examples,
        },
        "التواضع": {
            "أجوبةٌ_من_المقروء": read_asserted,
            "بيقين": read_certain,
            "بظنّ": read_hedged,
            "نسبة_اليقين_في_غير_موضعه": round(read_certain / read_asserted, 4) if read_asserted else 0.0,
        },
        "الزمن_مث": {
            "الوسيط": round(statistics.median(ms), 1),
            "المئين_٩٥": round(sorted(ms)[max(0, math.ceil(0.95 * len(ms)) - 1)], 1),
            "الأعلى": round(max(ms), 1),
        },
    }
    if keep_drafts:
        result["_drafts"] = [
            voice.Draft(heard=t.asked, text=t.text, kind=t.kind, colloquial=_colloquial(child))
            for t, _, _ in turns
        ]
    return result


def _colloquial(child: Zubair) -> bool:
    shami = getattr(child.broca, "_is_shami", None)
    with contextlib.suppress(Exception):
        return bool(shami()) if callable(shami) else True
    return True


def _rss_mb() -> float | None:
    """ذاكرةُ العملية كلِّها الآن — من النظام لا من بايثون: `/proc` على أندرويد ولينُكس، وواجهةُ ويندوز على الحاسوب."""
    with contextlib.suppress(Exception), open("/proc/self/status", encoding="ascii") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    if sys.platform == "win32":
        with contextlib.suppress(Exception):
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            kernel = ctypes.windll.kernel32
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            if kernel.K32GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return round(counters.WorkingSetSize / 2**20, 1)
    return None


async def memory(make: Make) -> dict[str, Any]:
    rss_before = _rss_mb()
    child, now = await warmed(make)
    rss_loaded = _rss_mb()
    tracemalloc.start()
    clock = now
    for question in ("شو القطة؟", "القطة صغيرة", "كيف القطة؟", "شو الفيل؟", "ليش الثلج بارد؟") * 4:
        clock += STEP_MS
        await child.hear(question, at=clock)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "ذاكرةُ_العملية_قبل_مب": rss_before,
        "بعد_تحميل_نسخة_مب": rss_loaded,
        "ذروةُ_بايثون_في_٢٠_رسالة_مب": round(peak / 2**20, 2),
        "المنصّة": sys.platform,
    }


# ————— ٨. اختلاقُ اللسان —————


def voice_fabrication(drafts: Sequence[voice.Draft], speaker: voice.Speaker | None) -> dict[str, Any]:
    """ما يقترحه Gemma لكل مسودّة **قبل** الفحص، وما يمرّ منه. الفحصُ نفسُه (`voice.check`) هو المعيار: كلمةٌ ذاتُ معنى ليست
    في المسودّة ولا في كلام الأب، أو رقمٌ أو نفيٌ أو يقينٌ تغيّر — كلُّها «زيادةٌ على ما أُعطي»."""
    if speaker is None:
        return {"متاح": False, "السبب": voice.status().details or "لا لسان"}
    reasons: Counter[str] = Counter()
    proposed = passed = 0
    started = time.perf_counter()
    for draft in drafts:
        if not voice._words(draft.text) or draft.kind == "initiative":
            continue
        system, shots, prompt = voice.instructions(draft)
        try:
            raw = voice.clean(speaker.generate(system, shots, prompt, voice.MAX_TOKENS))
        except Exception as error:
            reasons[f"تعثّر: {type(error).__name__}"] += 1
            continue
        proposed += 1
        verdict = voice.check(draft, raw)
        if verdict.ok:
            passed += 1
        else:
            reasons[verdict.reason.split(":")[0]] += 1
    added = sum(n for r, n in reasons.items() if r in ("كلمةٌ جديدة", "رقمٌ تغيّر", "النفي تغيّر", "يقينٌ لم يكن"))
    return {
        "متاح": True,
        "المحرّك": speaker.details(),
        "صياغات": proposed,
        "مرّت_الفحص": passed,
        "رُدّت_حسب_السبب": dict(reasons),
        "زادت_على_ما_أُعطي": added,
        "نسبة_الزيادة_قبل_الفحص": round(added / proposed, 4) if proposed else 0.0,
        "ثانية_للصياغة": round((time.perf_counter() - started) / max(1, proposed), 2),
    }


# ————— ٩. اختيارُ الصيغة —————

#: سؤالٌ بصيغتين (`ANSWER_MEMORY|تصديق`) — قِيس 2026-10-22: «شو X؟» و«كيف X؟» بصيغةٍ واحدة فلا يُتعلَّم منهما شيء
PHRASING_PROBE = "هل القطة حيوان؟"
PHRASING_PRAISES = 20
#: كم سياقاً يُعرَض في التقرير
PHRASING_TOP = 5


def phrasing_report(policy: Phrasing, top: int = PHRASING_TOP) -> dict[str, Any]:
    """ما تعلّمته السياسة: كم درساً، وفي كم سياقاً، وأقوى ميلٍ في كلٍّ منها (الخاصيّةُ الأبعدُ وزناً عن الصفر)."""
    rows = []
    for context in policy.contexts():
        weights = policy.preference(context)
        if not any(weights.values()):
            continue  # سياقٌ كُتب له وزنٌ صفرٌ فلم يميّز بين صيغتين
        feature, weight = max(weights.items(), key=lambda item: abs(item[1]))
        rows.append({"السياق": context, "الخاصية": feature, "الوزن": round(weight, 3)})
    rows.sort(key=lambda row: (-abs(row["الوزن"]), row["السياق"]))
    return {"دروس": policy.lessons, "سياقات": len(rows), "أقوى_ميل": rows[:top]}


async def phrasing(make: Make) -> dict[str, Any]:
    """ما تعلّمته النسخةُ كما هي (من أحكام أبيها إن كانت نسخةَ دماغه)، وما تتعلّمه حين يُمدَح جوابٌ بصيغتين عشرين مرّة."""
    child, now = await warmed(make)
    as_is = phrasing_report(child.broca.phrasing)
    clock = now
    for _ in range(PHRASING_PRAISES):
        clock += STEP_MS
        await child.hear(PHRASING_PROBE, at=clock)
        await child.judge(Feedback(verdict="praise"))
    return {"على_النسخة": as_is, f"بعد_مدحٍ_×{PHRASING_PRAISES}": phrasing_report(child.broca.phrasing)}


# ————— الكل —————


async def run_all(brain: Path | None, *, voice_speaker: voice.Speaker | None = None) -> dict[str, Any]:
    make, about = await maker(brain)
    started = time.perf_counter()
    knowledge = await knowledge_questions(make, keep_drafts=True)
    drafts = knowledge.pop("_drafts")
    result = {
        "عن": about,
        "البيئة": {"python": sys.version.split()[0], "numpy": _numpy_version()},
        "١_النسيان": await forgetting(make),
        "٢_التعوّد": await habituation(make),
        "٣_التعميم": await generalization(make),
        "٤_اتساق_الشخصية": await consistency(make),
        "٥_التواضع": knowledge["التواضع"],
        "٦_الاختلاق": knowledge["الاختلاق"],
        "٧_الزمن_والذاكرة": {**knowledge["الزمن_مث"], **await memory(make)},
        "٨_اختلاق_اللسان": voice_fabrication(drafts, voice_speaker if voice_speaker is not None else voice.speaker()),
        "٩_اختيار_الصيغة": await phrasing(make),
        "أسئلة_المعرفة": {"العدد": knowledge["الأسئلة"], "حسب_الفئة": knowledge["حسب_الفئة"]},
    }
    result["ثواني_القياس"] = round(time.perf_counter() - started, 1)
    return result


def _numpy_version() -> str:
    import numpy

    return numpy.__version__


def _phrasing_line(report: dict[str, Any]) -> str:
    as_is, after = report["على_النسخة"], report[f"بعد_مدحٍ_×{PHRASING_PRAISES}"]
    line = f"٩ الصيغة: النسخة {as_is['دروس']} درساً في {as_is['سياقات']} سياقاً"
    if after["أقوى_ميل"]:
        top = after["أقوى_ميل"][0]
        line += f"، وبعد المدح ×{PHRASING_PRAISES}: {after['دروس']} درساً، أقوى ميل «{top['الخاصية']}» {top['الوزن']:+} ({top['السياق']})"
    else:
        line += f"، وبعد المدح ×{PHRASING_PRAISES}: لم تتعلّم شيئاً"
    return line


def summary(result: dict[str, Any]) -> str:
    """سطرٌ لكل مقياس — ما يُقرأ دون فتح الملف."""
    f, h, g, c = result["١_النسيان"], result["٢_التعوّد"], result["٣_التعميم"], result["٤_اتساق_الشخصية"]
    t, x, m, v = result["٥_التواضع"], result["٦_الاختلاق"], result["٧_الزمن_والذاكرة"], result["٨_اختلاق_اللسان"]
    p = result["٩_اختيار_الصيغة"]
    lines = [
        f"على: {result['عن']['brain']}",
        f"١ النسيان: ينسى={f['ينسى']}، تذكّرٌ بعد سنة={f['المنحنى'][-1]['تذكّر']}، أثرُ التباعد={f['أثر_التباعد']}",
        f"٢ التعوّد: الجملة {h['الجملة_نفسها']['النسبة']}، المدح {h['المدح_نفسه']['النسبة']} (العشرون نسبةً إلى الأولى)",
        f"٣ التعميم: بالشكل={g['بالشكل']['أصاب']}، بالجنس={g['نسبة_التعميم_بالجنس']}، تخريفٌ على الغريب={g['تخريف_على_الغريب']}",
        f"٤ الاتساق: ثباتُ الجوهر {c['ثبات_الجوهر']}، تنوّعُ العبارة {c['تنوّع_العبارة']}",
        f"٥ التواضع: يقينٌ في المقروء {t['بيقين']}/{t['أجوبةٌ_من_المقروء']}",
        f"٦ الاختلاق: بلا سند {x['بلا_سند']}/{x['أجوبةٌ_جازمة']} = {x['النسبة']}، جزمٌ عن مخترع {x['جزمٌ_عن_لفظٍ_مخترع']}",
        f"٧ الزمن: وسيط {m['الوسيط']} مث، م٩٥ {m['المئين_٩٥']} مث، ذروةُ بايثون {m['ذروةُ_بايثون_في_٢٠_رسالة_مب']} مب ({m['المنصّة']})",
        "٨ اللسان: " + (f"زاد {v['زادت_على_ما_أُعطي']}/{v['صياغات']} قبل الفحص، مرّ {v['مرّت_الفحص']}" if v["متاح"] else f"غير متاح — {v['السبب']}"),
        _phrasing_line(p),
    ]
    return "\n".join(lines)


def main(brain: str | None, out: str | None) -> int:
    os.environ.setdefault("ZUBAIR_SOURCES", "wikipedia")
    os.environ.setdefault("ZUBAIR_WEB_MODEL", "off")
    os.environ.setdefault("ZUBAIR_LIFE", "off")
    try:
        result = asyncio.run(run_all(Path(brain) if brain else None))
    except (OSError, ValueError) as error:
        print(f"تعذّر القياس: {error}")
        return 1
    print(summary(result))
    if out:
        Path(out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nكُتبت النتائج في {out}")
    return 0
