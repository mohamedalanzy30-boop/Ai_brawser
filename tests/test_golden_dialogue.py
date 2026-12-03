"""————— الحوارُ المرجعي: ما يقوله زبيرُ خاماً في حوارٍ ثابت، محفوظاً حرفاً —————

أُضيف 2026-10-13 قبل دفعة تنظيف الدماغ (حذفُ ما لا ينفع، ونقلُ مصدر المشاعر والحاجات إلى الإرادة): الامتحانُ
والجبهة أعميان عن أغلب ما تمسّه الدفعة — جسدٌ ساكنٌ يُرسل أصفاراً، والمشاعرُ لا تبلغ بنودهما — فهذا هو الحَكَم
على «لم يتغيّر سلوكه». حوارٌ واحد يمرّ بما يجب ألّا ينكسر: تحية، ودرس، واستدعاء، ومدح، وتصحيح، ونوم، واستدعاءٌ
بعده، ومن علّمه، وجهلٌ يُقَرّ به، وحقيقةٌ موروثة، ومراجعةُ الدبقيّات كاملةً، و«كيف حالك؟».

- **الناتجُ الخام**: نصُّ `hear` نفسُه — قبل لسانه (`voice`) وقبل الإملاء (`orthography`)، فهما طبقتا عرض.
- **كما يمرّ كلامُ الأب في التطبيق**: `judge_from_reply` أولاً، ثم `hear` إن لم يكن حكماً.
- **ساعةٌ مجمَّدة**: `time.time` تتبع ساعةَ الحوار، فلا يتعلّق شيءٌ بيوم التشغيل (المزاجُ والجسدُ والدبقيّات تقرأ الساعة).

وإن تغيّر شيءٌ بقصد فالمرجعُ يُكتب من جديد بـ`ZUBAIR_GOLDEN=write` — بعد أن يُقرأ الفرقُ ويُقال لصاحب المشروع.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.text import normalize_arabic

SEEDS = (0x7, 0xABC123, 0x1379)
CLOCK_START = 1_700_000_000_000.0
STEP_MS = 45_000.0
GOLDEN = Path(__file__).parent / "fixtures" / "golden_dialogue.json"

#: الحوار: سطرٌ يقوله الأب، أو فعلٌ بين قوسين يُجرى على الدماغ نفسه
DIALOGUE: tuple[str, ...] = (
    "مرحبا",
    "الخبنتر نبات",
    "شو الخبنتر؟",
    "احسنت",
    "المرنجل سيارة",
    "شو المرنجل؟",
    "لا، المرنجل آلة",
    "شو المرنجل؟",
    "شو القطة؟",
    "شو الكرفنطس؟",
    "[نوم]",
    "شو الخبنتر؟",
    "مين علّمك الخبنتر؟",
    "[مراجعة]",
    "كيف حالك؟",
    "كيفك؟",
)

#: ما يُسجَّل من الحقائق بعد الحوار: هل بقي ما علّمه، وبلسان من
SUBJECTS = ("الخبنتر", "المرنجل", "القطة")


class _Clock:
    def __init__(self) -> None:
        self.now = CLOCK_START

    def tick(self) -> float:
        self.now += STEP_MS
        return self.now


async def _converse(seed: int, clock: _Clock) -> dict[str, Any]:
    z: Zubair = await newborn(seed, heritage=True)
    turns: list[dict[str, Any]] = []
    for line in DIALOGUE:
        at = clock.tick()
        if line == "[نوم]":
            slept = await z.sleep()
            turns.append({"do": line, "consolidated": slept.consolidated})
            continue
        if line == "[مراجعة]":
            report = await z.review_self(clean=True, exam=True)
            exam = report.exam.scores() if report.exam is not None else None
            turns.append(
                {
                    "do": line,
                    "found": report.found,
                    "fixed": report.fixed,
                    "rolled_back": report.rolled_back,
                    "decline": report.decline,
                    "exam": exam,
                }
            )
            continue
        judged = await z.judge_from_reply(line)
        if judged is not None:
            turns.append({"father": line, "verdict": judged[0]})
            continue
        out = await z.hear(line, at)
        turns.append(
            {
                "father": line,
                "said": out.text,
                "strategy": out.strategy,
                "kind": out.kind,
                "rank": out.rank,
                "confidence": round(float(out.confidence), 2),
            }
        )
    facts: dict[str, Any] = {}
    for subject in SUBJECTS:
        fact = z.parietal.lookup(subject)
        facts[subject] = (
            None
            if fact is None
            else {"object": fact.object, "taught_by": fact.taught_by, "confidence": round(fact.confidence, 2)}
        )
    return {"turns": turns, "facts": facts}


def _describe(seed: str, want: dict[str, Any], got: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for i, (w, g) in enumerate(zip(want["turns"], got["turns"], strict=False)):
        if w != g:
            lines.append(f"بذرة {seed} دور {i + 1}:\n  كان: {w}\n  صار: {g}")
    if len(want["turns"]) != len(got["turns"]):
        lines.append(f"بذرة {seed}: عددُ الأدوار {len(want['turns'])} ← {len(got['turns'])}")
    if want["facts"] != got["facts"]:
        lines.append(f"بذرة {seed} الحقائق:\n  كانت: {want['facts']}\n  صارت: {got['facts']}")
    return lines


async def test_الحوارُ_المرجعيُّ_كما_حُفظ(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _Clock()
    monkeypatch.setattr(time, "time", lambda: clock.now / 1000)
    got = {hex(seed): await _converse(seed, clock) for seed in SEEDS}

    if os.environ.get("ZUBAIR_GOLDEN") == "write":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        pytest.skip("كُتب المرجعُ من جديد — اقرأ الفرقَ في git قبل أن تلتزمه")

    assert GOLDEN.exists(), "لا مرجع: شغّله مرّةً بـZUBAIR_GOLDEN=write"
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    diffs: list[str] = []
    for seed in want:
        diffs += _describe(seed, want[seed], got[seed])
    assert not diffs, "تغيّر الحوارُ المرجعي:\n" + "\n".join(diffs)


async def test_الحوارُ_المرجعيُّ_يمرّ_بما_يجب_ألّا_ينكسر(monkeypatch: pytest.MonkeyPatch) -> None:
    """والمرجعُ نفسُه لا يُقبَل أعمى: يُحيّي، ويستدعي ما عُلِّم بعد النوم، ويقرّ بجهل الكلمة المختلَقة، وتجري المراجعة."""
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    for seed, run in want.items():
        said = {t["father"]: t for t in run["turns"] if "said" in t}
        assert said["مرحبا"]["strategy"] == "GREET_BACK", (seed, said["مرحبا"])
        recalls = [t for t in run["turns"] if t.get("father") == "شو الخبنتر؟"]
        assert len(recalls) == 2 and all("نبات" in normalize_arabic(t["said"]) for t in recalls), (seed, recalls)
        unknown = said["شو الكرفنطس؟"]
        assert unknown["kind"] != "answer", (seed, unknown)
        review = next(t for t in run["turns"] if t.get("do") == "[مراجعة]")
        assert review["exam"] is not None and not review["rolled_back"], (seed, review)
        assert run["facts"]["الخبنتر"] is not None and run["facts"]["الخبنتر"]["object"] == "نبات", (seed, run["facts"])
