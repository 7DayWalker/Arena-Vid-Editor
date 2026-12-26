#!/usr/bin/env bash
# Mac setup for the edit kit. Checks Python 3.10-3.14, FFmpeg, Node 22.19+, yt-dlp, the kit's Python packages (in .venv)
# and HyperFrames (CLI, its Chrome and its agent skills), lists what's missing, and installs it only after you say yes.
#   ./setup-macos.sh           check, then ask before installing anything
#   ./setup-macos.sh --check   only check (exit 1 if something is missing)
#   ./setup-macos.sh --yes     install what's missing without asking again (you already said yes)
set -u
cd "$(dirname "$0")"
HFV=$(grep -o 'hyperframes@[0-9.]*' tools/edit_kit/project_template/package.json | head -1)   # the version the kit pins
has() { command -v "$1" >/dev/null 2>&1; }
ok()   { printf '  ok       %s\n' "$1"; }
miss() { printf '  missing  %s\n' "$1"; want+=("$1"); cmds+=("$2"); }
atleast() {   # atleast 22.19.1 22.19 -> true when $1 >= $2
  local IFS=. i; local a=($1) b=($2)
  for i in 0 1 2; do
    (( ${a[i]:-0} > ${b[i]:-0} )) && return 0
    (( ${a[i]:-0} < ${b[i]:-0} )) && return 1
  done; return 0; }

check() {
  want=(); cmds=(); PY=""
  echo "Checking what the kit needs..."
  # faster-whisper needs Python 3.10-3.14 (its onnxruntime had no 3.15 build when this was written, 2026-12-01)
  for c in python3.12 python3.13 python3.11 python3.14 python3.10 python3; do
    v=$("$c" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || continue
    if atleast "$v" 3.10 && ! atleast "$v" 3.15; then PY=$(command -v "$c"); ok "Python $v ($PY)"; break; fi
  done
  [ -n "$PY" ] || miss "Python 3.10-3.14" "brew install python@3.12"
  if has ffmpeg && has ffprobe; then ok "FFmpeg"; else miss "FFmpeg" "brew install ffmpeg"; fi
  nv=$(node -v 2>/dev/null | tr -d v)
  if [ -n "$nv" ] && atleast "$nv" 22.19; then ok "Node $nv"; else miss "Node 22.19+ (HyperFrames needs it)${nv:+, you have $nv}" "brew install node"; fi
  # Homebrew's yt-dlp can need a newer libexpat; tools/copy_style.py sets that up itself
  if yt-dlp --version >/dev/null 2>&1 || DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib yt-dlp --version >/dev/null 2>&1; then ok "yt-dlp"; else miss "yt-dlp" "brew install yt-dlp"; fi
  if .venv/bin/python -c 'import faster_whisper, numpy, PIL' >/dev/null 2>&1; then ok "Python packages (.venv)"
  else miss "Python packages in .venv (faster-whisper, numpy, Pillow)" "${PY:-$(brew --prefix 2>/dev/null || echo /opt/homebrew)/bin/python3.12} -m venv --clear .venv && .venv/bin/python -m pip install -r requirements.txt"; fi
  if npx --no -- "$HFV" --version >/dev/null 2>&1; then ok "HyperFrames CLI ($HFV)"; else miss "HyperFrames CLI ($HFV)" "npx --yes -- $HFV --version"; fi
  if ls "$HOME"/.cache/hyperframes/chrome/*/* >/dev/null 2>&1; then ok "HyperFrames' Chrome for rendering"; else miss "HyperFrames' Chrome for rendering" "npx --yes -- hyperframes browser ensure"; fi
  hs=""
  for d in "$HOME/.gemini/antigravity/skills" "$HOME/.gemini/config/skills" "$HOME/.agents/skills" "$HOME/.claude/skills" ".agents/skills"; do
    [ -f "$d/hyperframes/SKILL.md" ] && { hs=$d; break; }
  done
  if [ -n "$hs" ]; then ok "HyperFrames skills ($hs)"; else miss "HyperFrames skills for your agent (Antigravity, Claude Code, Codex...)" "npx --yes -- hyperframes skills update"; fi
}

check
if [ ${#want[@]} -eq 0 ]; then
  echo "All set. Open this folder in Antigravity (or Claude Code / Codex) and say: copy the style of these 3 videos"; exit 0
fi
[ "${1:-}" = "--check" ] && exit 1
echo; echo "To install what's missing, this would run:"
for c in "${cmds[@]}"; do echo "  $c"; done
if printf '%s\n' "${cmds[@]}" | grep -q '^brew ' && ! has brew; then
  echo "Homebrew isn't installed. Install it from https://brew.sh, then run ./setup-macos.sh again."; exit 1
fi
if [ "${1:-}" = "--yes" ]; then yn=y; else read -r -p "Install these now? [y/N] " yn; fi
case "$yn" in y|Y|yes|Yes|YES) ;; *) echo "Nothing installed."; exit 1 ;; esac
for c in "${cmds[@]}"; do
  echo "> $c"; bash -c "$c" || { echo "That step failed. Fix it, then run ./setup-macos.sh again."; exit 1; }
done
echo; check
[ ${#want[@]} -eq 0 ] && echo "All set." || { echo "Still missing something: open a new terminal and run ./setup-macos.sh again."; exit 1; }
