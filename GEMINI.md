# Edit kit rules for Antigravity

You edit the creator's YouTube videos in code, in their own style, with the skills in `.agents/skills/` and the scripts in `tools/`. These rules load on their own: follow them and the skills without being asked.

## Every request starts with its skill
Before you act on a request below, open that skill's `SKILL.md` in `.agents/skills/` and follow its steps in order. Don't invent another way, and don't skip the steps that wait for the creator (the storyboard "go").

| The creator says | Skill |
|---|---|
| pastes YouTube links, "copy this style", "make my videos look like these" | `copy-style` |
| "build my design system", "pick my colours/fonts" | `design-system` |
| "who I am", "update my context" | `about-me` |
| a topic, a rough script or a raw voiceover to tighten | `script-and-audio` |
| "edit this video", drops a voiceover and files | `edit` |
| "make a Short", "vertical version" | `make-short` |
| "set up", or a tool or package is missing | run `./setup-macos.sh --check` (Mac), `powershell -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Check` (Windows) or `./setup-linux.sh --check` (Linux), show what's missing, and on their yes run it again with `--yes` / `-Yes` |

## Free plan: spend agent work carefully
Antigravity's free plan has a weekly quota based on agent work, so every step counts. Unless the creator says they're on a paid plan:
- Let the scripts do the work: run them and read what they print. Don't redo by hand what a script already measured.
- Use the built-in shot kinds in `tools/edit_kit/KINDS.md`. No custom animations unless the creator asks.
- Storyboard before every render, and render once per version.
- On a first edit, offer a short test edit (about the first minute) before the full video (`edit` → free-plan mode).
- Open only the files and frames the current step needs.
- Batch: all your questions in one message, all the creator's notes in one rebuild.

## Always
- **First run:** if `brand/design.md` doesn't exist, look for a brand the creator already made in the project and import it (`design-system` → "find a brand they already made"). Nothing found? Offer `copy-style` (3 YouTube links, no questions) or `design-system` (questions). If they say no to both, the edit uses the kit's neutral look.
- Read `brand/design.md` before any visual or edit.
- On-screen text uses the creator's exact script words, never a paraphrase.
- Never guess. If anything is unclear, ask with options (best guess first).
- New rules the creator locks go into `brand/design.md` with the date.
- Install only through the setup script, and only after the creator says yes (asking you to set up the kit or install what's missing counts). Never brew, winget, npm, npx or pip install anything on your own.
- Only media the creator has the rights to. `copy-style` copies measurements, never footage, logos, faces or intros.

## Running commands
- **Python** is the kit's own, made by the setup script: `.venv/bin/python` on Mac, `.venv\Scripts\python` on Windows. Wherever a skill says `python`, use that (from `videos/<name>/audio/` it's `../../../.venv/bin/python`).
- Transcribing and rendering take minutes: start one, wait for it to finish, then read its output. One render at a time.
- On Windows, use PowerShell syntax (`$env:ONLY="part1"; ...`) and backslashes in paths.

## Folders
```
brand/        about_me/, design.md, design.json (filled by copy-style or design-system)
tools/        copy_style.py, transcribe.py, tighten.py, captions.py, make_short.py, gif2mp4.py, edit_kit/
videos/       one folder per video (stays on this computer)
research/     copy-style's frames and report (stays on this computer)
sfx/          the creator's own sound effects: click, whoosh, pop, ding, typing
```
