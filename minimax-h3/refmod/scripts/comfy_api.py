#!/usr/bin/env python3
"""Minimal ComfyUI HTTP client + GPU peak-VRAM sampler. Standard library only.

Used by run_compare.py / batch_run.py / make_refmod.py. Not a CLI by itself.
"""
import copy
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))


# ---------------------------------------------------------------- config ----
def load_config(path=None):
    path = path or os.environ.get("REFMOD_CONFIG") or os.path.join(ROOT, "config.json")
    if not os.path.exists(path):
        raise SystemExit(f"config not found: {path}\n  copy config.example.json -> config.json and edit model names / paths")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["_path"] = path
    return cfg


def load_workflow(name):
    with open(os.path.join(ROOT, "workflows", name), encoding="utf-8") as f:
        return json.load(f)


def _replace(obj, mapping):
    """Recursively replace placeholder strings. A value that is exactly a placeholder
    is replaced by the mapped value (keeps ints); placeholders inside longer strings are
    substituted textually."""
    if isinstance(obj, dict):
        return {k: _replace(v, mapping) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_replace(v, mapping) for v in obj]
    if isinstance(obj, str):
        if obj in mapping:
            return mapping[obj]
        for k, v in mapping.items():
            if k in obj:
                obj = obj.replace(k, str(v))
        return obj
    return obj


def apply_config(graph, cfg, *, prompt, seed, out_prefix, refmod=None, dit=None, ref_images=None, extra=None):
    """Fill placeholders of a generated workflow. ref_images: list of ComfyUI input/ filenames."""
    m = cfg["models"]
    gen = cfg["generation"]
    mapping = {
        "__DIT_MODEL__": dit or m["dit"],
        "__CLIP_MODEL__": m["clip"],
        "__VIDEO_VAE__": m["video_vae"],
        "__AUDIO_VAE__": m["audio_vae"],
        "__PROMPT__": prompt,
        "__SEED__": int(seed),
        "__STEPS__": int(gen["steps"]),
        "__WIDTH__": int(gen["width"]),
        "__HEIGHT__": int(gen["height"]),
        "__LENGTH__": int(gen["length"]),
        "__SAMPLER__": gen.get("sampler", "res_multistep"),
        "__SCHEDULER__": gen.get("scheduler", "simple"),
        "__OUT_PREFIX__": out_prefix,
        "__REFMOD__": refmod or "(none)",
    }
    if extra:
        mapping.update(extra)
    g = copy.deepcopy(graph)
    # reference image slots: fill the ones we have, drop the rest (and their links)
    ref_images = list(ref_images or [])
    drop_keys = []
    for nid, n in list(g.items()):
        for k, v in list(n["inputs"].items()):
            if isinstance(v, str) and v.startswith("__REF_IMAGE_"):
                idx = int(v[len("__REF_IMAGE_"):-2])
                if idx < len(ref_images):
                    n["inputs"][k] = ref_images[idx]
                else:
                    drop_keys.append(nid)
    for nid in drop_keys:
        g.pop(nid, None)
    for n in g.values():
        for k in [k for k, v in n["inputs"].items()
                  if isinstance(v, list) and len(v) == 2 and str(v[0]) in drop_keys]:
            del n["inputs"][k]
    g = _replace(g, mapping)
    leftover = sorted({v for n in g.values() for v in n["inputs"].values()
                       if isinstance(v, str) and v.startswith("__") and v.endswith("__")})
    if leftover:
        raise ValueError(f"unfilled placeholders: {leftover}")
    return g


# ------------------------------------------------------------------ http ----
class Comfy:
    def __init__(self, base_url):
        self.base = base_url.rstrip("/")
        self.client_id = str(uuid.uuid4())

    def _json(self, path, data=None, method=None):
        url = self.base + path
        body = None
        headers = {}
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
        return json.loads(raw) if raw else {}

    def ping(self):
        return self._json("/system_stats")

    def object_info(self, class_type):
        try:
            return self._json(f"/object_info/{urllib.parse.quote(class_type)}").get(class_type)
        except urllib.error.HTTPError:
            return None

    def check_nodes(self, graph):
        """Return list of class_types missing on the server."""
        missing = []
        for ct in sorted({n["class_type"] for n in graph.values()}):
            if self.object_info(ct) is None:
                missing.append(ct)
        return missing

    def upload_image(self, path, subfolder="minimax-h3_refmod", overwrite=True):
        boundary = "----refmod" + uuid.uuid4().hex
        name = os.path.basename(path)
        with open(path, "rb") as f:
            data = f.read()
        parts = []
        def field(k, v):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        field("subfolder", subfolder)
        field("overwrite", "true" if overwrite else "false")
        field("type", "input")
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
                      f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(self.base + "/upload/image", data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            info = json.loads(r.read())
        sub = info.get("subfolder") or ""
        return f"{sub}/{info['name']}" if sub else info["name"]

    def queue(self, graph):
        res = self._json("/prompt", {"prompt": graph, "client_id": self.client_id})
        if "error" in res:
            raise RuntimeError(json.dumps(res, indent=2, ensure_ascii=False))
        return res["prompt_id"]

    def wait(self, prompt_id, poll=3.0, timeout=3600):
        t0 = time.time()
        while time.time() - t0 < timeout:
            hist = self._json(f"/history/{prompt_id}")
            if prompt_id in hist:
                return hist[prompt_id]
            time.sleep(poll)
        raise TimeoutError(f"prompt {prompt_id} did not finish in {timeout}s")

    @staticmethod
    def outputs(history):
        """Flatten output files (videos/images/audio) from a history entry."""
        out = []
        for nid, o in history.get("outputs", {}).items():
            for key in ("videos", "images", "audio", "gifs"):
                for item in o.get(key, []) or []:
                    out.append({"node": nid, "kind": key, **item})
            for key in ("text",):
                if key in o:
                    out.append({"node": nid, "kind": "text", "text": o[key]})
        return out


# ------------------------------------------------------------- gpu meter ----
class VramMeter:
    """Samples nvidia-smi memory.used every `interval` seconds on a background thread."""
    def __init__(self, interval=1.0, gpu_index=0):
        self.interval = interval
        self.gpu_index = gpu_index
        self.peak_mib = None
        self.samples = 0
        self._stop = threading.Event()
        self._t = None
        self.available = shutil.which("nvidia-smi") is not None

    def _read(self):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "-i", str(self.gpu_index), "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL, timeout=5)
            return int(out.decode().strip().splitlines()[0])
        except Exception:
            return None

    def _run(self):
        while not self._stop.is_set():
            v = self._read()
            if v is not None:
                self.samples += 1
                self.peak_mib = v if self.peak_mib is None else max(self.peak_mib, v)
            self._stop.wait(self.interval)

    def __enter__(self):
        if self.available:
            self._t = threading.Thread(target=self._run, daemon=True)
            self._t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        if self._t:
            self._t.join(timeout=5)


def run_graph(comfy, graph, label="", timeout=3600, gpu_index=0):
    """Queue a graph, wait, measure wall time and peak VRAM. Returns a result dict."""
    missing = comfy.check_nodes(graph)
    if missing:
        raise RuntimeError(f"[{label}] nodes missing on server (custom node not installed / ComfyUI too old?): {missing}")
    with VramMeter(gpu_index=gpu_index) as meter:
        t0 = time.time()
        pid = comfy.queue(graph)
        hist = comfy.wait(pid, timeout=timeout)
        elapsed = time.time() - t0
    status = hist.get("status", {})
    ok = status.get("status_str") == "success" and not status.get("completed") is False
    return {
        "label": label,
        "prompt_id": pid,
        "ok": bool(ok),
        "status": status.get("status_str"),
        "elapsed_sec": round(elapsed, 1),
        "peak_vram_mib": meter.peak_mib,
        "vram_samples": meter.samples,
        "outputs": comfy.outputs(hist),
        "messages": [m for m in status.get("messages", []) if m and m[0] in ("execution_error",)],
    }


def output_path(cfg, item):
    """Absolute path of an output item on the ComfyUI machine (needs output_dir in config)."""
    sub = item.get("subfolder") or ""
    return os.path.join(cfg["comfy"]["output_dir"], sub, item["filename"])
