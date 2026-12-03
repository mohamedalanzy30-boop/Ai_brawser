"""Resumable version of zubair.lab.phase2.run_phase2: each (variant, seed) result is cached to a file as soon as it finishes; a restart skips finished tasks.
Produces the same report as `python -m zubair.lab.phase2` (same work(), same judge())."""
import json, sys, os, multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from zubair.lab import phase2 as P
from zubair.lab.settings import load_phase2, PHASE2_PATH

def main(seeds, cache_dir, out, jobs=4, settings_path=PHASE2_PATH):
    cache = Path(cache_dir); cache.mkdir(parents=True, exist_ok=True)
    p2 = load_phase2(Path(settings_path))
    variants = P.VARIANTS
    order = ["plan", "raw", "nomem", "break", "frozen", "shoot", "spec", "onestep", "random"]  # longest first
    tasks = [(v, s, None, None, str(settings_path)) for v in order for s in seeds]
    todo = [t for t in tasks if not (cache / f"{t[0]}-{t[1]}.json").exists()]
    print("todo", len(todo), "of", len(tasks), flush=True)
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(name, "1")
    with ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = {pool.submit(P.work, t): t for t in todo}
        for fut in futures:
            pass
        from concurrent.futures import as_completed
        for fut in as_completed(futures):
            t = futures[fut]; res = fut.result()
            (cache / f"{t[0]}-{t[1]}.json").write_text(json.dumps(res, ensure_ascii=False, default=P._plain), encoding="utf-8")
            print("done", t[0], t[1], flush=True)
    runs = {v: {} for v in variants}
    for v in variants:
        for s in seeds:
            runs[v][s] = json.loads((cache / f"{v}-{s}.json").read_text(encoding="utf-8"))
    verdicts = P.judge(runs, tuple(seeds))
    report = {
        "settings": p2.as_dict(), "seeds": list(seeds), "thresholds": P.THRESHOLDS,
        "verdicts": [asdict(v) for v in verdicts],
        "passed": all(v.passed for v in verdicts if not v.test.startswith(("spec:", "abl:"))),
        "runs": {v: [runs[v][s] for s in seeds if s in runs[v]] for v in variants},
    }
    for verdict in report["verdicts"]:
        print(f"{'✔' if verdict['passed'] else '✘'} {verdict['test']}  {verdict['detail']}")
    print("نجحت كلُّها" if report["passed"] else "سقط بعضُها — يُسجَّل كما هو")
    Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=P._plain), encoding="utf-8")

if __name__ == "__main__":
    seeds = [int(x) for x in sys.argv[1].split(",")]
    main(seeds, sys.argv[2], sys.argv[3])
