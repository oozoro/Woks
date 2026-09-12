#!/usr/bin/env python3
"""Report size, latent shape, token count and metadata of RefMod .safetensors files (stdlib only).

    python scripts/inspect_refmod.py C:/ComfyUI/models/refmods/minimax-h3/refmod/character01.safetensors
    python scripts/inspect_refmod.py C:/ComfyUI/models/refmods/minimax-h3/refmod      # whole folder
"""
import json
import os
import struct
import sys


def inspect(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        header = json.loads(f.read(n))
    meta = header.get("__metadata__", {})
    rm = meta.get("refmod_meta")
    if isinstance(rm, str):
        try:
            rm = json.loads(rm)
        except json.JSONDecodeError:
            pass
    tensors = {k: v for k, v in header.items() if k != "__metadata__"}
    print(f"== {path}")
    print(f"   size      : {size/1024/1024:.2f} MB ({size:,} bytes)")
    for k, v in tensors.items():
        shape = v.get("shape")
        tok = None
        if shape and len(shape) == 5:  # visual [1,24,T,H,W] -> T*(H/2)*(W/2)
            tok = shape[2] * (shape[3] // 2) * (shape[4] // 2)
        elif shape and len(shape) == 4:  # audio [1,32,2,T] -> 2*T
            tok = 2 * shape[3]
        print(f"   tensor    : {k} dtype={v.get('dtype')} shape={shape} tokens={tok}")
    if isinstance(rm, dict):
        for key in ("name", "kind", "mode", "source", "source_shape", "pool", "latent_t", "latent_h", "latent_w",
                    "optimize_steps", "ref_resolution", "tags", "concept_type", "description", "_format_version"):
            if key in rm:
                print(f"   {key:<10}: {rm[key]}")
        rest = {k: v for k, v in rm.items() if k not in ("name", "kind", "mode", "source", "source_shape", "pool", "latent_t",
                                                          "latent_h", "latent_w", "optimize_steps", "ref_resolution", "tags",
                                                          "concept_type", "description", "_format_version")}
        if rest:
            print(f"   other     : {json.dumps(rest, ensure_ascii=False)[:400]}")
    else:
        print(f"   metadata  : {json.dumps(meta, ensure_ascii=False)[:400] or '(none — not a RefMod?)'}")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for arg in sys.argv[1:]:
        if os.path.isdir(arg):
            for root, _, files in os.walk(arg):
                for fn in sorted(files):
                    if fn.endswith(".safetensors"):
                        inspect(os.path.join(root, fn))
        else:
            inspect(arg)


if __name__ == "__main__":
    main()
