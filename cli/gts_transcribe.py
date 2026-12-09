"""CLI: python -m cli.gts_transcribe clip.wav [--language hi] [--type word_list] [--model small] [--format txt]"""
import argparse, sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.core.schema import Project
from app.core import pipeline, models_mgr
from app import exporters


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gts-transcribe")
    ap.add_argument("audio", nargs="+")
    ap.add_argument("--language", default="auto")
    ap.add_argument("--type", default="auto", choices=["auto", "word_list", "passage"])
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--glossary", help="text file, one word per line")
    ap.add_argument("--manual", help="manual transcript (.docx/.txt)")
    ap.add_argument("--format", default="txt", choices=list(exporters.EXT))
    ap.add_argument("--timestamp-format", default="HH:MM:SS:mmm")
    ap.add_argument("--layout", default="start_end", choices=["start_end", "start_only"])
    ap.add_argument("--wordlist-mode", default="per_word", choices=["per_word", "per_clip"])
    ap.add_argument("--save-next-to-audio", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--download-model", action="store_true")
    a = ap.parse_args(argv)
    if not models_mgr.local_path(a.model):
        if not a.download_model:
            sys.exit(f"Model '{a.model}' not installed. Re-run with --download-model.")
        models_mgr.download(a.model)
    gl = Path(a.glossary).read_text(encoding="utf-8").split() if a.glossary else []
    for f in a.audio:
        p = Project(audio_path=str(Path(f).resolve()), name=Path(f).name, language=a.language, clip_type=a.type,
                    model=a.model, glossary=gl, manual_transcript_path=a.manual)
        last = [-1]
        def prog(fr, msg):
            if int(fr * 20) != last[0]:
                last[0] = int(fr * 20); print(f"[{Path(f).name}] {fr:4.0%} {msg}", file=sys.stderr)
        pipeline.process(p, prog)
        print(f"# {p.name}: type={p.detected_type} ({p.type_reason}) lang={p.detected_language}", file=sys.stderr)
        opts = {"timestamp_format": a.timestamp_format, "layout": a.layout, "wordlist_mode": a.wordlist_mode}
        if a.save_next_to_audio:
            path, st = exporters.save_next_to_audio(p, a.format, opts, a.overwrite)
            print(f"{st}: {path}", file=sys.stderr)
        else:
            sys.stdout.buffer.write(exporters.render(a.format, p, opts))


if __name__ == "__main__":
    main()
