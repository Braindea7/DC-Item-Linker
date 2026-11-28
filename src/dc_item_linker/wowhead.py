"""Resolves item names to Wowhead URLs via Wowhead's search endpoint."""

from __future__ import annotations

import json
import logging
import re
from collections import OrderedDict
from dataclasses import dataclass

import aiohttp

from .parser import strip_profession

log = logging.getLogger(__name__)

_BASE = "https://www.wowhead.com"
_USER_AGENT = "DC-Item-Linker/1.0"
_TIMEOUT = aiohttp.ClientTimeout(total=8)
_ITEMS_BLOCK = re.compile(r"items:\s*(\[.*?\n\t\])", re.DOTALL)
_CACHE_SIZE = 2048


@dataclass(frozen=True)
class Item:
    id: int
    name: str


def parse_search_response(body: str) -> list[Item]:
    """Wowhead answers `search?q=..&json` with a JS literal; only the items array is JSON."""
    match = _ITEMS_BLOCK.search(body)
    if not match:
        return []
    return [Item(id=raw["id"], name=raw["name"]) for raw in json.loads(match.group(1))]


def pick_best(items: list[Item], wanted: str) -> Item | None:
    """Prefers an exact name match (lowest id = original item), else Wowhead's top hit."""
    exact = [item for item in items if item.name.casefold() == wanted.casefold()]
    if exact:
        return min(exact, key=lambda item: item.id)
    return items[0] if items else None


class Wowhead:
    def __init__(self, session: aiohttp.ClientSession, branch: str = "", locale: str = ""):
        self._session = session
        self._prefix = _join(_BASE, branch, locale)
        # A localized search only knows localized names, so English is searched as a fallback.
        # Item ids are the same in every language, so links still point to the localized page.
        self._search_prefixes = tuple(dict.fromkeys((self._prefix, _join(_BASE, branch))))
        self._cache: OrderedDict[tuple[str, str], Item | None] = OrderedDict()

    def item_url(self, item: Item) -> str:
        return f"{self._prefix}/item={item.id}"

    async def resolve(self, name: str) -> Item | None:
        """Per language: tries the name without profession prefix first, then the name as written."""
        candidates = dict.fromkeys((strip_profession(name), name))
        for prefix in self._search_prefixes:
            for candidate in candidates:
                if item := await self._lookup(prefix, candidate):
                    return item
        return None

    async def _lookup(self, prefix: str, name: str) -> Item | None:
        key = (prefix, name.casefold())
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        items = await self._search(prefix, name)
        if items is None:  # network error: do not cache, retry next time
            return None
        self._remember(key, pick_best(items, name))
        return self._cache[key]

    def _remember(self, key: tuple[str, str], item: Item | None) -> None:
        self._cache[key] = item
        if len(self._cache) > _CACHE_SIZE:
            self._cache.popitem(last=False)

    async def _search(self, prefix: str, name: str) -> list[Item] | None:
        try:
            async with self._session.get(
                f"{prefix}/search",
                params={"q": name, "json": ""},
                headers={"User-Agent": _USER_AGENT},
                timeout=_TIMEOUT,
            ) as response:
                response.raise_for_status()
                return parse_search_response(await response.text())
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            log.warning("Wowhead lookup for %r failed: %s", name, error)
            return None


def _join(*parts: str) -> str:
    return "/".join(part for part in parts if part)
