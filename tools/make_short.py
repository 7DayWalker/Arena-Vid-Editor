# Vertical 9:16 Short from a finished edit, with big word-by-word captions in your brand (brand/design.json), via HyperFrames.
# usage: python tools/make_short.py <video folder> pick                  -> 30-45 s windows that start and end on a sentence
#        python tools/make_short.py <video folder> build START END [--render file.mp4] [--crop]
#          writes <video folder>/short/ (a HyperFrames project), then render it:
#          cd <video folder>/short && npx hyperframes check && npx hyperframes render . -o ../renders/<name>_short_v01.mp4
#        python tools/make_short.py selftest
# The edit sits full width on your background with the captions under it; --crop fills the whole frame instead
# (right for a talking head, cuts the sides off 16:9 graphics). Captions stay above the Shorts title and buttons.
# START/END are times in the finished edit (the same clock as audio/words_tight.json).
import html as H, json, pathlib, shutil, subprocess, sys, tempfile
KIT = pathlib.Path(__file__).resolve().parent / "edit_kit"; sys.path.insert(0, str(KIT))
from theme import Theme, _hex

ROOT = KIT.parent.parent
LO, HI = 30.0, 45.0

def words_of(V):
    wf = V / "audio" / ("words_tight.json" if (V / "audio" / "words_tight.json").exists() else "words.json")
    return [w for s in json.loads(wf.read_text(encoding="utf8")) for w in s["words"]]

def sentences(ws):
    out, cur = [], []
    for w in ws:
        cur.append(w)
        if w["w"][-1:] in ".?!": out.append(cur); cur = []
    return out + [cur] if cur else out

def windows(ws, shot_ts, lo=LO, hi=HI):
    """sentence-aligned windows of lo-hi s, busiest first (visual changes per second), none overlapping:
    (changes per s, start, end, text). The agent still picks by content: a strong first line that stands on its own."""
    ss, cands = sentences(ws), []
    for i in range(len(ss)):
        for j in range(i, len(ss)):
            a, b = ss[i][0]["s"], ss[j][-1]["e"]
            if b - a > hi: break
            if b - a >= lo:
                n = sum(a <= t < b for t in shot_ts)
                cands.append((round(n / (b - a), 3), round(max(a - .15, 0), 2), round(b + .35, 2), " ".join(w["w"] for s in ss[i:j + 1] for w in s)))
    picked = []
    for c in sorted(cands, key=lambda c: (-c[0], c[1])):
        if all(c[2] <= p[1] or c[1] >= p[2] for p in picked): picked.append(c)
    return picked

def groups(ws, maxw=3, maxc=14):
    """caption groups: up to 3 words / 14 letters, a new group after a pause or a sentence end"""
    out, cur = [], []
    for w in ws:
        if cur and (len(cur) >= maxw or len(" ".join(x["w"] for x in cur + [w])) > maxc or w["s"] - cur[-1]["e"] >= .35):
            out.append(cur); cur = []
        cur.append(w)
        if w["w"][-1:] in ".?!,": out.append(cur); cur = []
    return out + [cur] if cur else out

def build(V, a, b, render=None, crop=False):
    rs = sorted((p for p in (V / "renders").glob("*.mp4") if "_short" not in p.name), key=lambda p: p.stat().st_mtime) if (V / "renders").exists() else []
    src = pathlib.Path(render) if render else (rs[-1] if rs else None)
    if not src or not src.exists(): sys.exit("no render found: render the edit first, or pass --render file.mp4")
    full = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout)
    b = min(b, full); d = round(b - a, 3)
    if d < 5: sys.exit(f"window {a}-{b} is only {d:.1f} s long")
    P = V / "short"; A = P / "assets"; A.mkdir(parents=True, exist_ok=True)
    for f in ("hyperframes.json", "package.json"): shutil.copy(KIT / "project_template" / f, P / f)
    cut = ["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(src)]
    subprocess.run(cut + ["-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(A / "clip.mp4")], check=True)
    subprocess.run(cut + ["-vn", "-ar", "48000", str(A / "clip.wav")], check=True)
    ws = [dict(w, s=round(w["s"] - a, 3), e=round(w["e"] - a, 3)) for w in words_of(V) if w["s"] >= a - .05 and w["e"] <= b + .05]
    T = Theme(ROOT); bg, ink, ac = _hex(T.bg), _hex(T.ink), _hex(T.ac)
    gs, caps, js = groups(ws), [], []
    for q, g in enumerate(gs):
        on = max(g[0]["s"] - .05, 0); off = gs[q + 1][0]["s"] - .05 if q + 1 < len(gs) else min(g[-1]["e"] + .6, d)
        caps.append(f'<div class="cap" id="g{q}">' + " ".join(f'<span id="g{q}w{k}">{H.escape(w["w"])}</span>' for k, w in enumerate(g)) + "</div>")
        js.append(f'tl.set("#g{q}",{{opacity:1}},{on:.3f});tl.fromTo("#g{q}",{{scale:.86}},{{scale:1,duration:.18,ease:"back.out(2)"}},{on:.3f});tl.set("#g{q}",{{opacity:0}},{off:.3f});')
        for k, w in enumerate(g):   # the word being said lights up in your accent
            js.append(f'tl.set("#g{q}w{k}",{{color:"{ac}"}},{max(w["s"], 0):.3f});')
            if k + 1 < len(g): js.append(f'tl.set("#g{q}w{k}",{{color:"{ink}"}},{g[k + 1]["s"]:.3f});')
    # captions stay in YouTube Shorts' safe area (x 48-888, y 288-1248 on 1080x1920: the buttons sit right, the title below)
    vcss = "left:0;top:0;width:1080px;height:1920px" if crop else "left:0;top:420px;width:1080px;height:608px"
    stroke = "-webkit-text-stroke:14px rgba(0,0,0,.85);paint-order:stroke fill;" if crop else ""
    page = f'''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    {T.font_css(P)}
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: {bg}; }}
      #main {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; background: {bg}; }}
      .vid {{ position: absolute; {vcss}; object-fit: cover; }}
      .cap {{ position: absolute; left: 192px; width: 696px; top: {1040 if crop else 1060}px; text-align: center; font: 900 86px/1.04 "{T.family(T.font_title)}", sans-serif;
             text-transform: uppercase; letter-spacing: -.02em; color: {ink}; {stroke} }}
    </style>
  </head>
  <body>
    <div id="main" data-composition-id="main" data-start="0" data-duration="{d:.3f}" data-width="1080" data-height="1920">
      <video id="v" class="clip vid" src="assets/clip.mp4" muted playsinline data-start="0" data-duration="{d:.3f}" data-media-start="0" data-track-index="2"></video>
      {chr(10).join("      " + c for c in caps).strip()}
      <audio id="vo" class="clip" src="assets/clip.wav" data-start="0" data-duration="{d:.3f}" data-track-index="20" data-volume="1"></audio>
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      gsap.set(".cap", {{ opacity: 0 }});
      {chr(10).join("      " + x for x in js).strip()}
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
'''
    (P / "index.html").write_text(page, encoding="utf8")
    print(f"short: {P} ({d:.1f} s from {src.name}, {len(gs)} caption groups)\n"
          f"next: cd {P} && npx hyperframes check && npx hyperframes render . -o ../renders/{V.name}_short_v01.mp4")
    return P, gs

def selftest():
    # 20 sentences of 8 words (0.5 s each), one every 4 s; visual changes every 2 s for the first 40 s, then every 6 s
    ws = [dict(w=f"w{k}" + ("." if k == 7 else ""), s=4 * i + .5 * k, e=4 * i + .5 * k + .4) for i in range(20) for k in range(8)]
    shots = [2.0 * x for x in range(20)] + [40 + 6.0 * x for x in range(7)]
    win = windows(ws, shots)
    starts = {round(max(4 * i - .15, 0), 2) for i in range(20)}
    assert win and all(LO <= c[2] - c[1] - .5 <= HI and c[1] in starts for c in win), win
    assert win[0][1] < 10, f"the busiest window should start early: {win[0]}"
    gs = groups(ws)
    assert all(len(g) <= 3 for g in gs) and all(w["w"][-1] != "." for g in gs for w in g[:-1]), "a caption group crosses a sentence end"
    with tempfile.TemporaryDirectory() as tmp:
        V = pathlib.Path(tmp) / "demo"; (V / "audio").mkdir(parents=True); (V / "renders").mkdir()
        (V / "audio" / "words_tight.json").write_text(json.dumps([dict(start=0, end=12, text="", words=ws[:24])]))
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=12:r=30", "-f", "lavfi", "-i", "sine=f=440:d=12",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(V / "renders" / "demo_v01.mp4")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        P, g2 = build(V, 4.0, 11.0)
        page = (P / "index.html").read_text(encoding="utf8")
        assert 'data-duration="7.000"' in page and page.count('class="cap"') == len(g2) == len(groups([w for w in ws if 3.95 <= w["s"] and w["e"] <= 11.05]))
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(P / "assets" / "clip.mp4")], capture_output=True, text=True).stdout)
        assert abs(dur - 7.0) < .1, dur
    print(f"make_short selftest ok: {len(win)} windows, best {win[0][1]}-{win[0][2]} s, {len(gs)} caption groups")

def main(a):
    if a[:1] == ["selftest"]: return selftest()
    if len(a) < 2 or a[1] not in ("pick", "build"): sys.exit(__doc__ or "usage: python tools/make_short.py <video folder> pick | build START END [--render R.mp4] [--crop]")
    V = pathlib.Path(a[0]).resolve()
    if a[1] == "pick":
        st = V / "shot_times.json"; shots = [s["t"] for s in json.loads(st.read_text(encoding="utf8"))] if st.exists() else []
        win = windows(words_of(V), shots)
        if not win: sys.exit("no 30-45 s stretch starts and ends on a sentence: pass START END by hand")
        for r, (score, s, e, txt) in enumerate(win[:6], 1): print(f"{r}. {s:7.2f} - {e:7.2f}  ({e - s:4.1f} s, {score:.2f} changes/s)  {txt[:160]}")
        return
    build(V, float(a[2]), float(a[3]), a[a.index("--render") + 1] if "--render" in a else None, "--crop" in a)

if __name__ == "__main__":
    main(sys.argv[1:])
