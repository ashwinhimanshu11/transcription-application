"""faster-whisper wrapper: model cache, language detect, per-segment and whole-passage transcription."""
import math, threading
import numpy as np
from .audio import SR
from . import models_mgr, languages

class NotEnoughMemory(RuntimeError):
    pass


_lock = threading.Lock()
_cache: dict = {}


_force_cpu = False


def device_info():
    import os
    if _force_cpu or os.environ.get("GTS_DEVICE", "").lower() == "cpu":
        return "cpu", "int8"
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


def _gpu_ready():
    try:
        import ctranslate2
        from . import cuda_libs
        return ctranslate2.get_cuda_device_count() > 0 and cuda_libs.available()
    except Exception:
        return False


def get_model(name: str):
    from faster_whisper import WhisperModel
    with _lock:
        if name in _cache:
            if _cache[name][1] == "cpu" and not _force_cpu and _gpu_ready():
                _cache.clear()   # GPU libraries arrived since: reload on the GPU
            else:
                return _cache[name][0]
        path = models_mgr.local_path(name)
        if path is None:
            raise RuntimeError(f"Model '{name}' is not downloaded yet.")
        dev, ctype = device_info()
        import os
        _cache.clear()  # keep only one model in RAM
        import gc, os as _os; gc.collect()
        if not _os.environ.get("GTS_SKIP_MEMCHECK"):
            need, have = models_mgr.MODELS[name]["ram_mb"], models_mgr.memory()["available_mb"]
            if have < need:
                smaller = [m for m in models_mgr.MODELS if models_mgr.MODELS[m]["ram_mb"] <= have and models_mgr.local_path(m)]
                raise NotEnoughMemory(
                    f"Not enough free memory to load '{name}': it needs about {need / 1000:.1f} GB free but only {have / 1000:.1f} GB is available. "
                    "Close other applications, or switch this clip to a smaller model" + (f" (e.g. '{smaller[0]}')." if smaller else " and download it from Models."))
        threads = max(1, (os.cpu_count() or 4) - 1)
        m = None
        if dev == "cuda":
            from . import cuda_libs
            if not cuda_libs.available():
                cuda_libs.ensure_in_background()   # fetch once in the background; CPU for now
                dev, ctype = "cpu", "int8"
        if dev == "cuda":
            try:   # CUDA libs (cuBLAS/cuDNN) may be missing; they load lazily, so run a tiny warm-up
                m = WhisperModel(str(path), device="cuda", compute_type=ctype, cpu_threads=threads)
                list(m.transcribe(np.zeros(SR, dtype=np.float32), language="en", beam_size=1, vad_filter=False)[0])
            except Exception:
                global _force_cpu
                _force_cpu = True
                m = None
                gc.collect()
                dev, ctype = "cpu", "int8"
        if m is None:
            m = WhisperModel(str(path), device=dev, compute_type=ctype, cpu_threads=threads)
        _cache[name] = (m, dev)
        return m


def detect_language(model, audio: np.ndarray, regions) -> tuple[str, float]:
    """Pick among *registered* languages only, using the longest speech (<=30s)."""
    reg = languages.registry()
    if regions:   # concatenate speech (not silence) up to 30s: single words are hard to identify alone
        parts, tot = [], 0.0
        for a, b in sorted(regions, key=lambda r: r[0]):
            parts.append(audio[int(a * SR): int(b * SR)]); tot += b - a
            if tot >= 28: break
        clip = np.concatenate(parts)[: 30 * SR]
    else:
        clip = audio[: 30 * SR]
    _, _, probs = model.detect_language(clip)
    probs = dict(probs)
    best = max(reg.values(), key=lambda l: probs.get(l["whisper"], 0))
    return best["code"], float(probs.get(best["whisper"], 0))


def _prompt(glossary, lang):
    if not glossary:
        return None
    return ", ".join(glossary[:200])


def transcribe_chunk(model, audio_slice: np.ndarray, lang: str, glossary=None, words=False):
    """Transcribe a short slice. Returns dict(text, avg_logprob, no_speech, compression, words)."""
    wl = languages.get(lang)["whisper"]
    if audio_slice.size < SR * 0.15:
        audio_slice = np.pad(audio_slice, (0, int(SR * 0.15) - audio_slice.size))
    segs, _ = model.transcribe(audio_slice, language=wl, beam_size=5, temperature=0.0,
                               condition_on_previous_text=False, vad_filter=False,
                               word_timestamps=words, initial_prompt=_prompt(glossary, lang),
                               no_speech_threshold=None, log_prob_threshold=None, compression_ratio_threshold=None)
    segs = list(segs)
    if not segs:
        return {"text": "", "avg_logprob": -5.0, "no_speech": 1.0, "compression": 0.0, "words": []}
    n = sum(max(1, len(s.tokens)) for s in segs)
    lp = sum(s.avg_logprob * max(1, len(s.tokens)) for s in segs) / n
    ws = []
    for s in segs:
        for w in (s.words or []):
            ws.append({"start": w.start, "end": w.end, "text": w.word.strip(), "prob": w.probability})
    return {"text": " ".join(s.text.strip() for s in segs).strip(), "avg_logprob": lp,
            "no_speech": max(s.no_speech_prob for s in segs),
            "compression": max(s.compression_ratio for s in segs), "words": ws}


def transcribe_passage_words(model, audio, lang, glossary=None, progress=None):
    """Whole-file transcription with word timestamps. VAD-gated to avoid hallucination in gaps."""
    wl = languages.get(lang)["whisper"]
    segs, info = model.transcribe(audio, language=wl, beam_size=5, temperature=0.0,
                                  condition_on_previous_text=False, word_timestamps=True,
                                  vad_filter=True, vad_parameters={"min_silence_duration_ms": 300},
                                  initial_prompt=_prompt(glossary, lang))
    words, lps = [], []
    total = info.duration or 1
    for s in segs:
        lps.append(s.avg_logprob)
        for w in (s.words or []):
            words.append({"start": w.start, "end": w.end, "text": w.word.strip(), "prob": w.probability,
                          "seg_lp": s.avg_logprob})
        if progress:
            progress(min(1.0, s.end / total))
    return words
