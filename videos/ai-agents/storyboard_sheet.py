"""Contact-sheet storyboard for the ai-agents edit.

No Chrome in this sandbox, so `hyperframes snapshot` cannot rasterise real frames. This draws the
plan straight from shots.py + shot_times.json with Pillow: one cell per shot, in order, with its
timecode, kind, the words that land on screen and the line of narration it is pinned to.
"""

import importlib.util
import json
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
BG, PANEL, TEXT, DIM = (10, 13, 14), (22, 26, 29), (247, 247, 245), (150, 156, 160)
ACCENT, GOLD, RED = (74, 123, 214), (222, 178, 92), (214, 96, 96)

F_BOLD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 19)
F_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
F_MONO = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 11)
F_HEAD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)

CW, CH, GAP, COLS = 360, 202, 10, 6


def load_shots():
    spec = importlib.util.spec_from_file_location("shots", ROOT / "shots.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tc(t):
    return "%d:%02d" % (int(t) // 60, int(t) % 60)


def describe(s, mod):
    k = s["kind"]
    if k == "words":
        return [" ".join(w) for w in s.get("lines", [])], []
    if k == "chips":
        return [i[0] for i in s.get("items", [])], []
    if k == "flow":
        return [i[1] for i in s.get("items", [])], []
    if k == "nodes":
        return [i[0] for i in s.get("items", [])], []
    if k == "cards":
        return [s.get("title", "")] + [i[2] for i in s.get("items", [])], []
    if k == "hub":
        return [mod.HUBLABEL.upper()], [r[1] for r in mod.REPOS]
    if k == "card":
        n = s.get("n", 0)
        return [mod.REPOS[n][1]], [mod.REPOS[n][2]]
    if k == "chapter":
        return [s.get("no", "") + "  " + s.get("name", "")], [s.get("sub", "")]
    if k in ("term", "chat"):
        return [s.get("title", "")] + [l[1] for l in s.get("lines", [])], []
    if k == "receipt":
        return [s.get("head", "")] + [l[1] for l in s.get("lines", [])], [s.get("total", "")]
    if k == "bars2":
        return [s.get("title", "")], ["%s  vs  %s" % (s["a"][0], s["b"][0])]
    if k in ("gauge", "meter"):
        return [s.get("label", "")], [k.upper()]
    if k == "prompts":
        return [s.get("label", "")], ["%d prompts" % s.get("n", 0)]
    if k == "file":
        return [mod.FILES[s["file"]][0]], []
    if k == "filecard":
        return [s.get("title", "")] + [l[1] for l in s.get("lines", [])], []
    if k == "sketch":
        return [c[0] for c in s.get("chips", [])], [s.get("ui", "")]
    if k == "pick2":
        return [s["left"][0], s["right"][0]], []
    if k == "strike2":
        return [s.get("old", "")], ["-> " + s.get("new", "")]
    if k == "webvideo":
        return [s.get("top", "")], [s.get("bottom", "")]
    if k == "tracks":
        return [r[0] for r in s.get("rows", [])], ["async"]
    if k == "subscribe":
        return ["SUBSCRIBE"], [s.get("hint", "")]
    return [k.upper()], []


def main():
    mod = load_shots()
    tf = ROOT / "storyboard" / "shot_times.json"
    times = json.loads(tf.read_text() if tf.exists() else (ROOT / "shot_times.json").read_text())
    shots = mod.SHOTS
    rows = (len(shots) + COLS - 1) // COLS
    W = COLS * CW + (COLS + 1) * GAP
    H = 150 + rows * (CH + GAP) + GAP
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((GAP * 2, 34), "AI AGENTS / GOOGLE ANTIGRAVITY", font=F_HEAD, fill=TEXT)
    total = times[-1]["e"]
    d.text((GAP * 2, 74), "%d shots  /  %s total  /  %.2f s average hold" % (len(shots), tc(total), total / len(shots)),
           font=F_SMALL, fill=DIM)
    d.rectangle([0, 118, W, 121], fill=ACCENT)

    for i, s in enumerate(shots):
        col, row = i % COLS, i // COLS
        x = GAP + col * (CW + GAP)
        y = 150 + row * (CH + GAP)
        dur = times[i]["e"] - times[i]["t"]
        d.rectangle([x, y, x + CW, y + CH], fill=PANEL, outline=(40, 46, 50))
        d.text((x + 10, y + 8), "%02d  %s  %.1fs" % (i + 1, tc(times[i]["t"]), dur), font=F_MONO,
               fill=RED if dur > 4.5 else DIM)
        d.text((x + CW - 10 - d.textlength(s["kind"].upper(), font=F_MONO), y + 8), s["kind"].upper(),
               font=F_MONO, fill=ACCENT)
        titles, subs = describe(s, mod)
        lines = []
        for line in [l for l in titles if l][:3]:
            lines.extend(textwrap.wrap(str(line).upper(), 26)[:2])
        yy = y + 34
        for line in lines[:4]:
            d.text((x + 10, yy), line, font=F_BOLD, fill=GOLD if line.startswith("->") else TEXT)
            yy += 22
        for sub in [l for l in subs if l][:2]:
            d.text((x + 10, yy), textwrap.wrap(str(sub).upper(), 34)[0], font=F_SMALL, fill=GOLD)
            yy += 16
        spoken = textwrap.wrap('"' + s["at"] + '"', 52)[:2]
        sy = y + CH - 12 - 13 * len(spoken)
        for line in spoken:
            d.text((x + 10, sy), line, font=F_MONO, fill=DIM)
            sy += 13

    out = ROOT / "storyboard"
    out.mkdir(exist_ok=True)
    path = out / "storyboard_sheet.jpg"
    img.save(path, quality=88)
    print("wrote %s  (%d x %d, %d shots)" % (path, W, H, len(shots)))


if __name__ == "__main__":
    main()
