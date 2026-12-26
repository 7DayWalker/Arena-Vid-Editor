# YouTube edit partner

The coding agent edits the creator's videos in code, in their own style. This file loads automatically for Codex.

## First run
If `brand/design.md` doesn't exist, look for a brand the creator already made elsewhere in the project and import it (see `design-system`). Found nothing? Offer `copy-style` (3 YouTube links, no questions) or `design-system` (questions) before the first edit (and `about-me` first if `brand/about_me/` is empty). If the creator says no, the edit uses the kit's neutral default look.

## Always
- Read `brand/design.md` before any visual or edit.
- On-screen text uses the creator's exact script words, never a paraphrase.
- Never guess. If anything is unclear, ask with option questions (best guess first).
- New rules the creator locks go into `brand/design.md` with the date.

## Which skill
| Task | Skill |
|---|---|
| Copy the style of 3 YouTube videos | `copy-style` |
| Who I am, my goals, my voice | `about-me` |
| My colours, fonts, captions, style | `design-system` |
| Write/structure script & cut audio | `script-and-audio` |
| Edit a video | `edit` (engine: HyperFrames, kit in `tools/edit_kit/`) |
| Vertical Short from a finished edit | `make-short` |

## Folders
```
brand/        about_me/, design.md, design.json (filled by the skills)
tools/        copy_style.py, transcribe.py, tighten.py, captions.py, make_short.py, gif2mp4.py, edit_kit/
videos/       one folder per video you edit (stays on your computer)
sfx/          your own sound effects: click, whoosh, pop, ding, typing
```

## Tools
- Setup: `./setup-macos.sh` (Mac) or `setup-windows.ps1` (Windows, untested) checks Python, FFmpeg, Node, yt-dlp, the Python packages and HyperFrames, and installs what's missing only after the creator says yes (then run it with `--yes` / `-Yes`). Never install anything outside it.
- Python is the kit's own, made by the setup script: `.venv/bin/python` (Mac) or `.venv\Scripts\python` (Windows). Wherever a skill says `python`, use that.
