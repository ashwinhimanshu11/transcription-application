"""Group word timestamps into sentences using punctuation + pauses (+ length guard)."""
from . import languages


def group_words(words, lang: str, pause=0.7, soft_pause=0.35, max_words=28, min_words=2):
    ends = set(languages.get(lang)["sentence_end"])
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt["start"] - w["end"]) if nxt else 99
        text = w["text"].rstrip("\"'”’)]")
        stop = bool(text) and text[-1] in ends
        if nxt is None or gap >= pause or (stop and gap >= 0.05) or stop or (len(cur) >= max_words and gap >= soft_pause):
            groups.append(cur); cur = []
    # merge tiny fragments into neighbour if the pause between them is short
    merged = []
    for g in groups:
        if merged and len(g) < min_words and (g[0]["start"] - merged[-1][-1]["end"]) < pause:
            last_text = merged[-1][-1]["text"].rstrip("\"'”’)]")
            if not (last_text and last_text[-1] in ends):
                merged[-1].extend(g); continue
        merged.append(g)
    return merged


def snap_to_regions(start, end, regions, tol=0.3):
    """Pull a sentence's edges out to the VAD region edge when it is within `tol` seconds."""
    for a, b in regions:
        if a <= start <= b and start - a <= tol:
            start = a
        if a <= end <= b and b - end <= tol:
            end = b
    return start, end


def join_words(ws):
    return " ".join(w["text"] for w in ws).strip()
