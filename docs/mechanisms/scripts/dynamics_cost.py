"""كلفةُ الديناميكا في السمع: الرسالةُ نفسُها بفاصلٍ معلوم، بالديناميكا وبلاها بالتناوب في العملية نفسها."""
import asyncio
import os
import statistics
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Users\PC\zubair-wt-mechanisms")
os.environ["ZUBAIR_SOURCES"] = "wikipedia"
os.environ["ZUBAIR_LIFE"] = "off"

from zubair.brain.brain import Zubair  # noqa: E402
from zubair.brain.core.persist import MemoryStorage  # noqa: E402
from zubair.brain.dynamics import Dynamics  # noqa: E402

REAL_SENSE, REAL_STIM = Zubair._sense_dynamics, Dynamics.stimulate
LINES = ["القطة حيوان", "شو القطة؟", "الفيل كبير", "كيف الفيل؟", "أحسنت", "شو الزقفوط؟"]
T0 = 1_780_000_000_000.0


async def run(on: bool, gap_ms: float) -> list[float]:
    Zubair._sense_dynamics = REAL_SENSE if on else (lambda self, moment: None)
    Dynamics.stimulate = REAL_STIM if on else (lambda self, now, meaning: None)
    z = await Zubair.create(storage=MemoryStorage(), seed=0x77, fresh=True, heritage=True)
    times = []
    for i in range(48):
        t = time.perf_counter()
        await z.hear(LINES[i % len(LINES)], T0 + i * gap_ms)
        times.append((time.perf_counter() - t) * 1000)
    if on:
        r = z.dynamics.reading()
        print(f"   steps {r.steps}, step mean {r.step_ms_mean * 1000:.1f} µs, max {r.step_ms_max * 1000:.0f} µs")
    return times[6:]


async def main() -> None:
    for gap in (3_000.0, 45_000.0, 600_000.0):
        rows = {True: [], False: []}
        for _ in range(3):
            for on in (False, True):
                rows[on].append(statistics.median(await run(on, gap)))
        print(f"gap {gap / 1000:g}s: off {statistics.median(rows[False]):.2f} ms, on {statistics.median(rows[True]):.2f} ms")


asyncio.run(main())
