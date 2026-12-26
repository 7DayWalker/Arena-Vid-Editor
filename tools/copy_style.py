# Copy the editing style of 3 YouTube videos into brand/design.json + brand/design.md, with no design questions.
# Measures cut rhythm, colours, zooms and punch-ins, soft transitions, sound effects on cuts and a music bed, and saves
# a frame at every cut (fonts and captions are read off those contact sheets by the agent). Style only: their footage,
# logos, faces and intros are never kept for an edit; the downloads are deleted after measuring unless --keep.
# usage: python tools/copy_style.py URL_OR_FILE URL_OR_FILE URL_OR_FILE [--minutes 4] [--keep] [--force]
#        python tools/copy_style.py selftest
# writes research/style/ref<n>/frames/*.jpg, research/style/contact_<n>.jpg, research/style/style_report.json
# and brand/design.json + brand/design.md (an existing brand is only replaced with --force, and backed up first).
import argparse, datetime, json, os, pathlib, platform, re, shutil, statistics, subprocess, sys, tempfile, time
import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "research" / "style"
CUT, MIN_SHOT = 0.30, 0.25          # scene score that counts as a hard cut; shorter "shots" are flashes
NEUTRAL_ACCENT = "#2563EB"          # the kit's neutral accent, used when the references have no clear accent colour

def run(cmd, **kw): return subprocess.run(cmd, capture_output=True, text=True, **kw)
def hx(c): return "#%02X%02X%02X" % tuple(int(x) for x in c)

def fetch(src, d, secs):
    if pathlib.Path(src).is_file(): return pathlib.Path(src)
    env = dict(os.environ)
    if platform.system() == "Darwin" and os.path.isdir("/opt/homebrew/opt/expat/lib"):
        env["DYLD_LIBRARY_PATH"] = "/opt/homebrew/opt/expat/lib"   # Homebrew yt-dlp needs a newer libexpat on some Macs
    cmd = ["yt-dlp", "--no-playlist", "-f", "bv*[height<=720]+ba/b[height<=720]/b", "--merge-output-format", "mp4",
           "--download-sections", f"*0-{secs}", "-o", str(d / "video.%(ext)s"), "--", src]
    for attempt in (1, 2):
        r = run(cmd, env=env); got = sorted(d.glob("video.*"))
        if r.returncode == 0 and got: return got[0]
        if attempt == 1 and "429" in r.stderr:
            print("  YouTube answered 429 (too many requests): waiting 60 s, then one more try"); time.sleep(60); continue
        break
    msg = "\n  ".join(r.stderr.strip().splitlines()[-3:])
    if "429" in r.stderr: msg += ("\nYouTube is rate-limiting this computer (429). Wait a few minutes and run again, "
                                  "or download the 3 videos yourself and pass the file paths instead of the links.")
    sys.exit(f"could not download {src}\n  {msg}")

def duration(p): return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).stdout)

def scene_scores(p, secs):
    r = run(["ffmpeg", "-hide_banner", "-t", str(secs), "-i", str(p), "-an", "-vf",
             "scale=160:-2,select='gte(scene,0)',metadata=print:file=-", "-f", "null", "-"])
    s = [float(x) for x in re.findall(r"lavfi\.scene_score=([\d.]+)", r.stdout)]
    return [float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)][:len(s)], s

def find_cuts(t, s):
    cuts = []
    for ti, si in zip(t, s):
        if si > CUT and (not cuts or ti - cuts[-1] >= MIN_SHOT) and ti >= MIN_SHOT: cuts.append(round(ti, 3))
    return cuts

def changes(t, s):
    """moments something new shows up: a cut, or a jump far above the local motion level (a graphic popping in on a still page).
    ponytail: steady motion (talking, scrolling) raises the local level so only clear jumps count; animations inside a shot count too"""
    a = np.asarray(s); base = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(a, 15, mode="edge"), 31), axis=1); out = []
    for ti, x, b in zip(t, a, base):
        if x >= max(.01, 10 * b) and (not out or ti - out[-1] >= .5) and ti >= MIN_SHOT: out.append(round(ti, 3))
    return out

def soft_transitions(s):
    # ponytail: a run of 4-30 frames of moderate change counts as a dissolve or fade; scrolls and fast motion can look the same
    n, cur = 0, []
    for si in s + [0.0]:
        if 0.02 < si <= CUT: cur.append(si); continue
        if 4 <= len(cur) <= 30 and sum(cur) >= .3: n += 1
        cur = []
    return n

def grab(p, at, out, w):
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(at, 0):.3f}", "-i", str(p), "-frames:v", "1", "-vf", f"scale={w}:-2", "-q:v", "3", str(out)])
    return out if out.exists() else None

ZS = [round(1 + .02 * i, 2) for i in range(16)]
def zoom(a, b):
    """how much b is zoomed in on part of a (1.0 = no zoom, <1 = zoomed out), towards the centre, an edge or a corner.
    ponytail: 9 anchor points, no pans; motion inside the shot can read as a zoom."""
    A, B = (Image.open(x).convert("L").resize((160, 90)) for x in (a, b))
    def best(X, Y):
        y = np.asarray(Y, np.float32); err = {}
        for z in ZS:
            w, h = 160 / z, 90 / z
            err[z] = min(float(((np.asarray(X.resize((160, 90), Image.BILINEAR, box=(fx * (160 - w), fy * (90 - h), fx * (160 - w) + w, fy * (90 - h) + h)), np.float32) - y) ** 2).mean())
                         for fx in (0, .5, 1) for fy in (0, .5, 1))
        z = min(err, key=err.get); return z, err[z], err[1.0]
    zi, ei, e0 = best(A, B); zo, eo, _ = best(B, A)
    if e0 < 20: return 1.0                                   # the picture didn't change
    if zi >= 1.04 and ei < .6 * e0 and ei <= eo: return zi
    if zo >= 1.04 and eo < .6 * e0: return round(1 / zo, 2)
    return 1.0

def palette(frames):
    """colour bins (32 levels per channel): {bin: [share of all pixels, share of frames where it covers >= 1%, r, g, b sums, pixels]}"""
    pal = {}
    for f in frames:
        px = np.asarray(Image.open(f).convert("RGB").resize((96, 54)), np.int64).reshape(-1, 3)
        keys = (px[:, 0] // 32) * 64 + (px[:, 1] // 32) * 8 + px[:, 2] // 32
        for k in np.unique(keys).tolist():
            sel = px[keys == k]; share = len(sel) / len(px); o = pal.setdefault(k, [0.0, 0.0, 0, 0, 0, 0])
            o[0] += share / len(frames); o[1] += (share >= .01) / len(frames)
            o[2] += int(sel[:, 0].sum()); o[3] += int(sel[:, 1].sum()); o[4] += int(sel[:, 2].sum()); o[5] += len(sel)
    return pal

def merge(pals):   # every reference counts the same, however many shots it has
    out = {}
    for pal in pals:
        for k, v in pal.items():
            o = out.setdefault(k, [0.0, 0.0, 0, 0, 0, 0])
            o[0] += v[0] / len(pals); o[1] += v[1] / len(pals); o[2:] = [x + y for x, y in zip(o[2:], v[2:])]
    return out

def lum(c):
    c = [x / 255 for x in c]; c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
def contrast(a, b): la, lb = sorted((lum(a), lum(b)), reverse=True); return (la + .05) / (lb + .05)
def sat(c): return 0 if max(c) == 0 else (max(c) - min(c)) / max(c)

def pick(pal):
    """(background, text, accent or None, top colours) from a palette.
    ponytail: biggest area = background; a talking-head wall or a screen recording can win it, so the agent checks the sheets."""
    cols = sorted(((v[0], v[1], tuple(round(x / v[5]) for x in v[2:5])) for v in pal.values()), reverse=True)
    bg = cols[0][2]
    texts = [c for c in cols if c[1] >= .15 and c[0] >= .005 and c[2] != bg]
    text = max(texts, key=lambda c: contrast(c[2], bg))[2] if texts else ((20, 20, 20) if lum(bg) > .4 else (245, 245, 245))
    acc = [c for c in cols if c[1] >= .10 and c[0] >= .003 and sat(c[2]) >= .45 and max(c[2]) >= 90 and contrast(c[2], bg) >= 1.5]
    return bg, text, (max(acc, key=lambda c: c[0] * sat(c[2]))[2] if acc else None), cols[:8]

def audio_stats(p, secs, cuts):
    """sharp sounds on cuts vs at random moments, and how loud the quietest moments are (a music bed never goes quiet).
    ponytail: speech onsets count as sharp sounds too, so sound effects only show as a lift over the random baseline."""
    pcm = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-t", str(secs), "-i", str(p), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                       capture_output=True).stdout, np.float32)
    if len(pcm) < 16000: return dict(sfx_hit_on_cuts=0, sharp_sound_rate=0, sfx_likely=False, quietest_db=None, music_likely=False)
    db = 10 * np.log10((pcm[:len(pcm) // 160 * 160].reshape(-1, 160) ** 2).mean(1) + 1e-10)        # 10 ms frames
    i = np.arange(len(db)); lo = np.maximum(i - 5, 0); c = np.concatenate([[0], np.cumsum(db)])
    onset = (db - (c[i] - c[lo]) / np.maximum(i - lo, 1) >= 9) & (db > -35); onset[:5] = False
    on = np.nonzero(onset)[0] * .01
    near = lambda ts: float(np.mean([np.any(np.abs(on - x) <= .12) for x in ts])) if len(ts) else 0.0
    hit, base = near(cuts), near(np.arange(.25, len(db) * .01, .5))
    q = float(np.percentile(10 * np.log10((pcm[:len(pcm) // 800 * 800].reshape(-1, 800) ** 2).mean(1) + 1e-10), 10))   # 50 ms
    return dict(sfx_hit_on_cuts=round(hit, 2), sharp_sound_rate=round(base, 2), sfx_likely=bool(hit >= .4 and hit >= 1.6 * max(base, .05)),
                quietest_db=round(q, 1), music_likely=bool(q > -42))

def contact(frames, labels, out, cols=5, tw=384):
    if len(frames) > 60:   # the sheet stays readable; every frame is still in frames/
        keep = np.linspace(0, len(frames) - 1, 60).round().astype(int).tolist(); frames = [frames[q] for q in keep]; labels = [labels[q] for q in keep]
    w, h = Image.open(frames[0]).size; th = round(tw * h / w); rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 10) + 10, rows * (th + 34) + 10), (24, 24, 24)); dr = ImageDraw.Draw(sheet)
    for q, (f, lb) in enumerate(zip(frames, labels)):
        x, y = 10 + q % cols * (tw + 10), 10 + q // cols * (th + 34)
        sheet.paste(Image.open(f).convert("RGB").resize((tw, th)), (x, y)); dr.text((x, y + th + 8), lb, fill=(255, 210, 0))
    sheet.save(out, quality=88); return out

def analyse(p, secs, d):
    dur = min(duration(p), secs); t, s = scene_scores(p, secs); cuts = find_cuts(t, s)
    edges = [0.0] + cuts + [dur]; shots = [(a, b) for a, b in zip(edges, edges[1:]) if b - a > .05]
    fd = d / "frames"; shutil.rmtree(fd, ignore_errors=True); fd.mkdir(parents=True)
    starts, ends = [], []
    for q, (a, b) in enumerate(shots):
        starts.append(grab(p, a + min(.1, (b - a) / 3), fd / f"cut_{q:03d}_{a:07.2f}s.jpg", 960))
        ends.append(grab(p, b - min(.1, (b - a) / 3), fd / f"end_{q:03d}.jpg", 320))
    pairs = [(a, b) for a, b in zip(starts, ends) if a and b]
    inshot = [zoom(a, b) for (a, b), (x, y) in zip(pairs, shots) if y - x >= .8]
    punch = [zoom(ends[q - 1], starts[q]) for q in range(1, len(shots)) if ends[q - 1] and starts[q]]
    lens = [b - a for a, b in shots]; good = [f for f in starts if f]
    ch = changes(t, s); gaps = [b - a for a, b in zip([0.0] + ch, ch + [dur]) if b - a > .05]
    pct = lambda xs, f: round(sum(map(f, xs)) / len(xs), 2) if xs else 0.0
    sheet = contact(good, [f"{q:03d}  {a:.1f}s" for q, (a, b) in enumerate(shots) if starts[q]], d.parent / f"contact_{d.name[3:]}.jpg")
    rep = dict(seconds=round(dur, 1), size="%dx%d" % Image.open(good[0]).size, shots=len(shots), cuts_per_min=round(len(cuts) / dur * 60, 1),
               shot_median=round(statistics.median(lens), 2), shot_p25=round(float(np.percentile(lens, 25)), 2),
               shot_p90=round(float(np.percentile(lens, 90)), 2), longest=round(max(lens), 2), cut_times=cuts,
               changes_per_min=round(len(ch) / dur * 60, 1), change_gap_median=round(statistics.median(gaps), 2),
               change_gap_p90=round(float(np.percentile(gaps, 90)), 2), change_times=ch,
               soft_transitions=soft_transitions(s), zoom_in_shots=pct(inshot, lambda z: z > 1), zoom_out_shots=pct(inshot, lambda z: z < 1),
               zoom_amount=round(statistics.median([z for z in inshot if z > 1]), 2) if any(z > 1 for z in inshot) else 1.0,
               punch_in_cuts=pct(punch, lambda z: z > 1), audio=audio_stats(p, secs, cuts), frames=str(fd), contact=str(sheet))
    return rep, palette(good)

def design_files(reps, colours, srcs):
    bg, text, accent, top = colours
    med = lambda k: round(statistics.median(r[k] for r in reps), 2)
    maj = lambda f: sum(map(f, reps)) * 2 > len(reps)
    gap, p90, cpm = med("change_gap_median"), med("change_gap_p90"), med("cuts_per_min")
    max_hold = min(8.0, max(2.0, round(p90 * 2) / 2))
    sfx, music = maj(lambda r: r["audio"]["sfx_likely"]), maj(lambda r: r["audio"]["music_likely"])
    zin, punch = med("zoom_in_shots"), med("punch_in_cuts")
    soft = sum(r["soft_transitions"] for r in reps); hard = sum(len(r["cut_times"]) for r in reps)
    design = {"background": hx(bg), "text": hx(text), "accent": hx(accent) if accent else NEUTRAL_ACCENT, "accent_2": None,
              "font_title": "Inter Black", "font_body": "Inter Bold", "font_mono": "JetBrains Mono",
              "caption_size": 56, "caption_position": "bottom",
              "sfx": ["click", "whoosh", "pop", "ding"] if sfx else [], "music": music, "max_hold": max_hold}
    each = lambda k: ", ".join(str(r[k]) for r in reps)
    never = ["Their footage, logos, faces, channel names, intros or music: only the measurements are copied."]
    if soft <= .05 * max(hard, 1): never.append("Dissolves, fades and preset transitions: hard cuts only (the references cut hard).")
    if zin < .05 and punch < .05: never.append("Zooms: the references keep the frame still.")
    md = f"""# Design system
Copied {datetime.date.today()} with `copy-style` from {len(reps)} reference videos (measured, not asked). Style only.
{chr(10).join(f"- {s}" for s in srcs)}

## Look
- Background `{design['background']}`: the colour that covers the most screen in the references.
- Text `{design['text']}`: the highest-contrast colour seen in most frames ({contrast(bg, text):.1f}:1 on the background).
- Accent `{design['accent']}`: {"the most-used strong colour." if accent else "no clear accent in the references, so the kit's neutral blue until you pick one."}
- Fonts: {design['font_title']} titles, {design['font_body']} body, {design['font_mono']} for code (CHECK: placeholder until compared with the contact sheets).
- Captions: {design['caption_position']}, {design['caption_size']} px (CHECK: placeholder until compared with the contact sheets).
- Other colours seen: {", ".join(f"`{hx(c)}` {sh * 100:.0f}%" for sh, _, c in top)}.

## Pace
- Something new on screen about every {gap:.1f} s (a cut or a graphic appearing; references: {each('change_gap_median')} s).
- {cpm:g} hard cuts a minute (references: {each('cuts_per_min')}); median shot between cuts {med('shot_median'):g} s.
- Longest hold `max_hold` {max_hold:g} s: 90% of the gaps between changes are shorter than {p90:g} s.

## Motion
- Zoom inside a shot: {zin * 100:.0f}% of shots{f", usually about {med('zoom_amount'):g}x" if zin >= .05 else ""}.
- Punch-in on a cut (the next shot is a closer crop): {punch * 100:.0f}% of cuts.
- Transitions: {hard} hard cuts and about {soft} soft (dissolves or fades) across the references.

## Sound
- Sound effects on cuts: {"yes" if sfx else "no"} ({", ".join(f"{r['audio']['sfx_hit_on_cuts'] * 100:.0f}%" for r in reps)} of cuts have a sharp sound within 0.12 s, vs {", ".join(f"{r['audio']['sharp_sound_rate'] * 100:.0f}%" for r in reps)} at random moments).
- Music bed: {"yes, quiet under the voice" if music else "no"} (quietest moments: {", ".join(str(r['audio']['quietest_db']) for r in reps)} dBFS).

## Never
{chr(10).join(f"- {x}" for x in never)}
"""
    return design, md

def write_brand(design, md, force):
    b = ROOT / "brand"; dj, dm = b / "design.json", b / "design.md"
    if (dj.exists() or dm.exists()) and not force:
        (OUT / "design.json").write_text(json.dumps(design, indent=2) + "\n", encoding="utf8"); (OUT / "design.md").write_text(md, encoding="utf8")
        return f"brand/ already has a design, so nothing there changed. New one: {OUT / 'design.md'} (run again with --force to replace; the old one is backed up)."
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for f in (dj, dm):
        if f.exists(): shutil.copy2(f, f.with_name(f"{f.stem}.{stamp}.bak{f.suffix}"))
    b.mkdir(exist_ok=True); dj.write_text(json.dumps(design, indent=2) + "\n", encoding="utf8"); dm.write_text(md, encoding="utf8")
    return f"wrote {dj} and {dm}"

def main(argv):
    ap = argparse.ArgumentParser(description="Copy the editing style of 3 YouTube videos into brand/design.json + design.md")
    ap.add_argument("sources", nargs="+", help="YouTube links or video files (3 recommended)")
    ap.add_argument("--minutes", type=float, default=4, help="how much of each video to measure (default 4)")
    ap.add_argument("--keep", action="store_true", help="keep the downloaded videos (deleted by default)")
    ap.add_argument("--force", action="store_true", help="replace an existing brand/design.json (backed up first)")
    a = ap.parse_args(argv)
    if a.sources == ["selftest"]: return selftest()
    if len(a.sources) != 3: print(f"note: {len(a.sources)} videos given; 3 gives the steadiest numbers")
    secs = int(a.minutes * 60); reps, pals = [], []
    for n, src in enumerate(a.sources, 1):
        d = OUT / f"ref{n}"; d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("video.*"): old.unlink()
        print(f"[{n}/{len(a.sources)}] {src}")
        p = fetch(src, d, secs); rep, pal = analyse(p, secs, d); rep["source"] = src; reps.append(rep); pals.append(pal)
        if p.parent == d and not a.keep: p.unlink()          # only our own download; a file you passed stays
        print(f"  {rep['shots']} shots in {rep['seconds']} s, median {rep['shot_median']} s, {rep['cuts_per_min']} cuts/min -> {rep['contact']}")
    colours = pick(merge(pals)); design, md = design_files(reps, colours, a.sources)
    (OUT / "style_report.json").write_text(json.dumps(dict(design=design, references=reps), indent=1), encoding="utf8")
    print(write_brand(design, md, a.force))
    print(json.dumps(design, indent=1))
    print("next: look at research/style/contact_*.jpg, then set the fonts and captions (lines marked CHECK in design.md, keys in design.json)")

def selftest():
    """a made-up 8 s video with known cuts (2, 4, 6 s), a graphic popping in at 3 s, colours, a zoom and a beep on every cut"""
    navy, orange = "0x14213D", "0xFF7A00"
    segs = [f"color=c={navy}:s=640x360:d=2:r=30,drawbox=x=40:y=40:w=560:h=60:c=white:t=fill,drawbox=x=380:y=200:w=220:h=130:c={orange}:t=fill",
            f"color=c={navy}:s=640x360:d=2:r=30,drawbox=x=40:y=250:w=400:h=60:c=white:t=fill,drawbox=x=480:y=60:w=100:h=60:c=white:t=fill:enable='gte(t,1)'",
            "testsrc2=s=640x360:d=2:r=30,zoompan=z='1+0.004*on':d=1:s=640x360:fps=30",
            f"color=c={navy}:s=640x360:d=2:r=30,drawbox=x=60:y=60:w=240:h=160:c={orange}:t=fill,drawbox=x=340:y=200:w=260:h=50:c=white:t=fill"]
    fc = ";".join(f"{x},format=yuv420p,setsar=1[v{i}]" for i, x in enumerate(segs)) + ";[v0][v1][v2][v3]concat=n=4:v=1:a=0[v]"
    with tempfile.TemporaryDirectory() as tmp:
        d = pathlib.Path(tmp) / "ref1"; d.mkdir(); v = d.parent / "t.mp4"
        r = run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc='0.5*sin(2*PI*1200*t)*lt(mod(t,2),0.06)*gt(t,1)':s=16000:d=8",
                 "-filter_complex", fc, "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(v)])
        assert v.exists(), r.stderr
        rep, pal = analyse(v, 60, d)
        assert len(rep["cut_times"]) == 3 and all(abs(c - x) < .1 for c, x in zip(rep["cut_times"], (2, 4, 6))), rep["cut_times"]
        ch = rep["change_times"]   # the 3 cuts plus the pop-in at 3 s, and nothing from the zoom
        assert len(ch) == 4 and all(abs(c - x) < .1 for c, x in zip(ch, (2, 3, 4, 6))), ch
        assert rep["zoom_in_shots"] == .25, f"zoom found in {rep['zoom_in_shots']:.0%} of shots, want only shot 3 (25%)"
        assert rep["audio"]["sfx_likely"] and rep["audio"]["sfx_hit_on_cuts"] == 1.0, rep["audio"]
        bg, text, accent, _ = pick(merge([pal]))
        close = lambda c, h: sum((x - int(h[i:i + 2], 16)) ** 2 for x, i in zip(c, (2, 4, 6))) ** .5 < 45
        assert close(bg, navy) and close(text, "0xFFFFFF") and accent and close(accent, orange), (hx(bg), hx(text), accent and hx(accent))
        design, md = design_files([rep], (bg, text, accent, []), ["selftest"])
        assert set(design) == {"background", "text", "accent", "accent_2", "font_title", "font_body", "font_mono", "caption_size",
                               "caption_position", "sfx", "music", "max_hold"} and design["max_hold"] == 2.0, design
        assert pathlib.Path(rep["contact"]).exists()
    print("copy_style selftest ok:", rep["cut_times"], hx(bg), hx(text), hx(accent))

if __name__ == "__main__":
    main(sys.argv[1:])
