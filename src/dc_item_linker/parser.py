"""Extracts item names written as [Item Name] from chat text."""

from __future__ import annotations

import re

# "[Name]" not directly followed by "(" - markdown links like [Name](url) are already linked.
BRACKETED = re.compile(r"\[([^\[\]\n]{2,100})\](?!\()")

# Recipe links from the game client read "[Profession: Item]". Wowhead lists
# the crafted item under its plain name, so the prefix has to go.
_PROFESSIONS = (
    # English
    "Alchemy", "Blacksmithing", "Cooking", "Enchanting", "Engineering",
    "First Aid", "Fishing", "Herbalism", "Inscription", "Jewelcrafting",
    "Leatherworking", "Mining", "Skinning", "Tailoring",
    # German
    "Alchemie", "Angeln", "Bergbau", "Erste Hilfe", "Ingenieurskunst",
    "Inschriftenkunde", "Juwelierskunst", "Kochkunst", "Kräuterkunde",
    "Kürschnerei", "Lederverarbeitung", "Schmiedekunst", "Schneiderei",
    "Verzauberkunst",
)
_PROFESSION_PREFIX = re.compile(
    r"^(?:" + "|".join(map(re.escape, _PROFESSIONS)) + r")\s*:\s*",
    re.IGNORECASE,
)


def extract_item_names(text: str, limit: int) -> list[str]:
    """Returns unique bracketed names in order of appearance, at most `limit`."""
    names: list[str] = []
    for match in BRACKETED.finditer(text):
        name = match.group(1).strip()
        if name and name.casefold() not in (n.casefold() for n in names):
            names.append(name)
        if len(names) == limit:
            break
    return names


def strip_profession(name: str) -> str:
    return _PROFESSION_PREFIX.sub("", name, count=1).strip()
