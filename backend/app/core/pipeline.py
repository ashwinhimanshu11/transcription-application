"""Orchestrates the full local pipeline for one clip."""
import os, time
from pathlib import Path
from . import audio as A, vad, classify, transcribe as T, filters, sentences, manual, languages
from .schema import Project, Segment, Word


def _noop(*a, **k): ...


def process(p: Project, progress=_noop, should_cancel=lambda: False) -> Project:
    """progress(fraction, message). Mutates and returns the project."""
    progress(0.02, "Decoding audio")
    audio = A.decode(p.audio_path)
    p.duration = round(len(audio) / A.SR, 3)

    progress(0.06, "Detecting speech and pauses")
    regions = vad.detect_regions(audio)
    # classification
    if p.clip_type in ("word_list", "passage"):
        p.detected_type, p.type_reason = p.clip_type, "set manually"
        _, auto_reason = classify.classify(regions, p.duration, Path(p.audio_path).name)
        p.type_reason += f" (auto would say: {auto_reason})"
    else:
        p.detected_type, p.type_reason = classify.classify(regions, p.duration, Path(p.audio_path).name)
    ctype = p.detected_type

    progress(0.10, f"Loading model {p.model}")
    model = T.get_model(p.model)

    if p.language == "auto":
        progress(0.14, "Detecting language")
        p.detected_language, prob = T.detect_language(model, audio, regions)
        lang = p.detected_language
    else:
        lang = p.detected_language = p.language
    languages.get(lang)

    segs: list[Segment] = []
    asr_words = []
    manual_rows = manual.parse_manual(p.manual_transcript_path) if p.manual_transcript_path else None

    if ctype == "word_list":
        if manual_rows is None:
            n = max(1, len(regions))
            for k, (a, b) in enumerate(regions):
                if should_cancel(): raise RuntimeError("cancelled")
                pa, pb = max(0, a - 0.25), min(p.duration, b + 0.25)
                sl = audio[int(pa * A.SR): int(pb * A.SR)]
                res = T.transcribe_chunk(model, sl, lang, p.glossary)
                action, flags = filters.judge(res, vad.peak_db(audio, a, b), "word_list")
                if action == "drop":
                    pass
                elif action == "unclear":
                    segs.append(Segment(start=round(a, 3), end=round(b, 3), text="[unclear]",
                                        confidence=filters.confidence(res), flags=flags))
                else:
                    segs.append(Segment(start=round(a, 3), end=round(b, 3), text=res["text"].strip(" .,"),
                                        confidence=filters.confidence(res), flags=flags))
                progress(0.18 + 0.78 * (k + 1) / n, f"Transcribed {k + 1}/{n} words")
    else:
        if manual_rows is None or True:
            words = T.transcribe_passage_words(model, audio, lang, p.glossary,
                                               progress=lambda f: progress(0.18 + 0.7 * f, "Transcribing"))
            asr_words = words
            if manual_rows is None:
                for g in sentences.group_words(words, lang):
                    s, e = sentences.snap_to_regions(g[0]["start"], g[-1]["end"], regions)
                    lp = sum(w["seg_lp"] for w in g) / len(g)
                    res = {"avg_logprob": lp, "text": sentences.join_words(g), "no_speech": 0, "compression": 1.0}
                    action, flags = filters.judge(res, vad.peak_db(audio, s, e), "passage")
                    if action == "drop":
                        continue
                    segs.append(Segment(start=round(s, 3), end=round(e, 3),
                                        text="[unclear]" if action == "unclear" else res["text"],
                                        confidence=filters.confidence(res), flags=flags,
                                        words=[Word(start=round(w["start"], 3), end=round(w["end"], 3),
                                                    text=w["text"], prob=round(w["prob"], 3)) for w in g]))

    if manual_rows is not None:
        progress(0.92, "Merging manual transcript")
        merged, report = manual.merge_with_asr(manual_rows, asr_words, regions, lang, ctype)
        segs = [Segment(start=m["start"], end=m["end"], text=m["text"], flags=m.get("flags", [])) for m in merged]
        p.manual_report = report

    p.segments = segs
    p.status = "done"
    p.updated = time.time()
    progress(1.0, "Done")
    return p
