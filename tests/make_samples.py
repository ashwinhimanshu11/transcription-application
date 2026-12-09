"""Generate synthetic sample clips with espeak-ng (stand-ins until real team clips are supplied)."""
import subprocess, sys, wave, struct, tempfile, pathlib
OUT = pathlib.Path(__file__).resolve().parent.parent / "samples"
OUT.mkdir(exist_ok=True)

def tts(text, voice, speed=130):
    f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "-w", f, text], check=True)
    return f

def read(path):
    with wave.open(path) as w:
        return w.getframerate(), w.readframes(w.getnframes())

def build(parts, voice, name, gap):
    """parts: list of strings; gap: seconds of silence between."""
    rate = None; data = b""
    for p in parts:
        r, d = read(tts(p, voice))
        rate = r
        data += d + b"\x00\x00" * int(r * gap)
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data)
    print("wrote", name)

build(["The weather is very nice today.", "We are going to the market after lunch.",
       "Please bring your books tomorrow morning."], "en-us", "english_para_item1.wav", 0.7)
build(["apple", "table", "window", "garden", "mother", "river"], "en-us", "english_word_item1.wav", 1.5)
build(["पानी", "किताब", "घर", "दूध", "सुबह", "रात"], "hi", "hindi_word_item1.wav", 1.5)
build(["પાણી", "ઘર", "દૂધ", "સવાર"], "gu", "gujarati_word_item1.wav", 1.5)
