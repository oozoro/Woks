# MiniMax-H3 RefMod 導入・検証キット（ComfyUI / Windows）

指示書「MiniMax-H3 RefMod導入とSingularity検証」の作業一式。
このリポジトリ側で用意できるもの（ワークフローJSON・実行スクリプト・比較HTML生成・バッチ）をここに置き、
実機（GALLERIA / RTX 4070 12GB）での実行手順を 5 分単位に分けて記載する。

- 既存のワークフロー／モデルは触らない。新規ファイルはすべて `minimax-h3/refmod/` 配下（本フォルダ）。
  ComfyUI 側の出力は `output/minimax-h3/refmod/`、RefMod ファイルは `models/refmods/minimax-h3/refmod/` に入る。
- 設定は `config.example.json` をコピーした `config.json`（git 管理外）で行う。

## 事前に分かっている事実（現物確認済み・2026-09-12）

| 項目 | 内容 |
|---|---|
| RefMod ノード | [ComfyUI-MiniMaxH3Mod](https://github.com/Luisacaotica/ComfyUI-MiniMaxH3Mod) v0.2.5（main 2026-09-08）。ノード ID: `MiniMaxH3RefModExtract`（Create H3 RefMod）/ `MiniMaxH3RefModsLoader`（Load H3 RefMods）/ `MiniMaxH3RefModApply`（Apply H3 RefMod）/ `MiniMaxH3RefModTextEncode`（実験） |
| 依存 | `safetensors numpy Pillow`（torch は ComfyUI 同梱）。ComfyUI-MiniMaxH3 パックは不要。ネイティブ H3 対応の ComfyUI が必要 |
| 保存先 | 最初に登録された `refmods` フォルダ。既定 `ComfyUI/models/refmods/`。サブフォルダは `/` 区切りでドロップダウン名になる（`minimax-h3/refmod/character01`） |
| ファイル | `[1,24,T,H,W]` fp16 latent + JSON メタ。トークン数 = T×(H/2)×(W/2)。付属サンプルは 0.52 MB / 2816 tokens |
| 生成モデル名 | 公式テンプレ準拠: `minimax_h3_ref2va_pruned_int8_convrot.safetensors` / `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` / `minimax_h3_video_vae_fp16.safetensors` / `minimax_h3_audio_vae_fp32.safetensors` |
| サンプラー | 公式 R2V テンプレ: `SamplerCustomAdvanced` + `BasicGuider`（CFG なし）+ `res_multistep` / `simple` / 20 steps / 24fps。864×480 は公式の 0.4MP 16:9 プリセット、124 フレーム = 約 5 秒 |
| Async Offload / Pinned Memory | 現行 ComfyUI では NVIDIA で**既定 ON**。起動ログに `Using async weight offloading with 2 streams` と `Enabled pinned memory <MB>` が出れば有効。無効化フラグ（`--disable-async-offload` / `--disable-pinned-memory`）を付けていないことを確認するだけでよい。Windows では pinned 上限 = RAM の 40%（96GB → 約 38GB） |

### 注意: `<Subject n>` について
指示書では「`<Subject n>` で mod_1/mod_2 に対応付け」とあるが、現行 v0.2.5 の README には
**「`<Subject n>` はローダースロットに自動束縛されない」「`<Name>` トリガーのパーサは未実装」**と明記されている。
現物の仕様は次の 2 通り:

- **Apply H3 RefMod 経由（作者のベースライン）**: 参照 latent を条件付けに追記するだけ。プロンプトにタグは不要で、被写体を言葉で書く。→ 本キットの **B**
- **H3 RefMod Text Encode 経由（実験）**: RefMod をテキストエンコーダにも提示し、`reference_map` 出力が `<Picture 1> = character01` のように実際のラベルを報告する。プロンプトはその `<Picture n>` を使う。→ 本キットの **B2**（任意）

HuggingFace の導入／作成ガイド（malcolmrey）はこの作業環境からネットワーク的に到達できず未確認。`<Subject n>` の記述がそちら由来なら、
実機で `reference_map` の出力を見て判断する（B2 を 1 本流せば分かる）。

## フォルダ構成

```
minimax-h3/refmod/
├─ README.md                    ← これ
├─ config.example.json          ← config.json にコピーして編集（モデル名・パス・プロンプト・seed）
├─ workflows/                   ← ComfyUI API 形式 JSON（scripts/build_workflows.py が生成。UI にドラッグでも読める）
│   ├─ 01_create_refmod.api.json      画像→Create H3 RefMod→Save→Inspect
│   ├─ A_raw_reference.api.json       A: 生参照画像 <Picture n>（ネイティブ）
│   ├─ B_refmod_apply.api.json        B: RefMod（Apply H3 RefMod）
│   ├─ B2_refmod_textencode.api.json  B2: RefMod Text Encode（実験・任意）
│   ├─ C_singularity.api.json         C: B と同一グラフ、モデルだけ Singularity
│   └─ batch_refmod.api.json          バッチ用（B と同一。RefMod 名・prompt・seed だけ差し替え）
├─ scripts/
│   ├─ setup/01_update_comfyui.ps1    手順1-2: 本体・カスタムノード更新 + RefMod ノード導入
│   ├─ setup/02_verify_offload_log.ps1 手順1: ログで Async Offload / Pinned Memory 有効を確認、ノード存在確認
│   ├─ setup/03_download_singularity.ps1 手順7: 21GB DL（空き容量表示 → yes 確認 → 再開可能 DL）
│   ├─ make_refmod.py                 手順4: 参照画像をアップロードして RefMod を 1 個作成
│   ├─ inspect_refmod.py              手順4: .safetensors のサイズ・shape・トークン・メタを表示（stdlib のみ）
│   ├─ run_compare.py                 手順5: A/B(/B2/C) を同 seed で実行、時間とピーク VRAM を記録
│   ├─ make_compare_html.py           手順6: results/compare.html を生成（左右カード + 履歴表）
│   ├─ batch_run.py                   手順8: jobs.json を順に実行（稼働時間帯ガード付き）
│   ├─ comfy_api.py                   共通: /prompt /history /upload、nvidia-smi で VRAM サンプリング
│   ├─ build_workflows.py             workflows/*.json の生成元（ノード入力が変わったら直してここから再生成）
│   └─ validate_workflows.py          オフライン整合性チェック
├─ batch/jobs.example.json      ← jobs.json にコピー
├─ refs/character01/            ← 参照画像を置く（git 管理外）
└─ results/                     ← compare_results.json / compare.html / media/（git 管理外）
```

Python スクリプトは標準ライブラリのみ。ComfyUI の Python でも Windows の任意の Python 3.10+ でも動く。

## 実機手順（各 5 分以内）

### 手順 1: ComfyUI 最新化 + Async Offload / Pinned Memory 確認
1. ComfyUI を停止。`scripts/setup/01_update_comfyui.ps1 -ComfyRoot "C:\ComfyUI"`（パスは実環境に合わせる。portable は `...\ComfyUI_windows_portable\ComfyUI`）
2. ComfyUI を起動 → `scripts/setup/02_verify_offload_log.ps1 -LogPath "<ComfyUI>\user\comfyui.log"`
   - `[OK] Async Offload : Using async weight offloading with 2 streams` と `[OK] Pinned Memory : ... MB` が出れば完了
   - 出ない場合: 起動 bat / ショートカットに `--disable-*` が付いていないか確認。付いていれば外す

### 手順 2: RefMod ノード導入確認
- 手順 1 のスクリプトが `custom_nodes/ComfyUI-MiniMaxH3Mod` を clone 済み。02 スクリプトの `[OK] node MiniMaxH3RefMod...` 5 行で確認。
- UI で確認する場合: ノード検索に「Create H3 RefMod」「Load H3 RefMods」「Apply H3 RefMod」が出る。
  付属サンプル `vanellope_example` が Load H3 RefMods のドロップダウンに出れば保存先の走査も正常。

### 手順 3: 参照画像セット（本人作業）
`refs/character01/` に **同一キャラ**の 全身 2〜3 枚 + 顔アップ 2〜3 枚（PNG/JPG、短辺 768px 以上推奨）を置き、
`config.json` の `character.ref_images` にファイル名を並べる（4〜6 枚。全身と顔を混ぜる）。

### 手順 4: RefMod 作成
```
python scripts/make_refmod.py
python scripts/inspect_refmod.py "<ComfyUI>\models\refmods\minimax-h3\refmod\character01.safetensors"
```
既定設定（`refmod_creation`）: **Full Reference**（VAE エンコードのみ = 圧縮弱め）、`ref_resolution` 768、`max_tokens` 5120、`budget_policy=error`
（予算超過なら保存せず止まる → 画像を 1 枚減らすか `max_tokens` を 8192 に）。
報告する数字: ファイルサイズ・latent shape・tokens・mode（inspect の出力そのまま）。

圧縮モードを試す場合の選択肢（config を 1 行変えるだけ）:
- `mode: "Compressed Reference", pool: 32` → 256 tokens/枚、ファイル約 0.25 MB。顔ディテールがやや落ちる
- `mode: "Compressed Reference", pool: 16`（ノード既定）→ 64 tokens/枚。作者自身が「顔の同一性が壊れる」と警告。今回は使わない

### 手順 5: 比較生成 A / B
```
python scripts/run_compare.py            # A → B の順、同 seed・同解像度・同 steps
python scripts/run_compare.py --with-b2  # B2 も回す場合（+1 本 = +4〜6 分）
```
- 各レッグの生成時間（キュー投入〜完了）、ピーク VRAM（nvidia-smi 1 秒間隔）、出力 mp4 パスを `results/compare_results.json` に記録し、
  完了時に `SUMMARY  A: 000s / 0000 MiB | B: ...` を 1 行表示する。
- A のプロンプトは `<Picture 1..4>` を使い、B は同文からタグを除いたもの（`config.prompts`）。**seed は両方 `generation.seed`**。
- VRAM が張り付く場合の代替（1 つ選ぶ）: (1) `steps` 20→16、(2) `models.dit` を Kijai w4a8_mixed + `video_vae` を int8_convrot に、(3) RefMod を `pool 32` の圧縮版に

### 手順 6: 比較 HTML
`run_compare.py` が自動生成。手動再生成は `python scripts/make_compare_html.py`。
`results/compare.html` を開く。列 = A / B (/ B2 / C)、各列に動画・生成時間・ピーク VRAM・モデル・RefMod・seed・出力パス。動画は `results/media/` にコピーされるのでフォルダごと移動しても再生できる。

### 手順 7: Singularity（GO の場合のみ）
1. HF ページで pruned int8 の正確なファイル名を確認 → `scripts/setup/03_download_singularity.ps1 -ComfyRoot "C:\ComfyUI" -FileName "<名前>"`
   （空き容量を表示し、30 GB 未満なら中止。`yes` 入力で開始。中断しても再実行で再開）
2. `config.json` の `models.singularity_dit` にファイル名を設定 → `python scripts/run_compare.py --only C`
3. HTML に C 列が追加される。
- 注意: 21 GB は int8_convrot（≈ 9 GB 台）より重く、96 GB RAM へのオフロード前提。生成時間は B より伸びる見込み。
  ネイティブ `UNETLoader` で読めない形式だった場合（int8 の量子化方式が convrot でない等）は、その旨と代替（bf16 版 / 別ローダー）を報告して止める。

### 手順 8: バッチ
- `batch/jobs.example.json` → `batch/jobs.json`。1 ジョブ = `refmod`（ドロップダウン名）+ `prompt` + `seed` (+ 任意 `steps`)。
- `python scripts/batch_run.py`。`batch.allowed_hours`（既定 9〜22 時）の外では起動しない（夜間に PC を落とす運用のため）。
  在席していて回すなら `--force`。1 本失敗しても次へ進み、`results/batch_results.json` に追記。
- ワークフロー本体は `workflows/batch_refmod.api.json` 1 本。キャラを変える = `refmod` の名前を変えるだけ。

## 4070 12GB での禁止事項（スクリプト側でも固定）
- 解像度・長さは config の 864×480 / 124f 固定。2K・長尺・RefMod 8 個同時は試さない（Load H3 RefMods は mod_1 のみ使用、`copies` 1）。
- `ref_image_size` は `match`（`max` は参照トークンが数倍になり 12GB では危険）。

## 完了条件との対応
| 完了条件 | 生成物 |
|---|---|
| RefMod ファイル 1 個 | `<ComfyUI>/models/refmods/minimax-h3/refmod/character01.safetensors`（手順 4） |
| 比較 HTML 1 枚 | `minimax-h3/refmod/results/compare.html`（手順 6） |
| バッチ用ワークフロー JSON 1 本 | `minimax-h3/refmod/workflows/batch_refmod.api.json` + `scripts/batch_run.py`（手順 8） |
