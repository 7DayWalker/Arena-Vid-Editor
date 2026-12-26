# Word timings for tighten.py without Whisper: aligns a known script to the audio using FFmpeg silence
# structure (sentence-gap anchoring) + syllable weighting inside each sentence.
# Use it when transcribe.py can't run its model (no hub access), then tighten.py/captions.py/build.py work as usual.
# The script text is known exactly, so the words are spelled right; what is estimated is only where each one starts.
# usage: python tools/align_script.py voiceover.mp3 script.txt [--chunks chunks.json] [-o words.json]
#        characters are anchored exactly when --chunks gives [{text,start,end}] per TTS clip, else globally.
#        python tools/align_script.py selftest     (synthetic audio with known truth: prints the measured error)
import json, re, subprocess, sys

VOWELS = "aeiouy"
PUNCT_PAUSE = {",": 1.0, ";": 1.0, ":": 0.8, "—": 1.0, "-": 0.6}


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def syllables(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    if not w:
        return 1
    n, prev = 0, False
    for ch in w:
        v = ch in VOWELS
        if v and not prev:
            n += 1
        prev = v
    return max(1, n)


def split_sentences(text):
    txt = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?]) +", txt)
    return [p for p in (x.strip() for x in parts) if p]


def tokens(sentence):
    """word + weight; the trailing punctuation length is folded into the weight (a comma is a small breath)."""
    out = []
    for raw in sentence.split():
        core = raw.strip('.,;:!?"()[]“”')
        if not core:
            continue
        w = float(syllables(core)) + sum(PUNCT_PAUSE.get(c, 0) for c in raw if c in PUNCT_PAUSE)
        out.append((core, w))
    return out


def duration(path):
    r = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(r.stdout.strip())


def silence_runs(path, noise="-35dB", length=0.12):
    r = sh(["ffmpeg", "-hide_banner", "-i", path, "-af", f"silencedetect=n={noise}:d={length}", "-f", "null", "-"])
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return list(zip(st, en))


def islands(dur, sil):
    """speech islands: the stretches between silences (audio edges count as boundaries)."""
    out, cur = [], 0.0
    for s, e in sil:
        if s - cur > 0.05:
            out.append((cur, s))
        cur = max(cur, e)
    if dur - cur > 0.05:
        out.append((cur, dur))
    return out


def snap(t, cands, tol):
    best = min(cands, key=lambda c: abs(c - t), default=None)
    if best is not None and abs(best - t) <= tol:
        return best, True
    return t, False


GAP = 0.03          # speech is not one continuous block: words sit ~this far apart, which a flat split ignores


def allocate(span_start, span_end, words, pauses):
    """Lay the words over [span_start, span_end]. Every pause really found inside the span becomes a hard
    boundary (a word ends where the silence starts, the next begins where it ends), and the words between
    two anchors are spread by syllable weight. Returns (rows, anchored_boundaries)."""
    n = len(words)
    if n == 0:
        return [], 0
    total = sum(w for _, w in words) or 1.0
    span = max(0.01, span_end - span_start)
    cum, acc = [0.0], 0.0
    for _, w in words:
        acc += w / total
        cum.append(acc)
    # decide how many words sit before each pause, by cumulative weight, monotonically
    splits, last = [], 0
    for ss, se in sorted(pauses):
        if not (span_start < ss < se < span_end):
            continue
        frac = (ss - span_start) / span
        cands = list(range(last + 1, n))
        if not cands:
            break
        idx = min(cands, key=lambda i: abs(cum[i] - frac))
        if abs(cum[idx] - frac) > 0.22:      # not a word boundary we believe: skip this pause
            continue
        splits.append((idx, ss, se))
        last = idx
    pieces, from_w, t0 = [], 0, span_start
    for idx, ss, se in splits:
        pieces.append((from_w, idx, t0, ss))
        from_w, t0 = idx, se
    pieces.append((from_w, n, t0, span_end))
    rows = []
    for a_i, b_i, ta, tb in pieces:
        seg = words[a_i:b_i]
        m = len(seg)
        if m == 0:
            continue
        seg_total = sum(w for _, w in seg) or 1.0
        unit = max(0.005, ((tb - ta) - GAP * (m - 1)) / seg_total)
        t = ta
        for word, w in seg:
            rows.append([word, t, t + unit * w])
            t += unit * w + GAP
    anchored = len(splits)          # one pause = one boundary, so the ratio against internal boundaries is honest
    if rows:                                  # keep inside the span and monotonic
        rows[0][1] = max(span_start, rows[0][1])
        rows[-1][2] = min(span_end, rows[-1][2])
        for i in range(1, len(rows)):
            rows[i][1] = max(rows[i][1], rows[i - 1][2])
            rows[i][2] = max(rows[i][2], rows[i][1] + 0.01)
    return rows, anchored


def align(audio, script, chunks=None):
    dur = duration(audio)
    rung = silence_runs(audio)                      # coarse: sentence seams and speech islands
    fine = silence_runs(audio, noise="-38dB", length=0.04)   # fine: real gaps between words
    isl = islands(dur, rung)
    # a pause in the middle of a silence is the most honest boundary we have
    cands = sorted({round((s + e) / 2, 3) for s, e in rung if s > 0.02 and e < dur - 0.02})
    wcands = sorted({round((s + e) / 2, 3) for s, e in fine if s > 0.02 and e < dur - 0.02})
    anchored, internal, dropped = 0, 0, 0
    sents = split_sentences(script)
    segs, snapped, drift = [], 0, []
    # the span each sentence has to live in: exact for a TTS chunk, estimated when we have none
    if chunks:
        plan = []
        for ch in chunks:
            ch_sents = split_sentences(ch["text"])
            plan.append((ch["start"], ch["end"], ch_sents))
    else:
        ws = [sum(w for _, w in tokens(s)) for s in sents]   # size by syllables said, not by word count
        tot = sum(ws) or 1
        plan, t = [], 0.0
        for s, w in zip(sents, ws):
            span = dur * w / tot
            plan.append((t, min(dur, t + span), [s]))
            t += span
    for start, end, group in plan:
        # inside one exact chunk, sentences are spread by weight and their seams pulled onto real pauses
        inner = []
        for s in group:
            inner.extend(tokens(s))
        if not inner:
            continue
        bounds = [start]
        if len(group) > 1:
            tot = sum(w for _, w in inner) or 1
            acc = start
            for s in group[:-1]:
                acc += (end - start) * sum(w for _, w in tokens(s)) / tot
                b, hit = snap(acc, [c for c in cands if start < c < end], 0.8)
                snapped += hit
                bounds.append(b)
        bounds.append(end)
        # keep the sentence bounds strictly increasing: two snaps landing on the same pause used to
        # collapse a sentence and drop its words from the transcript without telling anyone
        for k in range(1, len(bounds) - 1):
            floor = bounds[k - 1] + 0.05
            if bounds[k] < floor:
                bounds[k] = min(floor, end - 0.05 * (len(bounds) - 1 - k))
        for i, s in enumerate(group):
            words = tokens(s)
            if not words:
                continue
            a, b = bounds[i], bounds[i + 1]
            if b <= a:
                dropped += 1
                continue
            rows, anch = allocate(a, b, words, [(ss, se) for ss, se in fine if a < ss and se < b])
            anchored += anch
            internal += len(rows) - 1
            ws = [{"w": w, "s": round(s0, 3), "e": round(s1, 3)} for w, s0, s1 in rows]
            segs.append({"start": ws[0]["s"], "end": ws[-1]["e"], "text": s, "words": ws})
            for j in range(len(rows) - 1):
                d = abs(rows[j][2] - (rows[j][1] + (b - a) * sum(x[1] for x in words[:j + 1]) / sum(x[1] for x in words)))
                drift.append(d)
    # coverage: how much of the speech islands the transcript actually uses
    cover = sum(b - a for a, b in isl) / dur if dur else 0
    report = {"audio_seconds": round(dur, 2), "sentences": len(segs), "words": sum(len(s["words"]) for s in segs),
              "speech_islands": len(isl), "speech_coverage": round(cover, 3),
              "dropped_sentences": dropped, "sentence_seams_snapped": snapped, "word_boundaries_anchored": "%d/%d" % (anchored, internal), "mean_boundary_shift_ms": round(1000 * sum(drift) / len(drift), 1) if drift else 0.0,
              "first_word_at": segs[0]["start"] if segs else None, "last_word_ends_at": segs[-1]["end"] if segs else None,
              "unused_tail_seconds": round(dur - segs[-1]["end"], 2) if segs else None}
    return segs, report


def selftest():
    """render tones that follow a known script with known timings, then see how close the aligner gets."""
    import numpy as np, tempfile, wave
    sr, script = 16000, ("Claude Code lives in your terminal. Google Antigravity runs the whole project. "
                         "Gemini and Claude are both in the box, and that is the point.")
    sents, t, truth = split_sentences(script), 0.0, []
    buf = []
    for s in sents:
        for word, w in tokens(s):
            d = 0.075 * w
            tone = 0.25 * np.sin(2 * np.pi * 220 * np.arange(int(sr * d)) / sr)
            env = np.ones_like(tone)
            env[:40] = np.linspace(0, 1, 40)[:len(env[:40])]
            buf.append(tone * env)
            truth.append((word, t, t + d))
            t += d
            buf.append(np.zeros(int(sr * 0.045)))       # short gap between words
            t += 0.045
        buf.append(np.zeros(int(sr * 0.35)))            # sentence gap
        t += 0.35
    audio = np.concatenate(buf)
    path = tempfile.mktemp(suffix=".wav")
    with wave.open(path, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((audio * 32767).astype("<i2").tobytes())
    segs, rep = align(path, script)
    got = [(w["w"], w["s"]) for s in segs for w in s["words"]]
    errs = [abs(g[1] - t0) * 1000 for g, (w0, t0, _e) in zip(got, truth) if g[0] == w0]
    print(f"selftest: {len(got)} words aligned of {len(truth)} truth words")
    print(f"  mean start error {sum(errs) / len(errs):.0f} ms, worst {max(errs):.0f} ms")
    print(f"  sentences found {len(segs)} (truth {len(sents)}), speech coverage {rep['speech_coverage'] * 100:.0f}%")
    ok = len(got) == len(truth) and sum(errs) / len(errs) < 140
    print("  " + ("PASS" if ok else "FAIL: alignment is not good enough to trust"))
    return 0 if ok else 1


def main(argv):
    if argv and argv[0] == "selftest":
        return selftest()
    if len(argv) < 2:
        print(__doc__ or "usage: python tools/align_script.py voiceover.mp3 script.txt [--chunks chunks.json] [-o words.json]")
        return 1
    audio, script_path = argv[0], argv[1]
    chunks, out = None, "words.json"
    if "--chunks" in argv:
        chunks = json.load(open(argv[argv.index("--chunks") + 1], encoding="utf8"))
    if "-o" in argv:
        out = argv[argv.index("-o") + 1]
    segs, rep = align(audio, open(script_path, encoding="utf8").read(), chunks)
    json.dump(segs, open(out, "w", encoding="utf8"), indent=1)
    print("%d segments, %d words, %.1fs audio -> %s" % (len(segs), rep["words"], rep["audio_seconds"], out))
    print("  sentences dropped: %d (must be 0)" % rep["dropped_sentences"])
    print("  speech coverage %.0f%%, sentence seams snapped %d, word boundaries anchored to a real pause %s, unused tail %.2fs"
          % (rep["speech_coverage"] * 100, rep["sentence_seams_snapped"], rep["word_boundaries_anchored"], rep["unused_tail_seconds"] or 0))
    if rep["unused_tail_seconds"] and rep["unused_tail_seconds"] > 5:
        print("  ! warning: transcript ends %.1fs before the audio does (tighten.py will keep that tail)" % rep["unused_tail_seconds"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
