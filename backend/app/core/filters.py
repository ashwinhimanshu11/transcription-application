"""Hallucination / noise filtering. Pure functions, easy to unit test."""
import math, re

JUNK = [r"subscribe", r"thanks? for watching", r"thank you\.?$", r"please like", r"www\.", r"\.com\b",
        r"subtitles? by", r"amara\.org", r"♪", r"^\.+$", r"^you$", r"^bye\.?$"]
JUNK_RE = re.compile("|".join(JUNK), re.I)


def is_repetitive(text: str) -> bool:
    toks = text.split()
    if len(toks) >= 4:
        for n in (1, 2, 3):
            grams = [" ".join(toks[i:i + n]) for i in range(0, len(toks) - n + 1)]
            if grams and max(grams.count(g) for g in set(grams)) >= max(3, len(grams) * 0.6):
                return True
    return False


def judge(res: dict, peak_db: float, mode: str, min_peak_db=-45.0):
    """Decide what to do with a chunk result.
    Returns (action, flags) where action in keep|drop|unclear."""
    text = res["text"].strip()
    conf = math.exp(res["avg_logprob"]) if res["avg_logprob"] > -50 else 0.0
    flags = []
    if not text:
        return "drop", flags
    if JUNK_RE.search(text) and mode == "word_list":
        return "drop", flags
    if peak_db < min_peak_db:
        return "drop", flags
    if is_repetitive(text) or res["compression"] > 2.6:
        return "drop", flags
    if res["no_speech"] > 0.8 and res["avg_logprob"] < -1.0:
        return "drop", flags
    if res["avg_logprob"] < -1.8:
        return "unclear", ["unclear"]
    if res["avg_logprob"] < -0.9 or res["no_speech"] > 0.5:
        flags.append("uncertain")
    return "keep", flags


def confidence(res: dict) -> float:
    return round(math.exp(max(res["avg_logprob"], -10)), 3)
