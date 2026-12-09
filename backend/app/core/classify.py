"""Word-list vs passage heuristic. Returns (type, reason) so the UI can show *why*."""
import re
import statistics


def classify(regions, duration, filename=""):
    name = filename.lower()
    if re.search(r"para|passage|sentence", name):
        hint = "passage"
    elif re.search(r"word", name):
        hint = "word_list"
    else:
        hint = None

    n = len(regions)
    if n == 0:
        return hint or "passage", "no speech detected"
    lens = [b - a for a, b in regions]
    gaps = [regions[i + 1][0] - regions[i][1] for i in range(n - 1)]
    med_len = statistics.median(lens)
    med_gap = statistics.median(gaps) if gaps else 0
    score = 0.0   # >0 => word list
    notes = []
    if n >= 3 and med_len < 1.6:
        score += 1; notes.append(f"{n} short segments (median {med_len:.1f}s)")
    if med_gap >= 0.9:
        score += 1; notes.append(f"long regular pauses (median {med_gap:.1f}s)")
    if med_len > 2.5:
        score -= 1.5; notes.append(f"long speech runs (median {med_len:.1f}s)")
    if gaps and med_gap < 0.5:
        score -= 1; notes.append(f"short pauses (median {med_gap:.1f}s)")
    heur = "word_list" if score > 0 else "passage"
    reason = "; ".join(notes) or "no strong signal"
    if hint and hint != heur:
        # filename is a hint, audio evidence wins only when strong
        if abs(score) >= 2:
            return heur, f"audio looks like {heur} ({reason}) — overrides filename hint '{hint}'"
        return hint, f"filename hint '{hint}' (audio: {reason})"
    if hint:
        return hint, f"filename hint + audio agree ({reason})"
    return heur, reason
