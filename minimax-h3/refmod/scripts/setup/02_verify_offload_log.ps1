<#
 Step 1 check: confirm Async Offload + Pinned Memory are active from the ComfyUI startup log.
   powershell -ExecutionPolicy Bypass -File .\02_verify_offload_log.ps1 -LogPath "C:\ComfyUI\user\comfyui.log"
 (portable: ComfyUI\user\comfyui.log ; or copy the console text into a file.)
 Also queries /system_stats and /object_info for the RefMod nodes if ComfyUI is running.
#>
param(
  [string]$LogPath = "C:\ComfyUI\user\comfyui.log",
  [string]$Url = "http://127.0.0.1:8188"
)
if (Test-Path $LogPath) {
  $log = Get-Content $LogPath -Raw
  $async = [regex]::Match($log, "Using async weight offloading with (\d+) streams")
  $pin   = [regex]::Match($log, "Enabled pinned memory (\d+)")
  if ($async.Success) { Write-Host ("[OK] Async Offload : " + $async.Value) } else { Write-Warning "Async Offload line NOT found (ComfyUI too old, or --disable-async-offload set?)" }
  if ($pin.Success)   { Write-Host ("[OK] Pinned Memory : " + $pin.Value + " MB") } else { Write-Warning "Pinned memory line NOT found (--disable-pinned-memory set?)" }
  $ver = [regex]::Match($log, "ComfyUI version: ([^\r\n]+)"); if ($ver.Success) { Write-Host ("ComfyUI " + $ver.Groups[1].Value) }
  $fe  = [regex]::Match($log, "ComfyUI frontend version: ([^\r\n]+)"); if ($fe.Success) { Write-Host ("frontend " + $fe.Groups[1].Value) }
} else { Write-Warning "log not found: $LogPath" }

try {
  $stats = Invoke-RestMethod "$Url/system_stats" -TimeoutSec 5
  Write-Host ("server: ComfyUI " + $stats.system.comfyui_version + " | pytorch " + $stats.system.pytorch_version + " | args: " + ($stats.system.argv -join ' '))
  foreach ($n in "MiniMaxH3ReferenceToVideo","MiniMaxH3RefModExtract","MiniMaxH3RefModsLoader","MiniMaxH3RefModApply","MiniMaxH3RefModTextEncode") {
    try { $null = Invoke-RestMethod "$Url/object_info/$n" -TimeoutSec 5; Write-Host "[OK] node $n" } catch { Write-Warning "node missing: $n" }
  }
  $gpu = $stats.devices[0]; Write-Host ("GPU: " + $gpu.name + " vram_total " + [math]::Round($gpu.vram_total/1GB,1) + " GB")
} catch { Write-Host "ComfyUI not reachable at $Url (start it first to check nodes)" }
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv 2>$null
