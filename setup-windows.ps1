# Windows setup for the edit kit. UNTESTED: written to match setup-macos.sh, not run on a Windows PC yet.
# Checks Python 3.10-3.14, FFmpeg, Node 22.19+, yt-dlp, the kit's Python packages (in .venv) and HyperFrames
# (CLI, its Chrome and its agent skills), lists what's missing, and installs it with winget/npx only after you say yes.
#   powershell -ExecutionPolicy Bypass -File setup-windows.ps1          check, then ask before installing anything
#   powershell -ExecutionPolicy Bypass -File setup-windows.ps1 -Check   only check (exit 1 if something is missing)
#   powershell -ExecutionPolicy Bypass -File setup-windows.ps1 -Yes     install what's missing without asking again
param([switch]$Check, [switch]$Yes)
Set-Location $PSScriptRoot
$HFV = ((Get-Content tools\edit_kit\project_template\package.json -Raw) | Select-String 'hyperframes@[0-9.]+').Matches[0].Value
function Has($c) { [bool](Get-Command $c -ErrorAction SilentlyContinue) }
function Ok($what) { Write-Host "  ok       $what" }
function Miss($what, $cmd) { Write-Host "  missing  $what"; $script:want += $what; $script:cmds += $cmd }
function Quiet($cmd) { cmd /c "$cmd >nul 2>nul"; return $LASTEXITCODE -eq 0 }

function Run-Check {
  $script:want = @(); $script:cmds = @(); $script:PY = $null
  Write-Host "Checking what the kit needs..."
  # faster-whisper needs Python 3.10-3.14 (its onnxruntime had no 3.15 build when this was written, 2026-12-01)
  foreach ($c in @("py -3.12", "py -3.13", "py -3.11", "py -3.14", "py -3.10")) {
    if (Quiet "$c -c ""import sys""") { $script:PY = $c; Ok "Python ($c)"; break }
  }
  if (-not $script:PY) { Miss "Python 3.10-3.14" "winget install -e --id Python.Python.3.12" }
  if ((Has ffmpeg) -and (Has ffprobe)) { Ok "FFmpeg" } else { Miss "FFmpeg" "winget install -e --id Gyan.FFmpeg" }
  $nv = $null; if (Has node) { $nv = [version]((node -v) -replace 'v', '') }
  if ($nv -and $nv -ge [version]"22.19") { Ok "Node $nv" } else { Miss "Node 22.19+ (HyperFrames needs it)" "winget install -e --id OpenJS.NodeJS.LTS" }
  if (Has yt-dlp) { Ok "yt-dlp" } else { Miss "yt-dlp" "winget install -e --id yt-dlp.yt-dlp" }
  if (Quiet ".venv\Scripts\python -c ""import faster_whisper, numpy, PIL""") { Ok "Python packages (.venv)" }
  else { $p = if ($script:PY) { $script:PY } else { "py -3.12" }; Miss "Python packages in .venv (faster-whisper, numpy, Pillow)" "$p -m venv --clear .venv && .venv\Scripts\python -m pip install -r requirements.txt" }
  if (Quiet "npx --no -- $HFV --version") { Ok "HyperFrames CLI ($HFV)" } else { Miss "HyperFrames CLI ($HFV)" "npx --yes -- $HFV --version" }
  if (Test-Path "$HOME\.cache\hyperframes\chrome\*\*") { Ok "HyperFrames' Chrome for rendering" } else { Miss "HyperFrames' Chrome for rendering" "npx --yes -- hyperframes browser ensure" }
  $hs = @("$HOME\.gemini\antigravity\skills", "$HOME\.gemini\config\skills", "$HOME\.agents\skills", "$HOME\.claude\skills", ".agents\skills") |
        Where-Object { Test-Path "$_\hyperframes\SKILL.md" } | Select-Object -First 1
  if ($hs) { Ok "HyperFrames skills ($hs)" } else { Miss "HyperFrames skills for your agent (Antigravity, Claude Code, Codex...)" "npx --yes -- hyperframes skills update" }
}

Run-Check
if ($script:want.Count -eq 0) { Write-Host "All set. Open this folder in Antigravity (or Claude Code / Codex) and say: copy the style of these 3 videos"; exit 0 }
if ($Check) { exit 1 }
Write-Host ""; Write-Host "To install what's missing, this would run:"
$script:cmds | ForEach-Object { Write-Host "  $_" }
if (($script:cmds -match '^winget ') -and -not (Has winget)) { Write-Host "winget isn't available: install 'App Installer' from the Microsoft Store, then run this again."; exit 1 }
$yn = if ($Yes) { "y" } else { Read-Host "Install these now? [y/N]" }
if ($yn -notmatch '^(y|yes)$') { Write-Host "Nothing installed."; exit 1 }
foreach ($c in $script:cmds) {
  Write-Host "> $c"; cmd /c $c
  if ($LASTEXITCODE -ne 0) { Write-Host "That step failed. Fix it, then run setup-windows.ps1 again."; exit 1 }
}
Write-Host ""
Write-Host "Installed. Open a NEW terminal (so Windows sees the new programs) and run setup-windows.ps1 again to check."
