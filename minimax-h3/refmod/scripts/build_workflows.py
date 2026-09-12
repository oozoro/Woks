#!/usr/bin/env python3
"""Generate the ComfyUI API-format workflow JSONs used by this folder.

Re-run this after upgrading ComfyUI or ComfyUI-MiniMaxH3Mod if node inputs changed:
    python scripts/build_workflows.py

Node ids and input names verified against:
  - ComfyUI comfy_extras/nodes_minimax_h3.py (MiniMaxH3ReferenceToVideo, EmptyMiniMaxH3LatentAV)
  - Comfy-Org/workflow_templates video_minimax_h3_r2v.json (sampler chain, model filenames)
  - ComfyUI-MiniMaxH3Mod v0.2.5 nodes.py / prompt.py (MiniMaxH3RefMod* nodes)
Autogrow inputs are addressed with dotted keys in API prompts: "ref_images.ref_image_0".
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "workflows")

# Placeholders replaced at run time by scripts/comfy_api.py (apply_config).
P = {
    "dit": "__DIT_MODEL__",
    "clip": "__CLIP_MODEL__",
    "vae": "__VIDEO_VAE__",
    "avae": "__AUDIO_VAE__",
    "prompt": "__PROMPT__",
    "seed": "__SEED__",          # replaced by int
    "steps": "__STEPS__",        # replaced by int
    "width": "__WIDTH__",        # int
    "height": "__HEIGHT__",      # int
    "length": "__LENGTH__",      # int
    "refmod": "__REFMOD__",      # loader dropdown name, e.g. minimax-h3/refmod/character01
    "prefix": "__OUT_PREFIX__",  # SaveVideo filename_prefix
    "scheduler": "__SCHEDULER__",
    "sampler": "__SAMPLER__",
}
MAX_REF_IMAGES = 6   # slots reserved in A / Create; unused slots are deleted at run time


def node(class_type, title, **inputs):
    return {"class_type": class_type, "_meta": {"title": title}, "inputs": inputs}


def loaders(g):
    g["1"] = node("UNETLoader", "Load Diffusion Model (H3 ref2va)", unet_name=P["dit"], weight_dtype="default")
    g["2"] = node("CLIPLoader", "Load CLIP (Qwen3-VL minimax)", clip_name=P["clip"], type="minimax", device="default")
    g["3"] = node("VAELoader", "Load Video VAE", vae_name=P["vae"])
    g["4"] = node("VAELoader", "Load Audio VAE", vae_name=P["avae"])


def sampler_and_output(g, model_ref, cond_ref, latent_ref):
    g["20"] = node("RandomNoise", "Noise (fixed seed)", noise_seed=P["seed"])
    g["21"] = node("KSamplerSelect", "Sampler", sampler_name=P["sampler"])
    g["22"] = node("BasicScheduler", "Scheduler", model=model_ref, scheduler=P["scheduler"], steps=P["steps"], denoise=1.0)
    g["23"] = node("BasicGuider", "Guider", model=model_ref, conditioning=cond_ref)
    g["24"] = node("SamplerCustomAdvanced", "Sample (video+audio latent)",
                   noise=["20", 0], guider=["23", 0], sampler=["21", 0], sigmas=["22", 0], latent_image=latent_ref)
    g["25"] = node("VAEDecode", "Decode video", samples=["24", 0], vae=["3", 0])
    g["26"] = node("VAEDecodeAudio", "Decode audio", samples=["24", 0], vae=["4", 0])
    g["27"] = node("CreateVideo", "Mux 24fps", images=["25", 0], fps=24.0, audio=["26", 0])
    save = node("SaveVideo", "Save MP4", video=["27", 0], filename_prefix=P["prefix"], format="auto")
    save["inputs"]["format.codec"] = "auto"   # DynamicCombo sub-key; auto/auto = MP4 + H.264 (template default)
    g["28"] = save


def ref_image_nodes(g, first_id=10):
    """LoadImage slots 10..15; values replaced by real filenames, unused ones deleted."""
    ids = []
    for i in range(MAX_REF_IMAGES):
        nid = str(first_id + i)
        g[nid] = node("LoadImage", f"Ref image {i+1}", image=f"__REF_IMAGE_{i}__", upload="image")
        ids.append(nid)
    return ids


def wf_a_raw_reference():
    """A: native <Picture n> path. Reference images go straight into MiniMaxH3ReferenceToVideo."""
    g = {}
    loaders(g)
    ids = ref_image_nodes(g)
    r2v = node("MiniMaxH3ReferenceToVideo", "H3 Reference to Video (raw refs)",
               clip=["2", 0], vae=["3", 0], audio_vae=["4", 0], prompt=P["prompt"],
               width=P["width"], height=P["height"], length=P["length"], ref_image_size="match")
    for i, nid in enumerate(ids):
        r2v["inputs"][f"ref_images.ref_image_{i}"] = [nid, 0]
    g["30"] = r2v
    sampler_and_output(g, ["1", 0], ["30", 0], ["30", 1])
    return g


def wf_b_refmod_apply():
    """B: RefMod via Apply H3 RefMod appended to native conditioning (author's baseline path)."""
    g = {}
    loaders(g)
    g["30"] = node("MiniMaxH3ReferenceToVideo", "H3 Reference to Video (prompt only)",
                   clip=["2", 0], vae=["3", 0], audio_vae=["4", 0], prompt=P["prompt"],
                   width=P["width"], height=P["height"], length=P["length"], ref_image_size="match")
    load = node("MiniMaxH3RefModsLoader", "Load H3 RefMods", show_info=True, max_total_tokens=0)
    for i in range(1, 9):
        load["inputs"][f"mod_{i}"] = P["refmod"] if i == 1 else "(none)"
        load["inputs"][f"strength_{i}"] = 1.0
        load["inputs"][f"copies_{i}"] = 1
    g["31"] = load
    g["32"] = node("MiniMaxH3RefModApply", "Apply H3 RefMod", conditioning=["30", 0], mods=["31", 0],
                   override=False, retention=1.0, curve_direction="constant", scramble_seed=-1,
                   curve_shape="linear", curve_value=1.0, graph_preset="(none)",
                   scramble_mode="shuffle", scramble_keep=1, max_total_tokens=0, save_preset_as="")
    sampler_and_output(g, ["1", 0], ["32", 0], ["30", 1])
    return g


def wf_b2_refmod_textencode():
    """B2 (optional): experimental H3 RefMod Text Encode. The RefMod is presented to the text encoder
    and gets a numbered <Picture n> label (reported on the reference_map output)."""
    g = {}
    loaders(g)
    load = node("MiniMaxH3RefModsLoader", "Load H3 RefMods", show_info=True, max_total_tokens=0)
    for i in range(1, 9):
        load["inputs"][f"mod_{i}"] = P["refmod"] if i == 1 else "(none)"
        load["inputs"][f"strength_{i}"] = 1.0
        load["inputs"][f"copies_{i}"] = 1
    g["31"] = load
    g["33"] = node("MiniMaxH3RefModTextEncode", "H3 RefMod Text Encode", clip=["2", 0], mods=["31", 0],
                   prompt=P["prompt"], reference_fps=24.0, max_total_tokens=0, vae=["3", 0])
    g["34"] = node("EmptyMiniMaxH3LatentAV", "Empty H3 AV Latent", width=P["width"], height=P["height"], length=P["length"])
    g["35"] = node("PreviewAny", "reference_map", source=["33", 1])
    sampler_and_output(g, ["1", 0], ["33", 0], ["34", 0])
    return g


def wf_create_refmod():
    """Create one visual RefMod from up to 6 still images, save under models/refmods/<subfolder>/."""
    g = {}
    g["3"] = node("VAELoader", "Load Video VAE", vae_name=P["vae"])
    ids = ref_image_nodes(g)
    create = node("MiniMaxH3RefModExtract", "Create H3 RefMod",
                  name="__REFMOD_NAME__", mode="__REFMOD_MODE__", concept_type="character",
                  background_retention=0.0, vae=["3", 0],
                  ref_resolution="__REF_RESOLUTION__", pool_h="__POOL__", pool_w="__POOL__",
                  latent_frames=16, identity="__REFINE_STEPS__", merge=False, motion_only=False,
                  multiplier=1, max_tokens="__MAX_TOKENS__", extraction_preset="manual",
                  subfolder="__REFMOD_SUBFOLDER__", description="__REFMOD_DESCRIPTION__",
                  save=False, budget_policy="error")
    for i, nid in enumerate(ids):
        create["inputs"][f"refs_image.ref_image_{i}"] = [nid, 0]
    g["40"] = create
    g["41"] = node("MiniMaxH3RefModSave", "Save H3 RefMods", mods=["40", 0], filename_prefix="", subfolder="__REFMOD_SUBFOLDER__")
    g["42"] = node("MiniMaxH3RefModInspect", "Inspect H3 RefMod", mods=["41", 0], index=0, preview="off", strength=0.5)
    g["43"] = node("PreviewAny", "RefMod details", source=["42", 0])
    return g


def main():
    os.makedirs(OUT, exist_ok=True)
    files = {
        "01_create_refmod.api.json": wf_create_refmod(),
        "A_raw_reference.api.json": wf_a_raw_reference(),
        "B_refmod_apply.api.json": wf_b_refmod_apply(),
        "B2_refmod_textencode.api.json": wf_b2_refmod_textencode(),
        # C (Singularity) and the batch template are B with a different model / RefMod; same graph.
        "C_singularity.api.json": wf_b_refmod_apply(),
        "batch_refmod.api.json": wf_b_refmod_apply(),
    }
    for name, g in files.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            json.dump(g, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print("wrote", name, len(g), "nodes")


if __name__ == "__main__":
    main()
