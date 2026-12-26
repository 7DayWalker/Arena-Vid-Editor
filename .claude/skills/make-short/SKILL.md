---
name: make-short
description: Turn a finished edit into a vertical 9:16 YouTube Short of 30-45 seconds with big word-by-word captions in the creator's style, rendered with HyperFrames. Use when the creator says "make a Short", "cut a Short from this", "vertical version", or right after an edit is delivered.
---

# Make a Short from a finished edit

Needs a rendered edit in `videos/<name>/renders/` and its word timings (`videos/<name>/audio/words_tight.json`). Colours and the caption font come from `brand/design.json`.

## Steps
1. `python tools/make_short.py videos/<name> pick` lists up to 6 windows of 30-45 s that start and end on a full sentence, busiest (most visual changes per second) first, with their words.
2. Pick the best one **by what is said**: the first line hooks on its own (a result, a surprise or a problem), it makes sense without the rest of the video, and it ends on a payoff. "Busiest" only breaks ties. Tell the creator your pick and the runner-up in one message, for example: *"I'd use 1:12-1:51 ("I cut a 20-minute edit to 3 minutes..."), or 4:02-4:38. Go?"*
3. `python tools/make_short.py videos/<name> build START END`
   - Leave the default for screens and graphics: the edit sits full width with the captions under it.
   - Add `--crop` for a talking head that should fill the frame (it cuts the sides off 16:9 graphics).
   - `--render file.mp4` picks a render; by default it takes the newest one in `renders/`.
4. Render: `cd videos/<name>/short && npx hyperframes check && npx hyperframes render . -o ../renders/<name>_short_v01.mp4`. Never overwrite a render: v02, v03.
5. Before handing it over, grab 3 frames (start, middle, end) and check: nothing important is covered and it doesn't start or end mid-word. The captions are placed inside YouTube Shorts' safe area (clear of the buttons on the right and the title at the bottom). `hyperframes check` may still warn about TikTok's narrower right edge, and "line_unread" on fast caption groups: both are expected for a YouTube Short.

## Rules
- Captions are the creator's exact words (they come from the transcript), up to 3 words at a time, the word being said in the accent colour.
- The Short starts on a sentence and ends on a full sentence.
- No new graphics and one render (it reuses the finished edit).
