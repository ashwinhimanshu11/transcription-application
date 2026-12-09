"""Exporters: pure functions. rows = build_rows(project, opts) -> render(fmt, rows, opts) -> bytes."""
import csv, io, json
from ..core.timestamps import fmt as tfmt
from ..core.schema import Project

DEFAULT_OPTS = {
    "timestamp_format": "HH:MM:SS:mmm",
    "layout": "start_end",          # start_end | start_only
    "wordlist_mode": "per_word",    # per_word | per_clip
    "passage_mode": "sentence",     # sentence | word
    "mark_uncertain": True,         # append [?] to uncertain segments
}
EXT = {"txt": ".txt", "docx": ".docx", "csv": ".csv", "srt": ".srt", "json": ".json"}


def build_rows(p: Project, opts: dict):
    o = {**DEFAULT_OPTS, **(opts or {})}
    ctype = p.detected_type if p.clip_type == "auto" else p.clip_type
    segs = sorted(p.segments, key=lambda s: s.start)
    rows = []
    if ctype == "word_list" and o["wordlist_mode"] == "per_clip" and segs:
        rows = [{"start": segs[0].start, "end": segs[-1].end, "text": ", ".join(_t(s, o) for s in segs)}]
    elif ctype != "word_list" and o["passage_mode"] == "word":
        for s in segs:
            if s.words:
                rows += [{"start": w.start, "end": w.end, "text": w.text} for w in s.words]
            else:
                rows.append({"start": s.start, "end": s.end, "text": _t(s, o)})
    else:
        rows = [{"start": s.start, "end": s.end, "text": _t(s, o)} for s in segs]
    return rows, o


def _t(s, o):
    t = s.text
    if o["mark_uncertain"] and "uncertain" in s.flags and "[?]" not in t:
        t += " [?]"
    return t


def _ts(r, o):
    f = o["timestamp_format"]
    if o["layout"] == "start_only":
        return tfmt(r["start"], f), None
    return tfmt(r["start"], f), tfmt(r["end"], f)


def render(kind: str, p: Project, opts: dict) -> bytes:
    rows, o = build_rows(p, opts)
    return globals()["_" + kind](p, rows, o)


def _txt(p, rows, o):
    out = []
    for r in rows:
        a, b = _ts(r, o)
        out.append(f"{a} - {b}  {r['text']}" if b else f"{a}  {r['text']}")
    return ("\n".join(out) + "\n").encode("utf-8")


def _csv(p, rows, o):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Start", "End", "Transcript"] if o["layout"] == "start_end" else ["Start", "Transcript"])
    for r in rows:
        a, b = _ts(r, o)
        w.writerow([a, b, r["text"]] if b else [a, r["text"]])
    return ("﻿" + buf.getvalue()).encode("utf-8")   # BOM so Excel shows Devanagari/Gujarati correctly


def _srt(p, rows, o):
    def t(x):
        ms = int(round(x * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    out = []
    for i, r in enumerate(rows, 1):
        end = r["end"] if r["end"] > r["start"] else r["start"] + 0.5
        out.append(f"{i}\n{t(r['start'])} --> {t(end)}\n{r['text']}\n")
    return "\n".join(out).encode("utf-8")


def _json(p, rows, o):
    return json.dumps({"audio": p.name, "duration": p.duration, "language": p.detected_language,
                       "type": p.detected_type, "model": p.model,
                       "segments": [s.model_dump() for s in sorted(p.segments, key=lambda s: s.start)]},
                      ensure_ascii=False, indent=2).encode("utf-8")


def _docx(p, rows, o):
    import docx
    from docx.oxml.ns import qn
    d = docx.Document()
    two = o["layout"] == "start_end"
    t = d.add_table(rows=1, cols=3 if two else 2)
    t.style = "Table Grid"
    hdr = ["Start", "End", "Transcript"] if two else ["Start", "Transcript"]
    for c, h in zip(t.rows[0].cells, hdr):
        c.text = h
        for r in c.paragraphs[0].runs: r.bold = True
    for r in rows:
        a, b = _ts(r, o)
        cells = t.add_row().cells
        vals = [a, b, r["text"]] if two else [a, r["text"]]
        for c, v in zip(cells, vals):
            c.text = v
            for run in c.paragraphs[0].runs:   # make sure Indic scripts pick a complex-script font
                rpr = run._element.get_or_add_rPr()
                rf = rpr.find(qn("w:rFonts"))
                if rf is None:
                    from docx.oxml import OxmlElement
                    rf = OxmlElement("w:rFonts"); rpr.append(rf)
                rf.set(qn("w:cs"), "Nirmala UI")
    buf = io.BytesIO(); d.save(buf)
    return buf.getvalue()


def save_next_to_audio(p: Project, kind: str, opts: dict, overwrite=False):
    """Save beside the source audio as <audio-stem>.<ext>. Never overwrites silently:
    returns (path, 'exists') if the file is present and overwrite is False."""
    from pathlib import Path
    target = Path(p.audio_path).with_suffix(EXT[kind])
    if target.exists() and not overwrite:
        return str(target), "exists"
    target.write_bytes(render(kind, p, opts))
    return str(target), "saved"
