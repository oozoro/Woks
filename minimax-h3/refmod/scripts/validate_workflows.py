#!/usr/bin/env python3
"""Offline sanity check of workflows/*.api.json: link targets exist, node ids known, placeholders fillable.
    python scripts/validate_workflows.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_api as C  # noqa: E402

KNOWN = {  # class_type -> (source)
    "UNETLoader": "core", "CLIPLoader": "core", "VAELoader": "core", "LoadImage": "core", "RandomNoise": "core",
    "KSamplerSelect": "core", "BasicScheduler": "core", "BasicGuider": "core", "SamplerCustomAdvanced": "core",
    "VAEDecode": "core", "VAEDecodeAudio": "core", "CreateVideo": "core", "SaveVideo": "core", "PreviewAny": "core",
    "MiniMaxH3ReferenceToVideo": "core nodes_minimax_h3", "EmptyMiniMaxH3LatentAV": "core nodes_minimax_h3",
    "MiniMaxH3RefModsLoader": "ComfyUI-MiniMaxH3Mod", "MiniMaxH3RefModApply": "ComfyUI-MiniMaxH3Mod",
    "MiniMaxH3RefModTextEncode": "ComfyUI-MiniMaxH3Mod", "MiniMaxH3RefModExtract": "ComfyUI-MiniMaxH3Mod",
    "MiniMaxH3RefModSave": "ComfyUI-MiniMaxH3Mod", "MiniMaxH3RefModInspect": "ComfyUI-MiniMaxH3Mod",
}


def check(path):
    g = json.load(open(path, encoding="utf-8"))
    errs = []
    for nid, n in g.items():
        if n["class_type"] not in KNOWN:
            errs.append(f"{nid}: unknown class_type {n['class_type']}")
        for k, v in n["inputs"].items():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[1], int):
                if str(v[0]) not in g:
                    errs.append(f"{nid}.{k}: link to missing node {v[0]}")
    return g, errs


def main():
    cfg = json.load(open(os.path.join(C.ROOT, "config.example.json"), encoding="utf-8"))
    ok = True
    for fn in sorted(os.listdir(os.path.join(C.ROOT, "workflows"))):
        if not fn.endswith(".json"):
            continue
        path = os.path.join(C.ROOT, "workflows", fn)
        g, errs = check(path)
        # fill placeholders like the runners do
        try:
            extra = {"__REFMOD_NAME__": "x", "__REFMOD_MODE__": "Full Reference", "__REF_RESOLUTION__": 768, "__POOL__": 32,
                     "__REFINE_STEPS__": 500, "__MAX_TOKENS__": 5120, "__REFMOD_SUBFOLDER__": "s", "__REFMOD_DESCRIPTION__": "d"}
            filled = C.apply_config(g, cfg, prompt="p", seed=1, out_prefix="o", refmod="s/x", ref_images=["a.png", "b.png", "c.png"], extra=extra)
            for nid, n in filled.items():
                for k, v in n["inputs"].items():
                    if isinstance(v, list) and len(v) == 2 and str(v[0]) not in filled:
                        errs.append(f"after fill: {nid}.{k} dangling link {v[0]}")
        except Exception as e:  # noqa: BLE001
            errs.append(f"fill failed: {e}")
        status = "OK " if not errs else "NG "
        ok &= not errs
        print(f"{status}{fn}: {len(g)} nodes, {len(filled) if not errs else '?'} after fill")
        for e in errs:
            print("    -", e)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
