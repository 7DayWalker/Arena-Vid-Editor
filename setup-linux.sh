#!/usr/bin/env bash
# Linux setup for the edit kit (the kit itself ships setup-macos.sh and setup-windows.ps1 only; this is the same check
# and install flow for Linux). Checks Python 3.10-3.14, FFmpeg + ffprobe, Node 22.19+, yt-dlp, the kit's Python
# packages (in .venv) and HyperFrames (CLI, a Chrome to render with, its agent skills), lists what's missing,
# and installs it only after you say yes.
#   ./setup-linux.sh           check, then ask before installing anything
#   ./setup-linux.sh --check   only check (exit 1 if something is missing)
#   ./setup-linux.sh --yes     install what's missing without asking again (you already said yes)
#
# Where each piece comes from on Linux:
#   FFmpeg + ffprobe  the distro's own package when its repos are online (apt / dnf / pacman), otherwise static builds
#                     taken out of the imageio-ffmpeg wheel (PyPI) and @ffprobe-installer (npm) into /usr/local/bin.
#                     That second route is what makes this work on a machine with no apt access at all.
#   yt-dlp            pip, into /usr/local when sudo is available, otherwise the user install
#   HyperFrames       npx, the version the kit pins in tools/edit_kit/project_template/package.json
#   its Chrome        `hyperframes browser ensure`, or point HYPERFRAMES_BROWSER_PATH at a Chrome/Chromium you already have
#   its skills        `hyperframes skills update`, otherwise the copy that ships inside the HyperFrames npm package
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
# run a command as root when we can (root, or passwordless sudo); no prompting, so it never hangs in a script
as_root() {
  if [ "$(id -u)" = 0 ]; then "$@"
  elif sudo -n true 2>/dev/null; then sudo -n "$@"
  else return 1; fi; }
py_cmd() { [ -n "${PY:-}" ] && echo "$PY" || echo python3; }

# ---- the installed commands (each one is what the "To install what's missing" list shows) ----

install_ffmpeg() {
  if has apt-get && apt-get -s install ffmpeg >/dev/null 2>&1; then as_root apt-get install -y ffmpeg
  elif has dnf && dnf -q list ffmpeg >/dev/null 2>&1; then as_root dnf install -y ffmpeg
  elif has pacman && pacman -Si ffmpeg >/dev/null 2>&1; then as_root pacman -S --noconfirm ffmpeg
  else
    # no usable distro repo (containers, offline apt): take static binaries out of the PyPI and npm packages that ship them
    local tmp; tmp=$(mktemp -d)
    "$(py_cmd)" -m venv "$tmp/v" && "$tmp/v/bin/python" -m pip install -q imageio-ffmpeg || return 1
    local ff; ff=$("$tmp/v/bin/python" -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())') || return 1
    as_root install -m 0755 "$ff" /usr/local/bin/ffmpeg || return 1
    local arch pkg
    case $(uname -m) in aarch64|arm64) arch=linux-arm64 ;; armv7l) arch=linux-arm ;; *) arch=linux-x64 ;; esac
    pkg="@ffprobe-installer/$arch"
    ( cd "$tmp" && npm pack --silent "$pkg" >/dev/null 2>&1 && tar xzf ./*.tgz ) || return 1
    chmod +x "$tmp/package/ffprobe" && as_root install -m 0755 "$tmp/package/ffprobe" /usr/local/bin/ffprobe || return 1
    rm -rf "$tmp"
  fi
  has ffmpeg && has ffprobe
}

install_ytdlp() {
  local pyp; pyp="$(py_cmd)"
  if as_root "$pyp" -m pip install --break-system-packages -q yt-dlp 2>/dev/null \
     || as_root "$pyp" -m pip install -q yt-dlp 2>/dev/null; then return 0; fi
  "$pyp" -m pip install --user --break-system-packages -q yt-dlp 2>/dev/null \
    || "$pyp" -m pip install --user -q yt-dlp || return 1
  echo "  yt-dlp went to $HOME/.local/bin: add it to PATH, or run: sudo install -m 0755 \"$HOME/.local/bin/yt-dlp\" /usr/local/bin/yt-dlp"
  has yt-dlp || [ -x "$HOME/.local/bin/yt-dlp" ]
}

install_venv() {
  "$(py_cmd)" -m venv --clear .venv && .venv/bin/python -m pip install -q -r requirements.txt
}

install_hf() { npx --yes -- "$HFV" --version >/dev/null; }

install_chrome() {
  # `browser ensure` fetches a matching chrome-headless-shell; it needs to reach Google's CDN
  npx --yes -- "$HFV" browser ensure && return 0
  echo "  Could not download Chrome. Point the kit at a browser you already have instead:"
  echo "    export HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium        # then: npx --yes -- $HFV doctor"
  echo "  A browser also needs the usual runtime libraries (libnss3, libgbm1, libatk-bridge2.0-0, libcups2,"
  echo "  libdrm2, libxkbcommon0, libasound2, libpango-1.0-0, libcairo2, libXcomposite1, libXdamage1, libXrandr2)."
  return 1
}

install_skills() {
  # `skills update` checks GitHub for a newer manifest first; when that host is unreachable, take the same skills
  # out of the npm package we already install (they ship in it at dist/skills) so the agent still gets them
  if npx --yes -- "$HFV" skills update >/dev/null 2>&1; then return 0; fi
  local tmp; tmp=$(mktemp -d)
  ( cd "$tmp" && npm pack --silent "$HFV" >/dev/null 2>&1 \
      && tar xzf ./*.tgz ) || { rm -rf "$tmp"; return 1; }
  local src="$tmp/package/dist/skills"
  [ -d "$src" ] || { rm -rf "$tmp"; return 1; }
  mkdir -p .agents/skills .claude/skills
  for d in "$src"/*/; do
    local n; n=$(basename "$d")
    rm -rf ".agents/skills/$n"; cp -R "$d" ".agents/skills/$n"
    rm -rf ".claude/skills/$n"; ln -s "../../.agents/skills/$n" ".claude/skills/$n"   # one copy, both agent folders
  done
  rm -rf "$tmp"
  echo "  Installed the HyperFrames skills that ship inside the npm package into .agents/skills/ (linked in .claude/skills/)."
}

# ---- the check ----

check() {
  want=(); cmds=(); PY=""
  echo "Checking what the kit needs..."
  # faster-whisper needs Python 3.10-3.14 (its onnxruntime had no 3.15 build when this was written, 2026-12-01)
  for c in python3.12 python3.13 python3.11 python3.14 python3.10 python3; do
    v=$("$c" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || continue
    if atleast "$v" 3.10 && ! atleast "$v" 3.15; then PY=$(command -v "$c"); ok "Python $v ($PY)"; break; fi
  done
  [ -n "$PY" ] || miss "Python 3.10-3.14" "install_python"
  if has ffmpeg && has ffprobe; then ok "FFmpeg"; else miss "FFmpeg + ffprobe" "install_ffmpeg"; fi
  nv=$(node -v 2>/dev/null | tr -d v)
  if [ -n "$nv" ] && atleast "$nv" 22.19; then ok "Node $nv"; else miss "Node 22.19+ (HyperFrames needs it)${nv:+, you have $nv}" "install_node"; fi
  if yt-dlp --version >/dev/null 2>&1 || "$HOME/.local/bin/yt-dlp" --version >/dev/null 2>&1; then ok "yt-dlp"; else miss "yt-dlp" "install_ytdlp"; fi
  if .venv/bin/python -c 'import faster_whisper, numpy, PIL' >/dev/null 2>&1; then ok "Python packages (.venv)"
  else miss "Python packages in .venv (faster-whisper, numpy, Pillow)" "install_venv"; fi
  if npx --no -- "$HFV" --version >/dev/null 2>&1; then ok "HyperFrames CLI ($HFV)"; else miss "HyperFrames CLI ($HFV)" "install_hf"; fi
  if [ -n "${HYPERFRAMES_BROWSER_PATH:-}" ] && [ -x "$HYPERFRAMES_BROWSER_PATH" ]; then ok "HyperFrames' Chrome for rendering (HYPERFRAMES_BROWSER_PATH)"
  elif ls "$HOME"/.cache/hyperframes/chrome/*/* >/dev/null 2>&1; then ok "HyperFrames' Chrome for rendering"
  else miss "HyperFrames' Chrome for rendering" "install_chrome"; fi
  hs=""
  for d in "$HOME/.gemini/antigravity/skills" "$HOME/.gemini/config/skills" "$HOME/.agents/skills" "$HOME/.claude/skills" ".agents/skills"; do
    [ -f "$d/hyperframes/SKILL.md" ] && { hs=$d; break; }
  done
  if [ -n "$hs" ]; then ok "HyperFrames skills ($hs)"; else miss "HyperFrames skills for your agent (Antigravity, Claude Code, Codex...)" "install_skills"; fi
}

install_node() { echo "  Install Node 22.19+ from https://nodejs.org or your distro (nodesource), then run ./setup-linux.sh again."; return 1; }
install_python() { echo "  Install Python 3.12 from your distro (apt install python3.12 python3.12-venv), then run ./setup-linux.sh again."; return 1; }

check
if [ ${#want[@]} -eq 0 ]; then
  echo "All set. Open this folder in Antigravity (or Claude Code / Codex) and say: copy the style of these 3 videos"; exit 0
fi
[ "${1:-}" = "--check" ] && exit 1
echo; echo "To install what's missing, this would run:"
for c in "${cmds[@]}"; do echo "  $c"; done
if [ "${1:-}" = "--yes" ]; then yn=y; else read -r -p "Install these now? [y/N] " yn; fi
case "$yn" in y|Y|yes|Yes|YES) ;; *) echo "Nothing installed."; exit 1 ;; esac
for c in "${cmds[@]}"; do
  echo "> $c"
  # a step that cannot be fixed from inside this script (a missing browser CDN, Node from nodejs.org) explains
  # itself and the run carries on, so one blocked piece doesn't hide the rest; the check at the end still reports it
  case "$c" in
    install_chrome|install_node|install_python) "$c" || true ;;
    *) "$c" || { echo "  That step failed. Fix it, then run ./setup-linux.sh again."; exit 1; } ;;
  esac
done
echo; check
[ ${#want[@]} -eq 0 ] && echo "All set." || { echo "Still missing: ${want[*]}"; exit 1; }
