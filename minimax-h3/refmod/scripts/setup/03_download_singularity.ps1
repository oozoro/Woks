<#
 Step 7 (only after GO): download Minimax-h3_Singularity pruned int8 (~21 GB) into models/diffusion_models.
 Asks for confirmation and shows free disk first. Never overwrites an existing file.
   powershell -ExecutionPolicy Bypass -File .\03_download_singularity.ps1 -ComfyRoot "C:\ComfyUI" -FileName "<exact .safetensors name from the HF page>"
 Check the exact filename at https://huggingface.co/WarmBloodAban/Minimax-h3_Singularity/tree/main first.
#>
param(
  [string]$ComfyRoot = "C:\ComfyUI",
  [string]$Repo = "WarmBloodAban/Minimax-h3_Singularity",
  [Parameter(Mandatory=$true)][string]$FileName,
  [string]$Subpath = ""   # e.g. "diffusion_models" if the file sits in a subfolder of the HF repo
)
$dstDir = Join-Path $ComfyRoot "models\diffusion_models"
$dst = Join-Path $dstDir $FileName
if (Test-Path $dst) { Write-Host "already exists, not overwriting: $dst"; exit 0 }
$drive = (Get-Item $ComfyRoot).PSDrive
$freeGB = [math]::Round($drive.Free/1GB,1)
Write-Host "target : $dst"
Write-Host "free   : $freeGB GB on $($drive.Name):  (need ~21 GB + headroom)"
if ($freeGB -lt 30) { Write-Warning "less than 30 GB free; aborting. Free space first." ; exit 1 }
$ans = Read-Host "Download ~21 GB now? (yes/no)"
if ($ans -ne "yes") { Write-Host "cancelled"; exit 0 }
$p = if ($Subpath) { "$Subpath/$FileName" } else { $FileName }
$url = "https://huggingface.co/$Repo/resolve/main/$p"
Write-Host "GET $url"
# curl.exe ships with Windows 10/11; -C - resumes a partial file
curl.exe -L -C - --retry 5 --retry-delay 5 -o "$dst.part" $url
if ($LASTEXITCODE -ne 0) { Write-Error "download failed (exit $LASTEXITCODE); rerun to resume"; exit 1 }
Rename-Item "$dst.part" $dst
Write-Host ("done: " + [math]::Round((Get-Item $dst).Length/1GB,2) + " GB")
Write-Host "now set models.singularity_dit = `"$FileName`" in config.json and run: python scripts/run_compare.py --only C"
