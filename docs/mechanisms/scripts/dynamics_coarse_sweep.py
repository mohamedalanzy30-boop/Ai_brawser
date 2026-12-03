import sys
import time

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Users\PC\zubair-wt-mechanisms")
from zubair.brain.dynamics import PARAMS, Dynamics, Params, Vitals  # noqa: E402

T0 = 1_780_000_000_000.0
OPT = Vitals(*PARAMS.optimum)


def make_run(rel: float):
    def _run(self, span_s, external):
        p = self.params
        dt = p.dt_ms / 1000.0
        done, fine = 0.0, 0
        steps = 0
        while span_s - done > 1e-9:
            if fine < p.max_fine_steps:
                step = dt
                fine += 1
            else:
                step = min(max(dt, rel * done), p.coarse_dt_s)
            step = min(step, span_s - done)
            self._step(step, external, timed=False)
            done += step
            steps += 1
        self.last_steps = steps
    return _run


def run(params: Params, minutes: float, rel: float | None) -> tuple[np.ndarray, float, int]:
    d = Dynamics(64, params)
    if rel is not None:
        d._run = make_run(rel).__get__(d)
    d.advance(T0)
    d.x[:] = 0.8
    d.sense(T0, {"heart_bpm": 110.0, "cortisol_ug": 25.0}, OPT)
    t = time.perf_counter()
    d.advance(T0 + minutes * 60_000)
    return d.x.copy(), (time.perf_counter() - t) * 1000, getattr(d, "last_steps", -1)


for minutes in (0.75, 1, 3, 10, 120):
    ref, _, _ = run(Params(max_fine_steps=10**8), minutes, None)
    row = [f"{minutes:>5}m"]
    for rel in (0.01, 0.02, 0.04, 0.08):
        x, ms, n = run(Params(), minutes, rel)
        row.append(f"r{rel:g}: err {float(np.max(np.abs(x - ref))):.3f} {n} steps {ms:.1f}ms")
    print(" | ".join(row))
