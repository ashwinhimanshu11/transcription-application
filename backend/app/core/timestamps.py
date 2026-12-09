"""Timestamp formatting. Add a format by adding to FORMATS."""


def _parts(sec: float):
    ms_total = int(round(max(sec, 0) * 1000))
    h, rem = divmod(ms_total, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return h, m, s, ms


FORMATS = {
    "HH:MM:SS:mmm": lambda t: "%02d:%02d:%02d:%03d" % _parts(t),
    "HH:MM:SS.mmm": lambda t: "%02d:%02d:%02d.%03d" % _parts(t),
    "H:MM:SS.mmm": lambda t: "%d:%02d:%02d.%03d" % _parts(t),
    "seconds": lambda t: "%.3f" % t,
}
DEFAULT_FORMAT = "HH:MM:SS:mmm"


def fmt(sec: float, kind: str = DEFAULT_FORMAT) -> str:
    return FORMATS[kind](sec)


def parse(s: str) -> float:
    """Parse any of the supported formats (and plain seconds) back to seconds."""
    s = s.strip()
    if ":" not in s:
        return float(s)
    # HH:MM:SS:mmm  or  HH:MM:SS.mmm
    if s.count(":") == 3:
        h, m, sec, ms = s.split(":")
        return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms.ljust(3, "0")[:3]) / 1000
    parts = s.split(":")
    if len(parts) == 3:
        h, m, sec = parts
        return int(h) * 3600 + int(m) * 60 + float(sec)
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    raise ValueError(s)
