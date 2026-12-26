"""Fallback frame renderer for when HyperFrames cannot screenshot (no Chrome in the sandbox).

Stuff a video folder that already has shots.py + shot_times.json + audio/words*.json and this
writes out.mp4 straight from the plan: every element arrives on its cue word, narration runs as
key-phrase captions, colours and caption size come from brand/design.json.

HyperFrames renders by screenshotting a headless Chrome, and this sandbox has no Chrome
(headless-shell downloads are blocked). So this script rasterises the same shot plan itself:

  shots.py (what is on screen)  +  audio/words_tight.json (when each word is spoken)
  +  brand/design.json (colours, fonts, caption size, caption position)

Every element appears on its cue word, fades up from the background colour (which is how you
get a fade on a flat background without alpha compositing), and the narration runs as key-phrase
captions at the top, 56 px, with the live word in the accent pill - the caption treatment from
brand/design.md.

    python render_frames.py                 # render to out.mp4 (needs ffmpeg)
    python render_frames.py --fps 30 --bench 60
"""

import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

if len(sys.argv) < 2 or sys.argv[1].startswith("--"):
    sys.exit("usage: python tools/edit_kit/render_pillow.py <video folder> [--fps 30] [--bench N]")
ROOT = Path(sys.argv[1]).resolve()
REPO = Path(__file__).resolve().parents[2]

NUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
       "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12"}


def norm(w):
    w = re.sub(r"[^a-z0-9]", "", w.lower())
    return NUM.get(w, w)


def load_design():
    d = json.loads((REPO / "brand" / "design.json").read_text())
    hexc = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    return {"bg": hexc(d["background"]), "text": hexc(d["text"]), "accent": hexc(d["accent"]),
            "cap_size": d.get("caption_size", 56), "cap_pos": d.get("caption_position", "top")}


D = load_design()
BG, TEXT, ACCENT = D["bg"], D["text"], D["accent"]
DIM = (207, 210, 207)
FAINT = (146, 148, 145)
LINE = (46, 46, 48)
RED = (224, 96, 92)
ACCENT_HI = (74, 123, 214)     # accent lifted for thin strokes on near-black
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

_cache = {}


def font(size, mono=False, bold=True):
    key = (size, mono, bold)
    if key not in _cache:
        path = MONO_BOLD if (mono and bold) else MONO_PATH if mono else FONT_PATH
        _cache[key] = ImageFont.truetype(path, size)
    return _cache[key]


def lerp(c, a, bg=BG):
    return tuple(int(bg[i] + (c[i] - bg[i]) * a) for i in range(3))


class Cues:
    """When was each word said (tightened timeline)."""

    def __init__(self, path):
        self.words = [(norm(w["w"]), w["w"], w["s"], w["e"])
                      for seg in json.loads(Path(path).read_text()) for w in seg["words"]]

    def phrase(self, text, t0, t1):
        """Start time of `text` said inside [t0, t1), else t0."""
        want = "".join(norm(p) for p in text.split())
        if not want:
            return t0
        for i, (_, _, s, e) in enumerate(self.words):
            if s < t0 - 0.01 or s >= t1:
                continue
            got = ""
            for j in range(i, min(i + 18, len(self.words))):
                got += self.words[j][0]
                if got == want:
                    return self.words[i][1 + 1]
                if not want.startswith(got):
                    break
        return t0


def wrap(d, text, fnt, maxw):
    out, line = [], ""
    for word in str(text).split():
        cand = (line + " " + word).strip()
        if d.textlength(cand, font=fnt) <= maxw or not line:
            line = cand
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out


class Renderer:
    def background(self, w, h):
        """Flat near-black with a faint dot grid: a little texture so type does not float in a void."""
        bg = Image.new("RGB", (w, h), BG)
        d = ImageDraw.Draw(bg)
        for y in range(24, h, 48):
            for x in range(24, w, 48):
                d.point((x, y), fill=(20, 24, 26))
                d.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(20, 24, 26))
        return bg

    def __init__(self, w=1920, h=1080, fps=30):
        self.w, self.h, self.fps = w, h, fps
        self.img = Image.new("RGB", (w, h), BG)
        self.d = ImageDraw.Draw(self.img)
        self.bgimg = self.background(w, h)
        spec = importlib.util.spec_from_file_location("shots", ROOT / "shots.py")
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.shots = self.mod.SHOTS
        times = json.loads((ROOT / "shot_times.json").read_text())
        self.times = [(s["t"], s["e"]) for s in times]
        self.total = self.times[-1][1]
        self.cues = Cues(ROOT / "audio" / "words_tight.json")
        self.items = [self.plan(i) for i in range(len(self.shots))]
        self.sections = []
        for n, sh in enumerate(self.shots):
            if sh["kind"] == "chapter":
                self.sections.append((self.times[n][0], "%s  %s" % (sh.get("no", ""), sh.get("name", ""))))
        self.caps = self.captions()

    # ---- per-shot plan: which text appears when
    def plan(self, i):
        s, (t0, t1) = self.shots[i], self.times[i]
        k = s["kind"]
        out = []
        if k == "words":
            for n, line in enumerate(s.get("lines", [])):
                out.append((n, " ".join(line), t0 + 0.05 * n))
        elif k in ("chips",):
            for n, it in enumerate(s.get("items", [])):
                out.append((n, it[0], self.cues.phrase(it[2], t0, t1)))
        elif k == "flow":
            for n, it in enumerate(s.get("items", [])):
                out.append((n, it[1], self.cues.phrase(it[2], t0, t1)))
        elif k == "nodes":
            for n, it in enumerate(s.get("items", [])):
                out.append((n, it[0], self.cues.phrase(it[3], t0, t1)))
        elif k == "cards":
            for n, it in enumerate(s.get("items", [])):
                out.append((n, it[2], self.cues.phrase(it[3], t0, t1)))
        elif k in ("term", "chat"):
            for n, it in enumerate(s.get("lines", [])):
                out.append((n, it[1], self.cues.phrase(it[2], t0, t1) if len(it) > 2 and it[2] else t0 + 0.08 * n))
        elif k == "receipt":
            for n, it in enumerate(s.get("lines", [])):
                out.append((n, it[1], self.cues.phrase(it[2], t0, t1)))
        elif k == "strike2":
            out = [(0, s.get("old", ""), t0), (1, s.get("new", ""), self.cues.phrase(s.get("new_at") or s.get("new", ""), t0, t1))]
        elif k == "pick2":
            out = [(0, s["left"][0], self.cues.phrase(s["left"][2], t0, t1)),
                   (1, s["right"][0], self.cues.phrase(s["right"][2], t0, t1))]
        elif k == "bars2":
            out = [(0, s["a"][0], t0), (1, s["b"][0], self.cues.phrase(s.get("b_at", ""), t0, t1))]
        elif k == "filecard":
            for n, it in enumerate(s.get("lines", [])):
                out.append((n, it[1], t0 + 0.1 * n))
        elif k == "sketch":
            for n, it in enumerate(s.get("chips", [])):
                out.append((n, it[0], self.cues.phrase(it[2], t0, t1)))
        if out:
            out[0] = (out[0][0], out[0][1], t0)
        return out

    # ---- narration captions: short key phrases, top of frame
    def captions(self):
        caps, cur, start = [], [], None
        for (nw, w, s, e) in self.cues.words:
            if start is None:
                start = s
            cur.append((w, s, e))
            joined = " ".join(c[0] for c in cur)
            if len(joined) > 42 or w.endswith(".") or len(cur) >= 7:
                caps.append({"start": start, "end": e, "words": cur})
                cur, start = [], None
        if cur:
            caps.append({"start": start, "end": cur[-1][2], "words": cur})
        return caps

    def cap_at(self, t):
        lo, hi = 0, len(self.caps) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            c = self.caps[mid]
            if t < c["start"]:
                hi = mid - 1
            elif t > c["end"] + 0.35:
                lo = mid + 1
            else:
                return c
        return None

    # ---- drawing helpers
    def text(self, xy, s, fnt, colour, a=1.0, rise=16):
        if a <= 0.02:
            return
        x, y = xy[0], xy[1] + (1 - a) * rise
        self.d.text((x, y), s, font=fnt, fill=lerp(colour, a))

    def pill(self, xy, s, fnt, fg, bg, a=1.0, pad=(18, 8)):
        if a <= 0.02:
            return 0
        wpx = self.d.textlength(s, font=fnt)
        hpx = fnt.size * 1.32
        x, y = xy
        self.d.rounded_rectangle([x, y, x + wpx + pad[0] * 2, y + hpx + pad[1]],
                                 radius=6, fill=lerp(bg, a))
        self.d.text((x + pad[0], y + pad[1] / 2), s, font=fnt, fill=lerp(fg, a))
        return wpx + pad[0] * 2

    def bar(self, x, y, w, h, frac, colour, a=1.0):
        self.d.rectangle([x, y, x + w, y + h], fill=lerp(LINE, a))
        self.d.rectangle([x, y, x + max(2, w * frac), y + h], fill=lerp(colour, a))

    def caption(self, t, i=None):
        if i is not None and self.redundant(i, t):
            return
        c = self.cap_at(t)
        if not c:
            return
        a = min(1.0, max(0.0, (t - c["start"]) / 0.12))
        if a <= 0.02:
            return
        fnt = font(D["cap_size"])
        lines, cur = [], []
        for wd in c["words"]:
            cur.append(wd)
            if self.d.textlength(" ".join(x[0] for x in cur), font=fnt) > self.w - 220:
                lines.append(cur[:-1])
                cur = [wd]
        if cur:
            lines.append(cur)
        y = 46
        for lw in lines[:2]:
            x = 96
            for (word, s0, e0) in lw:
                txt = word.upper()
                wpx = self.d.textlength(txt, font=fnt)
                if s0 <= t <= e0:
                    self.d.rounded_rectangle([x - 12, y - 8, x + wpx + 12, y + fnt.size * 1.22],
                                             radius=6, fill=lerp(ACCENT, a))
                    self.d.text((x, y), txt, font=fnt, fill=lerp(TEXT, a))
                else:
                    self.d.text((x, y), txt, font=fnt, fill=lerp(DIM, 0.8 * a))
                x += wpx + self.d.textlength(" ", font=fnt)
            y += int(fnt.size * 1.3)

    def shot_text(self, i):
        """Everything this shot puts on screen, as one string."""
        s, k = self.shots[i], self.shots[i]["kind"]
        parts = []
        for key in ("label", "title", "name", "head", "top", "bottom", "hint"):
            if s.get(key):
                parts.append(s[key])
        for it in s.get("items", []):
            if isinstance(it, (list, tuple)):
                if k == "cards" and len(it) > 2:
                    parts.extend([it[2], it[3] if len(it) > 3 else ""])
                elif k == "flow" and len(it) > 1:
                    parts.append(it[1])
                else:
                    parts.append(it[0])
        for ln in s.get("lines", []):
            if isinstance(ln, (list, tuple)):
                parts.append(ln[1] if len(ln) > 1 else ln[0])
            else:
                parts.append(" ".join(ln) if isinstance(ln, list) else str(ln))
        for it in s.get("chips", []) + s.get("marks", []):
            if isinstance(it, (list, tuple)):
                parts.append(str(it[0]))
        if s["kind"] == "card":
            parts.append(self.mod.REPOS[s.get("n", 0)][1])
        if s["kind"] == "hub":
            parts.extend(r[1] for r in self.mod.REPOS)
        return " ".join(str(x) for x in parts if x)

    def redundant(self, i, t):
        """True when the on-screen graphic already carries this caption's words."""
        c = self.cap_at(t)
        if not c:
            return False
        cap = {norm(w) for (w, _, _) in c["words"] if norm(w)}
        if not cap:
            return False
        label = self.shot_text(i)
        lab = {norm(x) for x in label.split() if norm(x)}
        if len(lab) < 4:
            return False
        return len(lab & cap) / len(lab) >= 0.7

    def chrome(self, t):
        self.d.rectangle([0, 0, self.w, 4], fill=lerp(ACCENT, 1))
        frac = t / self.total
        self.d.rectangle([0, self.h - 4, int(self.w * frac), self.h], fill=lerp(ACCENT_HI, 1))
        self.text((96, self.h - 56), "AI AGENTS  /  GOOGLE ANTIGRAVITY", font(22, mono=True), FAINT, 0.85, rise=0)
        cur = [name for (st, name) in self.sections if st <= t]
        if cur:
            self.text((96, self.h - 96), cur[-1], font(24, mono=True), ACCENT_HI, 0.9, rise=0)
        mins, secs = int(t) // 60, int(t) % 60
        label = "%d:%02d / %d:%02d" % (mins, secs, int(self.total) // 60, int(self.total) % 60)
        fnt = font(22, mono=True)
        self.text((self.w - 96 - self.d.textlength(label, font=fnt), self.h - 56), label, fnt, FAINT, 0.85, rise=0)

    # ---- the shot itself
    CA_TOP, CA_H = 252, 678

    def body(self, i, t):
        s, (t0, t1) = self.shots[i], self.times[i]
        k = s["kind"]
        items = self.items[i]
        cx = 96
        full = self.w - 2 * cx

        def alpha(cue):
            return min(1.0, max(0.0, (t - cue + 0.1) / 0.16))

        def centre(h):
            return self.CA_TOP + max(0, (self.CA_H - h)) / 2

        if k == "words":
            y = centre(152 * len(items))
            hl = {w.upper() for w in s.get("gold", set())}
            for n, txt, cue in items:
                a, x = alpha(cue), cx
                fnt = font(116)
                for word in txt.split():
                    wpx = self.d.textlength(word + " ", font=fnt)
                    if word.upper().strip(",!?") in hl:
                        self.pill((x, y), word, fnt, TEXT, ACCENT, a, pad=(16, 12))
                    else:
                        self.text((x, y), word, fnt, TEXT, a)
                    x += wpx
                y += 152
            return

        if k == "chapter":
            y = centre(430)
            a = alpha(t0)
            self.text((cx, y), s.get("no", ""), font(150, mono=True), ACCENT_HI, a)
            self.text((cx, y + 165), s.get("name", ""), font(100), TEXT, a)
            self.d.rectangle([cx, y + 305, cx + 220, y + 313], fill=lerp(ACCENT_HI, a))
            self.text((cx, y + 345), s.get("sub", ""), font(44), DIM, alpha(t0 + 0.18))
            return

        if k == "chips":
            fnt = font(88 if len(items) == 1 else 74 if len(items) == 2 else 64)
            wrapped = [wrap(self.d, txt, fnt, full - 90)[:2] for (_, txt, _) in items]
            step = int(fnt.size * 1.26) + 6
            h = sum(step * len(wr) + 34 for wr in wrapped)
            y = centre(h)
            for n, (num, txt, cue) in enumerate(items):
                a = alpha(cue)
                colour = RED if s["items"][n][1] == "red" else TEXT
                self.d.rounded_rectangle([cx, y + 16, cx + 26, y + 42], radius=4, fill=lerp(ACCENT_HI, a))
                for ln in wrapped[n]:
                    self.text((cx + 56, y), ln, fnt, colour, a)
                    y += step
                y += 34
            return

        if k == "flow":
            h = sum(96 + (74 if n else 0) for n, _ in enumerate(items))
            y = centre(h)
            for n, txt, cue in items:
                a = alpha(cue)
                if n:
                    self.text((cx, y), "\u2193", font(48), ACCENT_HI, a)
                    y += 74
                self.text((cx + 66, y), txt, font(84 if len(items) == 1 else 60), TEXT, a)
                y += 96
            return

        if k == "nodes":
            for n in range(1, len(items)):
                a = alpha(items[n][2])
                p0, p1 = s["items"][n - 1], s["items"][n]
                midy = (p0[2] + p1[2]) / 2
                col = lerp(LINE, a)
                self.d.line([p0[1], p0[2] + 40, p0[1], midy], fill=col, width=3)
                self.d.line([p0[1], midy, p1[1], midy], fill=col, width=3)
                self.d.line([p1[1], midy, p1[1], p1[2] - 40], fill=col, width=3)
            for n, txt, cue in items:
                a = alpha(cue)
                x, y = s["items"][n][1], s["items"][n][2]
                fnt = font(38)
                lines = wrap(self.d, txt, fnt, 420)[:2]
                bw = max(self.d.textlength(ln, font=fnt) for ln in lines) + 56
                bh = len(lines) * 50 + 40
                self.d.rounded_rectangle([x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2], radius=10,
                                         outline=lerp(ACCENT_HI, a), width=3)
                yy = y - bh / 2 + 20
                for ln in lines:
                    self.text((x - self.d.textlength(ln, font=fnt) / 2, yy), ln, fnt, TEXT, a)
                    yy += 50
            return

        if k in ("cards", "card", "hub"):
            return self.body_cards(i, t)

        if k in ("term", "chat"):
            a0 = alpha(t0)
            fnt = font(34, mono=True)
            h = 100 + 64 * len(items)
            y0 = centre(h)
            self.d.rounded_rectangle([cx, y0, cx + full, y0 + h], radius=12,
                                     fill=lerp((20, 24, 26), a0), outline=lerp(LINE, a0), width=2)
            self.text((cx + 30, y0 + 26), s.get("title", ""), font(28, mono=True), FAINT, a0)
            y = y0 + 86
            for n, txt, cue in items:
                a = alpha(cue)
                pre = "$ " if n == 0 else ("  " if k == "term" else "")
                self.text((cx + 30, y), pre + txt, fnt, TEXT if n == 0 else DIM, a)
                y += 64
            return

        if k == "receipt":
            h = 120 + 74 * len(items) + 100
            y = centre(h)
            self.text((cx, y), s.get("head", ""), font(64), TEXT, alpha(t0))
            y += 120
            for n, txt, cue in items:
                a = alpha(cue)
                self.text((cx, y), txt, font(40), DIM, a)
                dots = "." * max(4, int((full - 520) / 14))
                self.text((cx + 520, y + 10), dots, font(30, mono=True), LINE, a)
                y += 74
            a2 = alpha(t0 + 0.3)
            self.d.rectangle([cx, y + 22, cx + full, y + 26], fill=lerp(LINE, a2))
            self.text((cx, y + 52), s.get("total", ""), font(52), TEXT, a2)
            return

        if k == "bars2":
            h = 70 + 190 * len(items)
            y = centre(h)
            self.text((cx, y), s.get("title", ""), font(46, mono=True), FAINT, alpha(t0))
            y += 70
            biggest = max(s["a"][1], s["b"][1]) or 1
            for n, txt, cue in items:
                a, val = alpha(cue), s["a" if n == 0 else "b"][1]
                grown = min(1.0, max(0.0, (t - cue) / 0.5))
                self.text((cx, y), txt, font(52), TEXT if n == 0 else DIM, a)
                self.bar(cx, y + 66, full, 26, (val / biggest) * grown, ACCENT_HI if n else TEXT, a)
                y += 190
            return

        if k in ("gauge", "meter"):
            h = 300
            y = centre(h)
            a0 = alpha(t0)
            for ln in wrap(self.d, s.get("label", ""), font(58), full)[:2]:
                self.text((cx, y), ln, font(58), TEXT, a0)
                y += 74
            cue = self.cues.phrase(s.get("at_word", ""), t0, t1) if s.get("at_word") else t0
            grow = min(1.0, max(0.0, (t - cue) / 0.9))
            frac = (grow if k == "gauge" else 1 - grow) * 0.86 + 0.04
            self.bar(cx, y + 60, full, 34, frac, ACCENT_HI, a0)
            return

        if k == "prompts":
            h = 260
            y = centre(h)
            a0 = alpha(t0)
            self.text((cx, y), s.get("label", ""), font(52), TEXT, a0)
            self.bar(cx, y + 130, full, 30, min(1.0, (t - t0) / 2.2) * 0.9, ACCENT_HI, a0)
            self.text((cx, y + 190), "%d prompts in one file" % s.get("n", 0), font(38, mono=True), FAINT, a0)
            return

        if k == "file":
            name, lines = self.mod.FILES[s["file"]]
            a0 = alpha(t0)
            fnt = font(36, mono=True)
            h = 70 * len(lines) + 110
            y0 = centre(h)
            self.d.rounded_rectangle([cx, y0, cx + full, y0 + h], radius=12,
                                     fill=lerp((20, 24, 26), a0), outline=lerp(LINE, a0), width=2)
            self.text((cx + 30, y0 + 26), name, font(28, mono=True), FAINT, a0)
            marks = {m[0]: m[1] for m in s.get("marks", [])}
            y = y0 + 84
            for n, ln in enumerate(lines):
                a = min(1.0, max(0.0, (t - (t0 + 0.08 * n)) / 0.12))
                if n in marks:
                    self.d.rectangle([cx + 14, y - 10, cx + full - 14, y + 46], fill=lerp(ACCENT, a * 0.9))
                self.text((cx + 36, y), ln, fnt, TEXT, a)
                y += 70
            return

        if k == "filecard":
            h = 110 + 92 * len(items)
            y = centre(h)
            self.text((cx, y), s.get("title", ""), font(52), TEXT, alpha(t0))
            y += 110
            for n, txt, cue in items:
                a = alpha(cue)
                self.d.rounded_rectangle([cx, y, cx + 16, y + 44], radius=3, fill=lerp(ACCENT_HI, a))
                self.text((cx + 44, y), txt, font(44), DIM, a)
                y += 92
            return

        if k == "sketch":
            a0 = alpha(t0)
            h = 470
            y0 = centre(h)
            self.d.rounded_rectangle([cx, y0, cx + 900, y0 + h], radius=10, outline=lerp(LINE, a0), width=3)
            self.d.rectangle([cx, y0, cx + 900, y0 + 44], fill=lerp((24, 28, 30), a0))
            self.d.rectangle([cx, y0 + 44, cx + 320, y0 + h], fill=lerp((18, 21, 23), a0))
            for n, txt, cue in items:
                self.text((cx + 960, y0 + 90 + n * 92), txt, font(46), TEXT, alpha(cue))
            return

        if k == "pick2":
            h = 400
            y0 = centre(h)
            half = (self.w - 3 * cx) // 2
            for n, txt, cue in items:
                a = alpha(cue)
                x = cx + n * (half + cx)
                self.d.rounded_rectangle([x, y0, x + half, y0 + h - 30], radius=10, outline=lerp(LINE, a), width=3)
                sub = s["left"][1] if n == 0 else s["right"][1]
                yy = y0 + 46
                for ln in wrap(self.d, txt, font(50), half - 60)[:2]:
                    self.text((x + 30, yy), ln, font(50), TEXT, a)
                    yy += 62
                yy += 16
                for ln in wrap(self.d, sub, font(32), half - 60)[:3]:
                    self.text((x + 30, yy), ln, font(32), DIM, a)
                    yy += 42
            return

        if k == "strike2":
            y = centre(330)
            a0 = alpha(items[0][2])
            old = items[0][1]
            self.text((cx, y), old, font(64), (112, 114, 112), a0)
            wpx = self.d.textlength(old, font=font(64))
            cut = min(1.0, max(0.0, (t - items[1][2]) / 0.25))
            if cut > 0:
                self.d.rectangle([cx, y + 34, cx + wpx * cut, y + 38], fill=lerp(RED, 1))
            if items[1][1]:
                self.text((cx, y + 130), items[1][1], font(74), TEXT, alpha(items[1][2]))
            return

        if k == "webvideo":
            h = 500
            y0 = centre(h)
            a0 = alpha(t0)
            self.d.rounded_rectangle([cx + 100, y0, cx + 100 + 860, y0 + 484], radius=10,
                                     fill=lerp((18, 21, 23), a0), outline=lerp(LINE, a0), width=3)
            cxr, cyr = cx + 100 + 430, y0 + 242
            self.d.ellipse([cxr - 46, cyr - 46, cxr + 46, cyr + 46], fill=lerp(ACCENT, a0))
            self.d.polygon([(cxr - 12, cyr - 22), (cxr + 24, cyr), (cxr - 12, cyr + 22)], fill=lerp(TEXT, a0))
            self.text((cx + 1020, y0 + 90), s.get("top", ""), font(52), TEXT, a0)
            self.text((cx + 1020, y0 + 165), s.get("bottom", ""), font(40), DIM, alpha(t0 + 0.2))
            return

        if k == "tracks":
            rows = s.get("rows", [])
            h = 120 * len(rows) + 80
            y = centre(h)
            for n, (label, tracks) in enumerate(rows):
                a = alpha(t0 + 0.12 * n)
                self.text((cx, y), label, font(40), TEXT, a)
                x0 = cx + 440
                for (_, width, text, hot) in tracks:
                    self.d.rounded_rectangle([x0, y - 6, x0 + width, y + 42], radius=8,
                                             fill=lerp(ACCENT if hot else (30, 36, 40), a))
                    self.text((x0 + 18, y), text, font(28, mono=True), TEXT, a)
                    x0 += width + 24
                y += 120
            self.text((cx, y + 12), "async: nothing blocks while you wait", font(30, mono=True), FAINT, alpha(t0 + 0.4))
            return

        if k == "subscribe":
            y = centre(340)
            a0 = alpha(t0)
            self.text((cx, y), "SUBSCRIBE", font(150), TEXT, a0)
            self.d.rectangle([cx, y + 185, cx + 420, y + 194], fill=lerp(ACCENT_HI, a0))
            self.text((cx, y + 230), s.get("hint", ""), font(44), DIM, alpha(t0 + 0.25))
            return

    def body_cards(self, i, t):
        s, (t0, t1) = self.shots[i], self.times[i]
        k = s["kind"]
        cx, full = 96, self.w - 192

        def alpha(cue):
            return min(1.0, max(0.0, (t - cue) / 0.16))

        def centre(h):
            return self.CA_TOP + max(0, (self.CA_H - h)) / 2

        if k == "hub":
            h = 120 + 92 * len(self.mod.REPOS)
            y = centre(h)
            a0 = alpha(t0)
            self.text((cx, y), self.mod.HUBLABEL.upper(), font(72), TEXT, a0)
            self.d.rectangle([cx, y + 100, cx + 180, y + 108], fill=lerp(ACCENT_HI, a0))
            y += 150
            for n, r in enumerate(self.mod.REPOS):
                a = min(1.0, max(0.0, (t - t0 - 0.18 * n) / 0.16))
                self.text((cx, y), r[0], font(34, mono=True), ACCENT_HI, a)
                self.text((cx + 96, y - 8), r[1], font(44), TEXT, a)
                self.text((cx + 620, y - 2), r[2], font(32), DIM, a)
                y += 92
            return

        if k == "card":
            n = s.get("n", 0)
            num, name, sub = self.mod.REPOS[n]
            y = centre(350)
            a0 = alpha(t0)
            self.text((cx, y), num, font(120, mono=True), ACCENT_HI, a0)
            self.text((cx, y + 165), name, font(110), TEXT, a0)
            self.text((cx, y + 320), sub, font(44), DIM, alpha(t0 + 0.15))
            return

        h = (84 if s.get("title") else 0) + 150 * len(self.items[i])
        y = centre(h)
        a0 = alpha(t0)
        if s.get("title"):
            self.text((cx, y), s["title"], font(48, mono=True), FAINT, a0)
            y += 84
        for n, (num, txt, cue) in enumerate(self.items[i]):
            a = alpha(cue)
            card = s["items"][n]
            sub = card[3] if len(card) > 3 else ""
            self.d.rounded_rectangle([cx, y, cx + full, y + 120], radius=10,
                                     fill=lerp((20, 24, 26), a), outline=lerp(LINE, a), width=2)
            self.d.rounded_rectangle([cx + 26, y + 34, cx + 78, y + 86], radius=8, fill=lerp(ACCENT, a))
            self.text((cx + 110, y + 26), txt, font(48), TEXT, a)
            if sub:
                self.text((cx + 110, y + 78), sub, font(30), DIM, a)
            y += 150

    def frame(self, t):
        self.img.paste(self.bgimg, (0, 0))
        # the shot on screen right now
        i = 0
        for n, (a, b) in enumerate(self.times):
            if a <= t < b:
                i = n
                break
        else:
            i = len(self.times) - 1
        self.body(i, t)
        self.caption(t, i)
        self.chrome(t)
        return self.img


def main():
    args = sys.argv[1:]
    fps = int(args[args.index("--fps") + 1]) if "--fps" in args else 30
    bench = int(args[args.index("--bench") + 1]) if "--bench" in args else 0
    R = Renderer(fps=fps)
    print("shots %d  captions %d  total %.2fs  fps %d  frames %d"
          % (len(R.shots), len(R.caps), R.total, fps, int(R.total * fps)))
    if bench:
        t0 = time.time()
        for n in range(bench):
            R.frame(n * (R.total / bench))
        dt = (time.time() - t0) / bench
        print("bench: %.1f ms/frame -> full render ~%.1f min" % (dt * 1000, dt * R.total * fps / 60))
        return
    out = ROOT / "out.mp4"
    audio = ROOT / "audio" / "voice_tight.wav"
    nframes = int(round(R.total * fps))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (R.w, R.h), "-r", str(fps), "-i", "-",
           "-i", str(audio), "-af", "apad", "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", "%.3f" % R.total, "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for n in range(nframes):
        p.stdin.write(R.frame(n / fps).tobytes())
        if n % (fps * 30) == 0:
            done = n / max(1, nframes)
            print("  %5.1f%%  frame %d/%d  %ds elapsed" % (done * 100, n, nframes, int(time.time() - t0)), flush=True)
    p.stdin.close()
    rc = p.wait()
    print("ffmpeg exit %d in %ds -> %s" % (rc, int(time.time() - t0), out))


if __name__ == "__main__":
    main()
