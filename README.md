# Antigravity Edit Kit

> **An improved version of [Mohcen56's ytb-edit-kit](https://github.com/Mohcen56/ytb-edit-kit)** (MIT). His kit does the editing; this version adds a one-step setup, copying a style from 3 YouTube videos, Antigravity-first rules, a free-plan mode and vertical Shorts, all in one repo. His MIT license and copyright notice are kept in [LICENSE](LICENSE).

**Give it your voiceover. Get back a finished YouTube edit, in a style copied from 3 videos you like.** Skills and tools that let Antigravity (free plan), Claude Code or Codex edit your videos in code with real screens, b-roll, GIFs, charts, diagrams and sound effects, each landing on the word you say. It renders on your own computer with [HyperFrames](https://github.com/heygen-com/hyperframes), for free.

## Setup: one repo, one command

**Mac**
```bash
git clone https://github.com/Itsme23476/antigravity-edit-kit
cd antigravity-edit-kit
./setup-macos.sh
```

**Windows** (written but **not tested on Windows yet**)
```powershell
git clone https://github.com/Itsme23476/antigravity-edit-kit
cd antigravity-edit-kit
powershell -ExecutionPolicy Bypass -File setup-windows.ps1
```

**Linux** (`setup-linux.sh`, added in this project: the same check and install flow as the Mac script)
```bash
./setup-linux.sh          # check, then ask before installing anything
./setup-linux.sh --yes    # install what's missing (you already said yes)
```
It takes FFmpeg + ffprobe from your distro's package when its repos are online (apt / dnf / pacman), and otherwise installs static builds out of the PyPI and npm packages that ship them, so it also works on a machine with no apt access at all. yt-dlp comes from pip, HyperFrames from `npx`, and the HyperFrames skills either from their manifest or, when that host is unreachable, from the copy inside the HyperFrames npm package.

The setup script checks Python 3.10-3.14, FFmpeg, Node 22.19+, yt-dlp, the kit's Python packages (in `.venv`) and HyperFrames: the CLI, its Chrome for rendering and its agent skills. It lists what's missing with the exact commands and **installs nothing until you type yes**. `--check` (Mac, Linux) or `-Check` (Windows) only checks; `--yes` / `-Yes` skips the question once you've said yes.

**Or with one prompt in Antigravity:** open an empty folder and paste:
> Set up this folder as my video editing project. Clone https://github.com/Itsme23476/antigravity-edit-kit into this folder itself (`git clone https://github.com/Itsme23476/antigravity-edit-kit .`). Then run its setup script (`./setup-macos.sh --yes` on Mac, `powershell -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Yes` on Windows) to install everything that's missing. When you're done, read GEMINI.md and follow it.

Mac without Homebrew? Install it first from [brew.sh](https://brew.sh). It asks for your Mac password, so the agent can't do it for you.

Then open the folder in **Antigravity** (it reads `GEMINI.md` and `.agents/skills/` by itself), **Claude Code** (`CLAUDE.md` + `.claude/skills/`) or **Codex** (`AGENTS.md` + `.agents/skills/`).

## How it works

| | Step | What happens |
|:-:|---|---|
| **1** | **Copy a style** | Paste 3 YouTube links: *"copy the style of these 3 videos"*. It measures their cut rhythm, colours, zooms, transitions and sound effects, reads the fonts and captions off a frame at every cut, and saves your `brand/design.md`. No design questions. |
| **2** | **Your voiceover** | Drop your take and your screenshots or clips in and say *"edit this video"*. It times every word and `tighten.py` cuts the long pauses. |
| **3** | **Storyboard first** | One still per shot before anything renders. Give a note and it's saved as a dated rule, so the next video already follows it. |
| **4** | **Render + self-check** | It renders with HyperFrames, then checks its own frames and re-listens to the result. |
| **5** | **Short** | *"Make a Short"*: it picks the best 30-45 s and renders a vertical 9:16 version with big captions in your style. |
| **6** | **Next video** | Same style, same rules: one prompt. |

Prefer answering questions to pasting links? *"Build my design system"* still runs the original question-by-question builder.

## What's new compared with ytb-edit-kit

| Change | Why |
|---|---|
| `copy-style` skill + `tools/copy_style.py` | Your style from 3 videos you pick, measured instead of asked. Replaces the separate ytb-research-skills repo for this step. Style only: no footage, logos, faces or intros are kept. |
| `setup-macos.sh`, `setup-windows.ps1` | The original never installed HyperFrames, which is where people got stuck. Now one script checks and (on your yes) installs everything. |
| Antigravity-first `GEMINI.md` | Antigravity follows the skills without extra prompting. |
| Free-plan mode in `edit` | Antigravity's free plan has a weekly quota based on agent work: built-in shot kinds first, storyboard before every render, one render per version, a short test edit first. |
| `make-short` skill + `tools/make_short.py` | A vertical Short from the finished edit, in your colours and font. |
| `.venv` for Python | The packages install in the kit's own folder, so they don't touch the rest of your computer. |

## What's inside

**Skills** (`.claude/skills/` and `.agents/skills/`, the same in both)
| Skill | What it does |
|---|---|
| `copy-style` | Copies the editing style of 3 YouTube videos into `brand/design.md` + `design.json`, no questions |
| `design-system` | Asks you questions, with visual previews, until you have your own colours, fonts, captions, sound and editing rules; imports a brand you already have |
| `script-and-audio` | Structures your script into visual beats and cuts/tightens your voiceover (with Whisper skipped-span checks) |
| `edit` | Edits your video from your voiceover: storyboard first, then render, then it checks its own work; free-plan mode |
| `make-short` | A vertical 30-45 s Short from a finished edit, with big captions |
| `about-me` | Interviews you once so the agent always knows who you are, your audience and how you talk |

**Tools** (`tools/`)
| Tool | What it does |
|---|---|
| `copy_style.py` | Downloads 3 videos, finds every cut, measures the shared style, writes your design files |
| `transcribe.py` | Word-by-word timing of your voiceover (local Whisper) |
| `tighten.py` | Cuts long pauses and breaths, evens the loudness |
| `captions.py` | `.srt` and styled `.ass` captions in your colours and font |
| `make_short.py` | Picks 30-45 s windows and builds the vertical Short's HyperFrames project |
| `gif2mp4.py` | Turns a GIF into a clean clip of a set length |
| `edit_kit/` | The engine: `new_video.py`, `build.py`, `storyboard.py`, `final_check.py`, shot kinds in [KINDS.md](tools/edit_kit/KINDS.md) |

<details>
<summary><b>Prefer running it by hand?</b> (Mac paths; on Windows use <code>.venv\Scripts\python</code>)</summary>

```bash
.venv/bin/python tools/copy_style.py "URL1" "URL2" "URL3"     # your style -> brand/design.md
.venv/bin/python tools/edit_kit/new_video.py videos/my_video    # then put voice.mp3 in videos/my_video/audio/
cd videos/my_video/audio && ../../../.venv/bin/python ../../../tools/transcribe.py voice.mp3 && ../../../.venv/bin/python ../../../tools/tighten.py && cd ../../..
.venv/bin/python tools/edit_kit/build.py videos/my_video        # after writing videos/my_video/shots.py
.venv/bin/python tools/edit_kit/storyboard.py videos/my_video   # one still per shot, check before rendering
cd videos/my_video/project && npx hyperframes render . -o ../renders/my_video_v01.mp4 && cd ../../..
.venv/bin/python tools/make_short.py videos/my_video pick       # then: build START END, and render videos/my_video/short
```
Only want captions for CapCut, Premiere or DaVinci? `.venv/bin/python tools/captions.py words_tight.json captions` makes `.srt` + `.ass`.
</details>

## Honest notes

- **Windows is untested.** `setup-windows.ps1` mirrors the Mac script but hasn't been run on a Windows PC yet. The tools themselves are plain Python, FFmpeg and Node.
- **copy-style measures, it doesn't read minds.** Pace, colours, zooms, transitions and sound-effect timing are measured with FFmpeg; fonts and captions are judged by the agent from the frames. A talking head or a screen recording can win "background colour", so the agent checks the frames and fixes it.
- **YouTube sometimes says 429 (too many requests).** copy-style waits a minute and tries once more; if that fails, wait a few minutes or download the videos yourself and pass the file paths.
- **Transcription runs on your computer** (faster-whisper). The first run downloads the Whisper model.
- **Only media you have the rights to:** your recordings, your screenshots, free stock, your own sound effects. Put your own sound files in `sfx/` ([sfx/README.md](sfx/README.md)).

## Optional: let it hear

The agent can't hear audio on its own. [earshot](https://github.com/Leonxlnx/earshot) by Leon Lin (MIT) gives it ears: it picks sound effects, checks your mix and lines sound up with cuts. Install it from its repo, add it as an MCP server, and copy its `skills/earshot` folder into `.claude/skills/`.

## Credits

- [ytb-edit-kit](https://github.com/Mohcen56/ytb-edit-kit) by Mohcen56 (MIT): the edit engine, shot kinds, the original skills and tools. This repo is built on it.
- [HyperFrames](https://github.com/heygen-com/hyperframes) by HeyGen (Apache 2.0): renders the edits.
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [FFmpeg](https://ffmpeg.org), [yt-dlp](https://github.com/yt-dlp/yt-dlp).

MIT license: see [LICENSE](LICENSE) (the original copyright notice is kept).
