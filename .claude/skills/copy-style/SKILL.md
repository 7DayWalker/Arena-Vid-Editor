---
name: copy-style
description: Copy the editing style of 3 YouTube videos the creator picks into brand/design.md and brand/design.json, with no design questions - cut rhythm and pacing, colours, fonts, captions, zooms, transitions and when sound effects hit. Style only, never their footage, logos, faces or intros. Use when the creator pastes YouTube links (or video files) and says "copy this style", "make my videos look like these", "use these as my style", or wants a design system without answering questions.
---

# Copy a style from 3 videos

The creator pastes 3 YouTube links. You measure what the 3 have in common and save it as their design system, which `design-system`, `edit` and `make-short` then use. **Ask no design questions**: the videos are the answers.

## Rules
- **Style only.** Never put their footage, frames, logos, faces, channel names, intros or music into an edit. The frames in `research/style/` are only for looking, and stay on this computer.
- The measured numbers win over your impression. Judge by eye only what a script can't measure: fonts, captions, text style.
- One question at most: if `brand/design.json` already exists, ask whether to replace it (the old one is backed up) or keep it.

## Steps
1. From the kit folder, run one command (use the kit's Python, see the rules file):
   `python tools/copy_style.py "URL1" "URL2" "URL3"`
   - It downloads the first 4 minutes of each video (`--minutes 6` for more), finds every cut, saves a frame at each cut, measures colours, pace, zooms, punch-ins, transitions, sound effects on cuts and a music bed, writes `brand/design.json` + `brand/design.md`, and deletes the downloads.
   - Already a design in `brand/`? It writes to `research/style/` instead and changes nothing. If the creator says replace, run it again with `--force`.
   - YouTube answered 429 (too many requests)? The script waits 60 s and tries once more on its own. If it still fails, tell the creator YouTube is rate-limiting this computer and offer two ways on: wait a few minutes and run again, or download the 3 videos themselves and pass the file paths instead of the links.
2. Open `research/style/contact_1.jpg`, `contact_2.jpg` and `contact_3.jpg` (one frame per cut, with its time). From them decide only:
   - **Fonts:** the closest free Google Font for the big titles and for body text (heavy geometric sans → Montserrat Black; tall condensed → Anton or Bebas Neue; rounded → Nunito Black; clean UI sans → Inter). A mono font only if they show code or terminals.
   - **Captions:** on or off; if on, `bottom` or `top`, and the size on a 1080p frame (`caption_size`, about 48-80).
   - **Text style** on big words: flat, outline, shadow, gradient or a highlight box.
   - **Colours:** if the measured background is clearly a face, a room or a screen recording rather than a design colour, use the next design colour from "Other colours seen" in design.md.
3. Edit `brand/design.json`: only `font_title`, `font_body`, `font_mono`, `caption_size`, `caption_position` (and a colour if step 2 found one wrong). Keep the kit's keys exactly, add none. In `brand/design.md`, fix the lines marked `CHECK` (and drop the word), and add one "Text style" line under Look.
4. If `design.json` lists sounds in `sfx`, list which files are still missing from `sfx/` (names in `sfx/README.md`). Never download sounds without asking.
5. Tell the creator in one short message: the result (colours, fonts, pace, zooms, transitions, sound, captions) and which sound files are missing. No questions. Their notes later become dated rules in `brand/design.md`.

## What the numbers mean
| In design.md | How it's measured |
|---|---|
| Pace, `max_hold` | Every visual change from ffmpeg scene scores: hard cuts, plus graphics popping in on a still page (a jump far above the local motion level). Median gap between changes; `max_hold` = the gap 90% stay under. Hard cuts are also counted on their own |
| Colours | Colour areas over every cut frame, each video weighted the same: biggest = background, highest contrast in most frames = text, most-used strong colour = accent |
| Zoom, punch-in | Start vs end frame of each shot (zoom inside a shot), and the frames either side of each cut (punch-in) |
| Transitions | Hard cuts vs runs of gradual change (dissolves, fades); rough, scrolling can look like a fade |
| Sound effects | Share of cuts with a sharp sound within 0.12 s, against the same check at random moments |
| Music bed | How loud the quietest 10% of the audio is: music never lets it go quiet |

The full numbers per video are in `research/style/style_report.json`.
