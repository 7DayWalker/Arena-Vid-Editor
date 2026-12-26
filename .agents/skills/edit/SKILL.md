---
name: edit
description: Edit a long YouTube video (or a reel) in code from the creator's voiceover - word screens, website and app screens with markers, b-roll, GIFs and memes, versus cards, bars, gauges, flows, node diagrams, maps, re-created chats and terminals - in their own design system, rendered with HyperFrames. Use when the creator says "edit this video", "make the edit", "build the video", or drops a voiceover and assets for a new video.
---

# Edit a video

Engine: [HyperFrames](https://github.com/heygen-com/hyperframes) (HTML → MP4, run with `npx hyperframes`). The kit in `tools/edit_kit/` writes the HyperFrames project by default; only invent a new custom motion graphic (as a new kind in `tools/edit_kit/kinds.py`, using `theme.py` tokens) when the existing kinds in `KINDS.md` genuinely don't fit the beat (never in free-plan mode, unless the creator asks). HyperFrames, its Chrome and its own skills are checked and installed by the kit's setup script (`setup-macos.sh` / `setup-windows.ps1`), which asks the creator before installing anything. If `npx hyperframes` or its skills are missing, ask the creator to run the setup script; never install them yourself. With earshot installed, use it to pick sound effects and check the final mix.

## Before anything
1. **Design system check.** If `brand/design.json` doesn't exist, first look for a brand they already made elsewhere in the project (the "find a brand they already made" steps in the `design-system` skill). If one is found, import it and carry on with the edit; never ask them to do the grill again. Only if nothing is found, stop and suggest it before editing: *"You don't have a design system yet, so this edit would use the kit's neutral default look (off-white, black text, one blue accent). Want your own first? Paste 3 YouTube videos whose style you like and I'll copy it (about 5 minutes, no questions), or I can ask you questions instead (about 10 minutes)."* Then:
   - **3 links** → run the `copy-style` skill, then come back to the edit.
   - **Questions** → run the `design-system` skill, then come back to the edit.
   - **No** → edit in the neutral default (`build.py` uses it automatically) and remind them once at the end that `build my design system` makes it theirs.
   With a design system, every colour and font comes from it.
   Check `sfx/` has a file for each sound the shots use; if some are missing, tell the creator before building (the edit would have no sound there).
2. Read the script and ask what's unclear (which screen a line means, which file, what text). Never guess: ask with options.
3. **Ask about GIFs & b-roll:** Explicitly ask the creator if they want to add GIFs or b-roll for punchlines and mood. Either let them drop their own files in `assets/`, or offer to find/fetch royalty-free clips (only with their go-ahead, and only media they have the rights to). Gather all remaining assets with them (screenshots, screen recordings, logos).
4. **Free plan?** On Antigravity's free plan (or when the creator says to save quota), use free-plan mode below, and ask the questions from steps 2 and 3 in one message.

## Free-plan mode
Antigravity's free plan has a weekly quota based on agent work: every render, rebuild, re-read and frame you look at spends it. So:
- **Offer a short test edit first** on a new video or a new style. After the storyboard, render only the first section (about the first minute): `ONLY=part1 python tools/edit_kit/build.py videos/<name>` (Windows PowerShell: `$env:ONLY="part1"; python tools\edit_kit\build.py videos\<name>`; use the first name in `SECTIONS` if shots.py sets its own), then render as usual. Once the creator likes it, run `build.py` again without `ONLY` and render the full video.
- **Built-in shot kinds only** (`tools/edit_kit/KINDS.md`). No new custom kinds or animations unless the creator asks for one.
- **Always storyboard before rendering**, even for a small change, and fix things on the storyboard, not by re-rendering.
- **Render once per version**: one render after the creator says go, then the checks. No "quick render to see".
- **Check smart**: run scene detection and `final_check.py`, then grab frames only at unplanned cuts, at the edges of your source clips, and on one frame per diagram or marked screen.
- **Batch**: collect all of the creator's notes, apply them in one rebuild and one storyboard.

## Steps
1. `python tools/edit_kit/new_video.py videos/<name>` → put the voiceover in `audio/voice.mp3`, files in `assets/`.
2. Word timings: `cd videos/<name>/audio && python ../../../tools/transcribe.py voice.mp3 ../script.txt`, then `python ../../../tools/tighten.py` (cuts long pauses, evens loudness).
3. Write `videos/<name>/shots.py`: one shot per visual change, kinds and options in `tools/edit_kit/KINDS.md`.
4. `python tools/edit_kit/build.py videos/<name>`: read its warnings and fix them.
5. **Beat plan first:** `python tools/edit_kit/storyboard.py videos/<name>` and show the creator `storyboard/storyboard.jpg` (one still per shot with its words). Wait for their go. Change shots they flag, rebuild, show again.
6. Render: `cd videos/<name>/project && npx hyperframes check && npx hyperframes render . -o ../renders/<name>_v01.mp4`. Never overwrite a render: bump v02, v03.
7. **Check the render yourself before showing it:**
   - Run scene detection (`ffmpeg -i <render.mp4> -vf "select='gt(scene,0.25)',showinfo" -f null -`) vs your planned cuts so no unplanned cuts slip in.
   - Grab frames `±0.06 s` at **every** cut and source-clip edge (not just a 1 fps contact sheet) to catch OBS/pop-ups, taskbars, browser chrome, or white frames.
   - Grab a frame on **every** boxed text, labeled diagram, and highlight/marker to verify nothing overlaps, text fits centered in its box, and every highlight sits on its exact target.
   - Run `python tools/edit_kit/final_check.py videos/<name> videos/<name>/renders/<name>_v01.mp4` (re-transcribes the render: no sound may hide a word; prints loudness). Fix, re-render, then hand it over with what changed.

## Default rules (the creator can change any of them in brand/design.md)
**Pace and structure**
- Something new on screen every 2-3 s. No dead time, no shot over ~4.5 s unless it's a screen recording that shows an action.
- Show the first real result or payoff by ~0:15. Keep drawn explainer scenes short (under ~3 s) and hand over to real visuals or recordings.
- Don't repeat the same block or motion graphic multiple times in a video (e.g. text chips, the same chart, or the same diagram layout). Vary per beat, and only repeat a graphic when it's necessary to track progress (like a step-by-step map or roadmap). No chip-only screens on an empty background.
- A new beat in the voice gets a new visual. Reveals wait for the voice: every graphic lands on its word (the kit snaps to word onsets).
- Visuals are literal: show the exact thing the line says (the real page, the real app, the real number). Only real names, dates and numbers on screen.
- On-screen text uses the creator's exact script words, never a paraphrase. Big-word screens are rare (3-4 per video).
- The hook shows the result or the problem in the first seconds. No intro card.

**Layout and clean frames**
- Nothing overlaps: no text, label, or icon may sit on top of or under another element (a node, line, card, cursor, or frame edge). Leave clear space around every label.
- Text always fits its box, centered: every label, pill, button, and card holds its whole text with even padding. Size boxes from the text, never a fixed width that text can outgrow.
- Keep text above the bottom 30% of the frame (`y <= 760` on 1920×1080) so the YouTube player bar never covers it.
- Never show taskbars, OBS/Snipping Tool pop-ups, account choosers, emails, or bookmarks bars. Crop browser chrome off.

**Screens**
- Show whole windows, not tight crops. One smooth zoom in, hold, zoom out per shot, never slow drifting zooms.
- No zoom unless it lands on the exact prompt, button, or text being said (and keep the whole target in frame).
- Screenshots stay still unless a move is planned.
- One marker per screen, only on the exact thing the line names.
- Mix framed and full screen: framed when an action must read, full screen for mood.

**B-roll, GIFs, memes**
- No text on b-roll: full-screen b-roll plays clean, with no captions, stamps or labels on top. If a line needs words on screen, give it its own shot.
- B-roll full screen unless the quality suffers. The same clip at most twice per video (another angle counts as new).
- GIFs sit straight (no 3D tilt). Never stretch a short GIF to fill a slot: chain another one.
- Captions under memes use the creator's words.

**Explainers**
- Never the same chart type in two shots in a row. Bars and meters: real numbers only.
- Diagrams show only what the line says; one idea per diagram.
- Maps: the hub shows the whole video with the current item in focus; give other levels their own layout (flow, nodes).

**Sound**
- Follow the music rule in `brand/design.md`.
- A sound only where something visibly changes, under the voice, one at a time, never stacked (the kit enforces a 0.35 s gap). Only the creator's own files in `sfx/` (names: click, whoosh, pop, ding, typing, error, hit, boom, scratch).

**Never**
- Flashy preset transitions (spins, glitches, star wipes), shaky cam, flashing, more than one animated element entering at once.
- Clips cut from another creator's video.

## After the creator's notes
Write each note they give as a dated rule in `brand/design.md` (so the next edit starts with it), then rebuild only what changed.

## After the final render
Offer a vertical Short from it in one line ("Want a 30-45 s Short from this?"). On yes, run the `make-short` skill.
