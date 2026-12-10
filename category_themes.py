"""
Central loader for category-specific UI themes (category_themes.json).
Keeping all theme imagery, accents, wording, and form hints here allows adding
or editing a category theme with only config and static image updates.
"""

import json
import os
from functools import lru_cache

THEME_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "category_themes.json"
)


@lru_cache(maxsize=1)
def load_category_themes() -> dict:
    """Load and cache category theme definitions from category_themes.json."""
    with open(THEME_CONFIG_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def get_category_theme(slug: str | None) -> dict | None:
    """Return theme dict for a category slug, or None if not found."""
    if not slug:
        return None
    return load_category_themes().get(slug.strip().lower())
