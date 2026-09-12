#!/usr/bin/env python3
"""Run the A (raw <Picture n>) vs B (RefMod) comparison, same seed / prompt / resolution.

    python scripts/run_compare.py                # A + B
    python scripts/run_compare.py --only B       # one leg
    python scripts/run_compare.py --with-b2      # also B2 (RefMod Text Encode, experimental)
    python scripts/run_compare.py --with-singularity   # also C (needs models.singularity_dit downloaded)
    python scripts/run_compare.py --dry-run      # only build graphs, print them, no server needed

Results append to results/compare_results.json, then results/compare.html is rebuilt.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_api as C  # noqa: E402
import make_compare_html  # noqa: E402

RESULTS = os.path.join(C.ROOT, "results", "compare_results.json")


def refmod_name(cfg):
    sub = cfg["character"].get("refmod_subfolder", "").strip("/")
    return f"{sub}/{cfg['character']['name']}" if sub else cfg["character"]["name"]


def build(cfg, leg, ref_images):
    gen = cfg["generation"]
    seed = gen["seed"]
    name = cfg["character"]["name"]
    prefix = f"minimax-h3/refmod/compare/{name}_{leg}_seed{seed}"
    if leg == "A":
        return C.apply_config(C.load_workflow("A_raw_reference.api.json"), cfg, prompt=cfg["prompts"]["A"],
                              seed=seed, out_prefix=prefix, ref_images=ref_images)
    if leg == "B":
        return C.apply_config(C.load_workflow("B_refmod_apply.api.json"), cfg, prompt=cfg["prompts"]["B"],
                              seed=seed, out_prefix=prefix, refmod=refmod_name(cfg))
    if leg == "B2":
        return C.apply_config(C.load_workflow("B2_refmod_textencode.api.json"), cfg, prompt=cfg["prompts"]["B2"],
                              seed=seed, out_prefix=prefix, refmod=refmod_name(cfg))
    if leg == "C":
        return C.apply_config(C.load_workflow("C_singularity.api.json"), cfg, prompt=cfg["prompts"]["B"],
                              seed=seed, out_prefix=prefix, refmod=refmod_name(cfg), dit=cfg["models"]["singularity_dit"])
    raise ValueError(leg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--only", choices=["A", "B", "B2", "C"])
    ap.add_argument("--with-b2", action="store_true")
    ap.add_argument("--with-singularity", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = C.load_config(args.config)

    legs = [args.only] if args.only else ["A", "B"] + (["B2"] if args.with_b2 else []) + (["C"] if args.with_singularity else [])
    if "C" in legs and "REPLACE_WITH" in cfg["models"]["singularity_dit"]:
        sys.exit("models.singularity_dit is not set in config.json (Singularity not downloaded yet?)")

    ref_images = []
    comfy = None
    if not args.dry_run:
        comfy = C.Comfy(cfg["comfy"]["url"])
        comfy.ping()
        if "A" in legs:
            for p in cfg["character"]["ref_images"]:
                p = p if os.path.isabs(p) else os.path.join(C.ROOT, p)
                ref_images.append(comfy.upload_image(p))
            print("uploaded refs:", ref_images)
    else:
        ref_images = [os.path.basename(p) for p in cfg["character"]["ref_images"]]

    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    results = []
    for leg in legs:
        g = build(cfg, leg, ref_images)
        if args.dry_run:
            print(f"--- {leg}: {len(g)} nodes ---")
            print(json.dumps(g, indent=1, ensure_ascii=False)[:1500], "...")
            continue
        print(f"[{leg}] queueing ...")
        r = C.run_graph(comfy, g, label=leg, timeout=cfg["generation"]["timeout_sec"], gpu_index=cfg["comfy"].get("gpu_index", 0))
        r.update({"run_id": run_id, "seed": cfg["generation"]["seed"], "model": cfg["models"]["singularity_dit"] if leg == "C" else cfg["models"]["dit"],
                  "prompt": cfg["prompts"].get(leg, cfg["prompts"]["B"]), "refmod": None if leg == "A" else refmod_name(cfg),
                  "resolution": f"{cfg['generation']['width']}x{cfg['generation']['height']}", "length": cfg["generation"]["length"],
                  "time": dt.datetime.now().isoformat(timespec="seconds")})
        vids = [o for o in r["outputs"] if o["kind"] in ("videos", "gifs")]
        r["video_paths"] = [C.output_path(cfg, v) for v in vids]
        # copy next to the HTML so the page works offline
        local_dir = os.path.join(C.ROOT, "results", "media")
        os.makedirs(local_dir, exist_ok=True)
        r["local_videos"] = []
        for p in r["video_paths"]:
            if os.path.exists(p):
                dst = os.path.join(local_dir, f"{run_id}_{leg}_{os.path.basename(p)}")
                shutil.copy2(p, dst)
                r["local_videos"].append(os.path.relpath(dst, os.path.join(C.ROOT, "results")).replace("\\", "/"))
        print(f"[{leg}] ok={r['ok']} time={r['elapsed_sec']}s peakVRAM={r['peak_vram_mib']}MiB out={r['video_paths']}")
        if r["messages"]:
            print(json.dumps(r["messages"], indent=1, ensure_ascii=False)[:2000])
        results.append(r)

    if args.dry_run:
        return
    prev = []
    if os.path.exists(RESULTS):
        with open(RESULTS, encoding="utf-8") as f:
            prev = json.load(f)
    with open(RESULTS, "w", encoding="utf-8") as f:
        json.dump(prev + results, f, indent=2, ensure_ascii=False)
    html = make_compare_html.build(RESULTS)
    print("results:", RESULTS)
    print("html:", html)
    print("\nSUMMARY  " + "  |  ".join(f"{r['label']}: {r['elapsed_sec']}s / {r['peak_vram_mib']} MiB" for r in results))


if __name__ == "__main__":
    main()
