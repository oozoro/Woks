#!/usr/bin/env python3
"""Nightly-style batch: one RefMod-driven workflow JSON, many (refmod, prompt, seed) jobs.

    python scripts/batch_run.py                     # runs batch/jobs.json inside batch.allowed_hours
    python scripts/batch_run.py --jobs my_jobs.json --force   # ignore the time window (you are at the machine)
    python scripts/batch_run.py --dry-run           # print filled graphs only, no server needed

Each job: {"name": str, "refmod": "<loader dropdown name>", "prompt": str, "seed": int, "steps"?: int}
Only RefMod name / prompt / seed change between jobs; model, resolution and length come from config.json.
Results append to results/batch_results.json. A failing job does not stop the batch.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_api as C  # noqa: E402

TEMPLATE = "batch_refmod.api.json"


def in_window(cfg):
    lo, hi = cfg["batch"].get("allowed_hours", [0, 24])
    return lo <= dt.datetime.now().hour < hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--jobs")
    ap.add_argument("--force", action="store_true", help="ignore batch.allowed_hours")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = C.load_config(args.config)
    jobs_path = args.jobs or cfg["batch"]["jobs_file"]
    jobs_path = jobs_path if os.path.isabs(jobs_path) else os.path.join(C.ROOT, jobs_path)
    if not os.path.exists(jobs_path):
        sys.exit(f"jobs file not found: {jobs_path} (copy batch/jobs.example.json -> batch/jobs.json)")
    with open(jobs_path, encoding="utf-8") as f:
        jobs = json.load(f)
    if not args.force and not args.dry_run and not in_window(cfg):
        sys.exit(f"outside batch.allowed_hours {cfg['batch']['allowed_hours']} (local hour {dt.datetime.now().hour}); "
                 "use --force only if the machine stays on")

    template = C.load_workflow(TEMPLATE)
    comfy = None if args.dry_run else C.Comfy(cfg["comfy"]["url"])
    if comfy:
        comfy.ping()
    results_path = os.path.join(C.ROOT, "results", "batch_results.json")
    prev = json.load(open(results_path, encoding="utf-8")) if os.path.exists(results_path) else []
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")

    for i, job in enumerate(jobs, 1):
        name = job.get("name") or f"job{i:03d}"
        seed = int(job.get("seed", cfg["generation"]["seed"]))
        prefix = f"{cfg['batch']['out_prefix']}/{run_id}/{name}_seed{seed}"
        extra = {"__STEPS__": int(job["steps"])} if "steps" in job else None
        g = C.apply_config(template, cfg, prompt=job["prompt"], seed=seed, out_prefix=prefix, refmod=job["refmod"], extra=extra)
        if args.dry_run:
            print(f"--- {name}: refmod={job['refmod']} seed={seed} prefix={prefix} nodes={len(g)}")
            continue
        if not args.force and not in_window(cfg):
            print(f"window closed before {name}; stopping batch")
            break
        print(f"[{i}/{len(jobs)}] {name} refmod={job['refmod']} seed={seed}")
        t0 = time.time()
        try:
            r = C.run_graph(comfy, g, label=name, timeout=cfg["generation"]["timeout_sec"], gpu_index=cfg["comfy"].get("gpu_index", 0))
        except Exception as e:  # keep the batch going
            r = {"label": name, "ok": False, "status": "exception", "error": str(e),
                 "elapsed_sec": round(time.time() - t0, 1), "outputs": []}
        r.update({"run_id": run_id, "job": job, "time": dt.datetime.now().isoformat(timespec="seconds"),
                  "video_paths": [C.output_path(cfg, o) for o in r.get("outputs", []) if o["kind"] in ("videos", "gifs")]})
        print(f"    ok={r['ok']} {r.get('elapsed_sec')}s peakVRAM={r.get('peak_vram_mib')}MiB {r['video_paths']}")
        prev.append(r)
        with open(results_path, "w", encoding="utf-8") as f:
            json.dump(prev, f, indent=2, ensure_ascii=False)
    if not args.dry_run:
        print("results:", results_path)


if __name__ == "__main__":
    main()
