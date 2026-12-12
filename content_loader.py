"""Load JSON content files for public institutional pages without editing templates."""

from functools import lru_cache
import json
from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parent / "content"


@lru_cache(maxsize=16)
def _read_json(filename: str) -> dict:
    path = CONTENT_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_content(section: str) -> dict:
    """Return parsed config dictionary for a page section (e.g. 'about', 'about_ceo')."""
    if section == "site":
        return _read_json("site.json")
    return _read_json(f"{section}.json")


def clear_content_cache() -> None:
    """Clear in-process content cache (used by tests when mutating JSON)."""
    _read_json.cache_clear()
