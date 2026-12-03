"""Resumable driver for zubair.lab.phase2 (both judges): each (variant, seed) result is cached to a file as soon as it finishes; a restart skips finished tasks.

Usage: python phase2_resumable_v2.py SEEDS CACHE_DIR OUT_JSON [--steps N] [--settings PATH] [--variants a,b,c] [--jobs J]
Produces the same report as `python -m zubair.lab.phase2` (same work(), same judge()/judge_v2() via report_of()). Development seeds only (>= 100) unless a registered run is intended.
"""
import argparse
import json
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from zubair.lab import phase2 as P
from zubair.lab.settings import PHASE2_PATH, load_phase2

# longest first so the pool stays busy
ORDER = ["plan", "raw", "nomem", "noexplore", "nohead", "norelief", "noprospect", "noadapt", "nocensor", "break", "frozen", "shoot", "spec", "onestep", "random"]  # الستةُ بعد nomem إزالاتُ النسخة ٤ (اختيارية عبر --variants)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("seeds")
    ap.add_argument("cache")
    ap.add_argument("out")
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--settings", default=str(PHASE2_PATH))
    ap.add_argument("--variants", default="plan,raw,nomem,break,frozen,shoot,spec,onestep,random", help="الافتراضيُّ = P.VARIANTS؛ أضف noexplore,nohead,norelief,noprospect,noadapt,nocensor للإزالات")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    seeds = tuple(int(x) for x in args.seeds.split(","))
    variants = tuple(v for v in ORDER if v in args.variants.split(","))
    cache = Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    p2 = load_phase2(Path(args.settings))
    tasks = [(v, s, args.steps, None, str(args.settings)) for v in variants for s in seeds]
    todo = [t for t in tasks if not (cache / f"{t[0]}-{t[1]}.json").exists()]
    print("todo", len(todo), "of", len(tasks), flush=True)
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(name, "1")
    if todo:
        with ProcessPoolExecutor(max_workers=args.jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = {pool.submit(P.work, t): t for t in todo}
            for fut in as_completed(futures):
                t = futures[fut]
                res = fut.result()
                (cache / f"{t[0]}-{t[1]}.json").write_text(json.dumps(res, ensure_ascii=False, default=P._plain), encoding="utf-8")
                print("done", t[0], t[1], flush=True)
    runs = {v: {s: json.loads((cache / f"{v}-{s}.json").read_text(encoding="utf-8")) for s in seeds} for v in variants}
    report = P.report_of(p2, seeds, variants, runs)
    for verdict in report["verdicts"]:
        print(f"{'✔' if verdict['passed'] else '✘'} {verdict['test']}  {verdict['detail']}")
    print("نجحت كلُّها (الحكم الأول)" if report["passed"] else "سقط بعضُها (الحكم الأول)")
    for verdict in report["verdicts_v2"]:
        print(f"{'✔' if verdict['passed'] else '✘'} {verdict['test']}  {verdict['detail']}")
    print("نجحت كلُّها (التعريفات الثانية)" if report["passed_v2"] else "سقط بعضُها (التعريفات الثانية)")
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=P._plain), encoding="utf-8")


if __name__ == "__main__":
    main()
