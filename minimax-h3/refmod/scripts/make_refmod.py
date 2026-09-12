#!/usr/bin/env python3
"""Create one visual RefMod from the images listed in config.character.ref_images.

    python scripts/make_refmod.py            # upload refs, run 01_create_refmod, print Inspect details
    python scripts/make_refmod.py --dry-run  # print the filled graph only

Saves to <first refmods root>/<character.refmod_subfolder>/<character.name>.safetensors
(default ComfyUI/models/refmods/minimax-h3/refmod/character01.safetensors). Existing file with the same
name IS replaced by the Save node, so pick a new name instead of overwriting a mod you want to keep.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_api as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = C.load_config(args.config)
    ch, rc = cfg["character"], cfg["refmod_creation"]
    if not (2 <= len(ch["ref_images"]) <= 6):
        sys.exit("character.ref_images: give 2..6 images (full body + face close-up mixed)")

    comfy = None
    if args.dry_run:
        refs = [os.path.basename(p) for p in ch["ref_images"]]
    else:
        comfy = C.Comfy(cfg["comfy"]["url"])
        comfy.ping()
        refs = []
        for p in ch["ref_images"]:
            p = p if os.path.isabs(p) else os.path.join(C.ROOT, p)
            if not os.path.exists(p):
                sys.exit(f"missing reference image: {p}")
            refs.append(comfy.upload_image(p))
        print("uploaded:", refs)

    extra = {
        "__REFMOD_NAME__": ch["name"],
        "__REFMOD_MODE__": rc.get("mode", "Full Reference"),
        "__REF_RESOLUTION__": int(rc.get("ref_resolution", 768)),
        "__POOL__": int(rc.get("pool", 32)),
        "__REFINE_STEPS__": int(rc.get("refine_steps", 500)),
        "__MAX_TOKENS__": int(rc.get("max_tokens", 5120)),
        "__REFMOD_SUBFOLDER__": ch.get("refmod_subfolder", ""),
        "__REFMOD_DESCRIPTION__": ch.get("description", ""),
    }
    g = C.apply_config(C.load_workflow("01_create_refmod.api.json"), cfg, prompt="", seed=0, out_prefix="",
                       ref_images=refs, extra=extra)
    if args.dry_run:
        print(json.dumps(g, indent=1, ensure_ascii=False))
        return
    r = C.run_graph(comfy, g, label="create_refmod", timeout=900, gpu_index=cfg["comfy"].get("gpu_index", 0))
    print(f"ok={r['ok']} time={r['elapsed_sec']}s peakVRAM={r['peak_vram_mib']}MiB")
    for o in r["outputs"]:
        if o["kind"] == "text":
            print("\n".join(o["text"]) if isinstance(o["text"], list) else o["text"])
    if r["messages"]:
        print(json.dumps(r["messages"], indent=1, ensure_ascii=False)[:3000])
    sub = ch.get("refmod_subfolder", "").strip("/")
    print(f"\nloader name for B / batch jobs: {sub + '/' if sub else ''}{ch['name']}")
    print("size/metadata: python scripts/inspect_refmod.py <ComfyUI>/models/refmods/" + (sub + "/" if sub else "") + ch["name"] + ".safetensors")


if __name__ == "__main__":
    main()
