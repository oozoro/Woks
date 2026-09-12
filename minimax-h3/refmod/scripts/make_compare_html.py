#!/usr/bin/env python3
"""Build results/compare.html from results/compare_results.json.
Columns = legs (A raw refs / B RefMod / B2 / C Singularity), latest run per leg; all runs in a table below.
    python scripts/make_compare_html.py [results/compare_results.json]
"""
import html
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LEG_TITLES = {
    "A": "A: 生参照画像 (&lt;Picture n&gt;)",
    "B": "B: RefMod (Apply H3 RefMod)",
    "B2": "B2: RefMod Text Encode (実験)",
    "C": "C: Singularity + RefMod",
}
CSS = """
:root{--bg:#f7f7f5;--fg:#1c1c1c;--muted:#666;--card:#fff;--line:#ddd;--ok:#1a7f37;--ng:#b42318}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#151617;--fg:#eee;--muted:#aaa;--card:#1f2123;--line:#333}}
:root[data-theme=dark]{--bg:#151617;--fg:#eee;--muted:#aaa;--card:#1f2123;--line:#333}
body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,-apple-system,"Segoe UI","Hiragino Sans","Noto Sans JP",sans-serif}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--muted);margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
.card h2{font-size:15px;margin:0 0 8px}video{width:100%;max-width:100%;aspect-ratio:9/5;background:#000;border-radius:6px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;margin-top:8px;font-variant-numeric:tabular-nums}
.kv b{color:var(--muted);font-weight:500}.big{font-size:18px;font-weight:600}
.ok{color:var(--ok)}.ng{color:var(--ng)}.prompt{white-space:pre-wrap;color:var(--muted);font-size:12px;margin-top:8px}
.tbl{overflow-x:auto;margin-top:24px}table{border-collapse:collapse;min-width:640px}
th,td{border-bottom:1px solid var(--line);padding:6px 10px;text-align:left;font-variant-numeric:tabular-nums}
"""


def latest_per_leg(results):
    out = {}
    for r in results:  # chronological; last wins
        out[r["label"]] = r
    return out


def card(r):
    vids = "".join(f'<video controls preload="metadata" src="{html.escape(v)}"></video>' for v in r.get("local_videos") or [])
    if not vids:
        vids = '<div class="prompt">動画ファイルが results/media にありません（config の comfy.output_dir を確認）</div>'
    status = '<span class="ok">success</span>' if r.get("ok") else f'<span class="ng">{html.escape(str(r.get("status")))}</span>'
    vram = r.get("peak_vram_mib")
    vram_s = f"{vram/1024:.2f} GB ({vram} MiB)" if vram else "n/a (nvidia-smi なし)"
    outs = "<br>".join(html.escape(p) for p in r.get("video_paths") or [])
    return (
        f'<div class="card"><h2>{LEG_TITLES.get(r["label"], html.escape(r["label"]))}</h2>{vids}'
        f'<div class="kv"><b>生成時間</b><span class="big">{r.get("elapsed_sec")} s</span>'
        f'<b>ピークVRAM</b><span class="big">{vram_s}</span>'
        f'<b>状態</b><span>{status}</span><b>モデル</b><span>{html.escape(str(r.get("model")))}</span>'
        f'<b>RefMod</b><span>{html.escape(str(r.get("refmod") or "-"))}</span>'
        f'<b>解像度/長さ</b><span>{html.escape(str(r.get("resolution")))} / {r.get("length")} f</span>'
        f'<b>seed</b><span>{r.get("seed")}</span><b>出力</b><span>{outs}</span></div>'
        f'<div class="prompt">{html.escape(str(r.get("prompt") or ""))}</div></div>'
    )


def build(results_path=None):
    results_path = results_path or os.path.join(ROOT, "results", "compare_results.json")
    with open(results_path, encoding="utf-8") as f:
        results = json.load(f)
    latest = latest_per_leg(results)
    order = [k for k in ("A", "B", "B2", "C") if k in latest] + [k for k in latest if k not in ("A", "B", "B2", "C")]
    cards = "".join(card(latest[k]) for k in order)
    rows = "".join(
        f"<tr><td>{html.escape(str(r.get('time', '')))}</td><td>{html.escape(r['label'])}</td><td>{r.get('elapsed_sec')}</td>"
        f"<td>{r.get('peak_vram_mib') or ''}</td><td>{r.get('seed')}</td><td>{html.escape(str(r.get('model')))}</td>"
        f"<td>{html.escape(str(r.get('refmod') or '-'))}</td><td>{'ok' if r.get('ok') else 'NG'}</td></tr>"
        for r in reversed(results))
    res = next(iter(latest.values()), {}).get("resolution", "")
    body = (
        f"<title>MiniMax-H3 RefMod 比較</title><style>{CSS}</style>"
        f"<h1>MiniMax-H3 RefMod 比較</h1><div class=\"sub\">同seed・同プロンプト・{html.escape(str(res))}（列は各レッグの最新実行）</div>"
        f"<div class=\"grid\">{cards}</div>"
        f"<div class=\"tbl\"><table><thead><tr><th>time</th><th>leg</th><th>sec</th><th>peak VRAM MiB</th><th>seed</th>"
        f"<th>model</th><th>refmod</th><th>status</th></tr></thead><tbody>{rows}</tbody></table></div>"
    )
    out = os.path.join(os.path.dirname(results_path), "compare.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write('<!doctype html><html lang="ja"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1"></head><body>'
                + body + "</body></html>")
    return out


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else None))
