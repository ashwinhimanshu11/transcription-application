import yaml
from functools import lru_cache
from .config import languages_file


@lru_cache
def registry() -> dict:
    data = yaml.safe_load(languages_file().read_text(encoding="utf-8"))
    return {l["code"]: l for l in data["languages"]}


def get(code: str) -> dict:
    r = registry()
    if code not in r:
        raise KeyError(f"Unknown language '{code}'. Add it to languages.yaml")
    return r[code]
