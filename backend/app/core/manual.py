"""Manual transcript parsing, regrouping and verification.

Rules: human wording and tags (<NOISE>..</NOISE>, <pause>, {correction}) are NEVER modified.
Only the grouping of tokens into rows and the timings change.
"""
import re
from difflib import SequenceMatcher
from . import languages

TOKEN_RE = re.compile(r"<NOISE>.*?</NOISE>|<pause>|\{[^}]*\}|(?:(?!<NOISE>|<pause>|\{)\S)+", re.S)
TAG_RE = re.compile(r"^(<NOISE>.*</NOISE>|<pause>|\{.*\})$", re.S)
TS_LINE = re.compile(r"^\s*(\d+:\d{2}:\d{2}[:.]\d{1,3}|\d+(?:\.\d+)?)\s*[-–—]\s*(\d+:\d{2}:\d{2}[:.]\d{1,3}|\d+(?:\.\d+)?)\s+(.*)$")


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text)


def tokenize_gaps(text: str):
    """[(token, space_before)] so regrouped text reproduces the human spacing exactly."""
    out, prev_end = [], None
    for m in TOKEN_RE.finditer(text):
        out.append((m.group(), prev_end is not None and m.start() > prev_end))
        prev_end = m.end()
    return out


def untimed(tok: str) -> bool:
    """Tags and punctuation-only tokens carry no speech of their own."""
    return is_tag(tok) or not norm(tok)


def _join(idx, toks, gaps):
    out = ""
    for k, i in enumerate(idx):
        out += (" " if k and gaps[i] else "") + toks[i]
    return out


def is_tag(tok: str) -> bool:
    return bool(TAG_RE.match(tok))


def norm(tok: str) -> str:
    return re.sub(r"[^\w]", "", tok, flags=re.U).casefold()


def parse_manual(path: str) -> list[dict]:
    """Return rows [{start,end,text}] (start/end may be None)."""
    from .timestamps import parse
    rows = []
    if path.lower().endswith(".docx"):
        import docx
        d = docx.Document(path)
        for t in d.tables:
            for r in t.rows:
                cells = [c.text.strip() for c in r.cells]
                if len(cells) < 3:
                    continue
                try:
                    a, b = parse(cells[0]), parse(cells[1])
                except Exception:
                    continue  # header or non-timed row
                if cells[2]:
                    rows.append({"start": a, "end": b, "text": cells[2]})
        if not rows:  # no tables: fall back to paragraphs
            for p in d.paragraphs:
                if p.text.strip():
                    rows.append({"start": None, "end": None, "text": p.text.strip()})
    else:
        raw = open(path, "rb").read()
        try:
            txt = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            txt = raw.decode("utf-16")
        for line in txt.splitlines():
            if not line.strip():
                continue
            m = TS_LINE.match(line)
            if m:
                rows.append({"start": parse(m.group(1)), "end": parse(m.group(2)), "text": m.group(3).strip()})
            else:
                rows.append({"start": None, "end": None, "text": line.strip()})
    return rows


def duration_hint(rows):
    ends = [r["end"] for r in rows if r["end"] is not None]
    return max(ends) if ends else None


def suggest_pairs(audios: list[dict], transcripts: list[dict], tol=2.0):
    """audios/transcripts: [{id, duration}] -> suggestions [{audio, transcript, diff}] greedy by closest duration."""
    cands = sorted(((abs(a["duration"] - t["duration"]), a["id"], t["id"])
                    for a in audios for t in transcripts if t["duration"]), key=lambda x: x[0])
    ua, ut, out = set(), set(), []
    for d, a, t in cands:
        if a in ua or t in ut or d > tol:
            continue
        ua.add(a); ut.add(t); out.append({"audio": a, "transcript": t, "diff": round(d, 2)})
    return out


def merge_with_asr(rows, asr_words, regions, lang, clip_type, pause=0.7):
    """Regroup human rows into sentences, with times from ASR word alignment + VAD regions.
    Returns (segments[{start,end,text}], report)."""
    from .sentences import snap_to_regions
    toks, gaps = [], []
    for r in rows:
        for k, (t, sp) in enumerate(tokenize_gaps(r["text"])):
            toks.append(t); gaps.append(sp or k == 0)      # row boundary counts as a space
    spoken_idx = [i for i, t in enumerate(toks) if not untimed(t)]
    times = [None] * len(toks)  # (start,end)

    if clip_type == "word_list":
        # one human word per VAD region, in order
        for k, i in enumerate(spoken_idx):
            if k < len(regions):
                times[i] = regions[k]
        mismatch = len(spoken_idx) != len(regions)
        report_extra = {"words": len(spoken_idx), "regions": len(regions), "count_mismatch": mismatch}
    else:
        h = [norm(toks[i]) for i in spoken_idx]
        a = [norm(w["text"]) for w in asr_words]
        sm = SequenceMatcher(None, h, a, autojunk=False)
        matched = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    w = asr_words[j1 + k]
                    times[spoken_idx[i1 + k]] = (w["start"], w["end"]); matched += 1
            elif tag == "replace" and (i2 - i1) == (j2 - j1):   # same count, different spelling: pair 1:1
                for k in range(i2 - i1):
                    w = asr_words[j1 + k]
                    times[spoken_idx[i1 + k]] = (w["start"], w["end"]); matched += 1
        report_extra = {"words": len(h), "matched_to_audio": matched,
                        "match_ratio": round(matched / max(1, len(h)), 3)}
        _interpolate(times, spoken_idx, regions)

    # tags take the time of the nearest spoken neighbour (next, else previous)
    for i, t in enumerate(toks):
        if times[i] is None and untimed(t):
            nb = next((times[j] for j in range(i + 1, len(toks)) if times[j]), None) or \
                 next((times[j] for j in range(i - 1, -1, -1) if times[j]), None)
            times[i] = nb

    ends = set(languages.get(lang)["sentence_end"])
    groups, cur = [], []
    for i, t in enumerate(toks):
        cur.append(i)
        stop = (clip_type == "word_list") or (not is_tag(t) and t.rstrip("\"'”’)]")[-1:] in ends)
        if i + 1 < len(toks) and not gaps[i + 1] and untimed(toks[i + 1]) and not is_tag(toks[i + 1]):
            continue    # trailing punctuation glued to this token ("{x}.") stays with it
        nxt = next((j for j in range(i + 1, len(toks)) if times[j]), None)
        if nxt is not None and times[i] and times[nxt][0] - times[i][1] >= pause and not untimed(toks[nxt]) and stop is False:
            stop = True
        if stop and not (clip_type != "word_list" and toks[i:i+1] and is_tag(t)):
            if clip_type == "word_list" and i + 1 < len(toks) and untimed(toks[i + 1]):
                continue   # keep trailing tag with this word
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)

    segs = []
    for g in groups:
        ts = [times[i] for i in g if times[i]]
        if not ts:
            segs.append({"start": 0.0, "end": 0.0, "text": _join(g, toks, gaps), "flags": ["uncertain"]}); continue
        s, e = min(t[0] for t in ts), max(t[1] for t in ts)
        s, e = snap_to_regions(s, e, regions)
        segs.append({"start": round(s, 3), "end": round(e, 3), "text": _join(g, toks, gaps), "flags": ["manual"]})
    # a trailing tag-only group gets merged into previous group's text? keep as is.
    report = verify(rows, segs)
    report.update(report_extra)
    return segs, report


def _interpolate(times, spoken_idx, regions):
    """Fill unmatched spoken tokens by spreading them evenly between matched neighbours."""
    n = len(spoken_idx)
    k = 0
    while k < n:
        if times[spoken_idx[k]] is not None:
            k += 1; continue
        j = k
        while j < n and times[spoken_idx[j]] is None:
            j += 1
        left = times[spoken_idx[k - 1]][1] if k > 0 else (regions[0][0] if regions else 0.0)
        right = times[spoken_idx[j]][0] if j < n else (regions[-1][1] if regions else left + 1.0)
        right = max(right, left + 0.01 * (j - k))
        step = (right - left) / (j - k)
        for m in range(k, j):
            times[spoken_idx[m]] = (left + (m - k) * step, left + (m - k + 1) * step)
        k = j


def verify(rows, segs) -> dict:
    """Text content must be identical apart from grouping: same token sequence."""
    before = [t for r in rows for t in tokenize(r["text"])]
    after = [t for s in segs for t in tokenize(s["text"])]
    squash = lambda x: re.sub(r"\s+", "", x)
    ok = before == after and squash("".join(r["text"] for r in rows)) == squash("".join(s["text"] for s in segs))
    tags_before = [t for t in before if is_tag(t)]
    tags_after = [t for t in after if is_tag(t)]
    return {"text_unchanged": ok, "tags_unchanged": tags_before == tags_after,
            "tokens_before": len(before), "tokens_after": len(after), "rows_in": len(rows), "rows_out": len(segs)}
