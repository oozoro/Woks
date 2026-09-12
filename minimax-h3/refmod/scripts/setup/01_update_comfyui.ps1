<#
 Step 1+2: update ComfyUI + custom nodes, install ComfyUI-MiniMaxH3Mod.
 Run in PowerShell on the Windows machine with ComfyUI STOPPED:
   powershell -ExecutionPolicy Bypass -File .\01_update_comfyui.ps1 -ComfyRoot "C:\ComfyUI"
 Portable build: point -ComfyRoot at ComfyUI_windows_portable\ComfyUI (python_embeded is auto-detected next to it).
 Desktop app: it updates itself from Help > Check for updates; run this only for the custom_nodes part (-SkipCore).
 Nothing is overwritten: git pull only fast-forwards; the RefMod node is a new folder.
#>
param(
  [string]$ComfyRoot = "C:\ComfyUI",
  [switch]$SkipCore
)
$ErrorActionPreference = "Stop"
$RefModRepo = "https://github.com/Luisacaotica/ComfyUI-MiniMaxH3Mod"

# pick the python that runs ComfyUI
$py = Join-Path (Split-Path $ComfyRoot -Parent) "python_embeded\python.exe"
if (-not (Test-Path $py)) { $venv = Join-Path $ComfyRoot "venv\Scripts\python.exe"; if (Test-Path $venv) { $py = $venv } else { $py = "python" } }
Write-Host "ComfyRoot : $ComfyRoot"
Write-Host "python    : $py"
& $py --version

if (-not $SkipCore) {
  Write-Host "`n== ComfyUI core: git pull (fast-forward only)"
  Push-Location $ComfyRoot
  git rev-parse --short HEAD
  git pull --ff-only
  git rev-parse --short HEAD
  & $py -m pip install -r requirements.txt --upgrade
  Pop-Location
}

Write-Host "`n== custom_nodes: git pull each repo (skips folders that are not git checkouts)"
$cn = Join-Path $ComfyRoot "custom_nodes"
Get-ChildItem $cn -Directory | ForEach-Object {
  if (Test-Path (Join-Path $_.FullName ".git")) {
    Write-Host "-- $($_.Name)"
    Push-Location $_.FullName
    try { git pull --ff-only } catch { Write-Warning "pull failed in $($_.Name): $_" }
    $req = Join-Path $_.FullName "requirements.txt"
    if (Test-Path $req) { & $py -m pip install -r $req -q }
    Pop-Location
  }
}

Write-Host "`n== ComfyUI-MiniMaxH3Mod"
$dst = Join-Path $cn "ComfyUI-MiniMaxH3Mod"
if (Test-Path $dst) { Push-Location $dst; git pull --ff-only; Pop-Location }
else { git clone $RefModRepo $dst }
& $py -m pip install -r (Join-Path $dst "requirements.txt")
Push-Location $dst; Write-Host ("RefMod node version: " + (git log -1 --format='%h %ad %s' --date=short)); Pop-Location

Write-Host "`n== done. Start ComfyUI normally, then run 02_verify_offload_log.ps1 against its console log."
Write-Host "   Async Offload / Pinned Memory are ON by default on NVIDIA in current ComfyUI."
Write-Host "   Do NOT pass --disable-async-offload / --disable-pinned-memory. Optional extra streams: --async-offload 3"
Write-Host "   Expected nodes after restart (search box): 'Create H3 RefMod', 'Load H3 RefMods', 'Apply H3 RefMod'"
