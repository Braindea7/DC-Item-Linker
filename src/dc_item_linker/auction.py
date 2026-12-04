"""Lowest auction house prices from Blizzard's (unofficial) WoW: Forever auction API.

Blizzard has no per-item lookup: each house is published as one snapshot of all listings, refreshed about
hourly. A background task downloads the configured house, reduces it to the lowest unit price per item and
keeps that in memory. Chat lookups never wait for Blizzard.

Forever auctions live under a *ruleset*, not a connected realm:
    /data/wow/ruleset/{ruleset}/auctions/index              houses (ids and names)
    /data/wow/ruleset/{ruleset}/auctions/{house}            regular auctions, `buyout` per stack
    /data/wow/ruleset/{ruleset}/auctions/{house}/commodities  stackables, `unit_price`
all with ?namespace=dynamic-forever-{region}.
"""

from __future__ import annotations

import asyncio
import base64
import heapq
import logging
import statistics
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING

import aiohttp
from yarl import URL

if TYPE_CHECKING:
    from .history import PriceHistory

log = logging.getLogger(__name__)

_TOKEN_URL = "https://oauth.battle.net/token"
_TIMEOUT = aiohttp.ClientTimeout(total=120)  # a busy house is ~5 MB gzipped JSON
_TOKEN_MARGIN = 300  # renew the access token this many seconds before it expires


KEEP = 3  # cheapest price levels kept per item


@dataclass(frozen=True)
class Price:
    """The cheapest price levels of an item, as the in-game auction house groups them.

    The API returns every listing on its own, so several sellers at the same unit price are several entries.
    The game shows them as one row (price, total units); so does this class.
    """

    levels: tuple[tuple[int, int], ...]  # (unit price in copper, units) of the up to KEEP cheapest levels, ascending
    quantity: int  # units listed in total, all levels

    @property
    def unit(self) -> int:
        """The cheapest price level."""
        return self.levels[0][0]

    @property
    def lowest(self) -> tuple[int, ...]:
        return tuple(unit for unit, _ in self.levels)

    @property
    def reference(self) -> int:
        """Median of the cheapest price levels: one bait or scam listing does not move it."""
        return round(statistics.median(self.lowest))


def _to_price(units_at: dict[int, int], quantity: int) -> Price:
    return Price(tuple(heapq.nsmallest(KEEP, units_at.items())), quantity)


def lowest_prices(auctions: Iterable[dict], field: str) -> dict[int, Price]:
    """The KEEP cheapest price levels and the listed quantity per item id.

    `field` is `buyout` (regular auctions, price of the whole stack) or `unit_price` (commodities).
    Auctions without that field (bid-only) are skipped: a missing price is not a price of zero.
    """
    units_at: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))  # item -> unit price -> units
    totals: dict[int, int] = defaultdict(int)
    for auction in auctions:
        try:
            item_id, quantity, amount = auction["item"]["id"], auction.get("quantity", 1), auction[field]
        except (KeyError, TypeError):
            continue
        if quantity <= 0:
            continue
        unit = round(amount / quantity) if field == "buyout" else amount
        units_at[item_id][unit] += quantity
        totals[item_id] += quantity
    return {item_id: _to_price(levels, totals[item_id]) for item_id, levels in units_at.items()}


def merge(*parts: dict[int, Price]) -> dict[int, Price]:
    """Combines price levels of several sources; equal unit prices become one level.

    Exact: a level among the KEEP cheapest of the union is also among the KEEP cheapest of its own part.
    """
    units_at: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    totals: dict[int, int] = defaultdict(int)
    for part in parts:
        for item_id, price in part.items():
            for unit, units in price.levels:
                units_at[item_id][unit] += units
            totals[item_id] += price.quantity
    return {item_id: _to_price(levels, totals[item_id]) for item_id, levels in units_at.items()}


def house_names(index: dict) -> dict[int, str]:
    """House id -> name from an auctions index; names come as {"en_US": ...} or plain strings."""
    houses = next((value for value in index.values() if isinstance(value, list)), [])
    names = {}
    for house in houses:
        if isinstance(house, dict) and "id" in house:
            name = house.get("name", "")
            names[house["id"]] = next(iter(name.values()), "") if isinstance(name, dict) else str(name)
    return names


class AuctionHouse:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        client_id: str,
        client_secret: str,
        region: str,
        ruleset: int,
        house_id: int,
        refresh_seconds: float,
        history: PriceHistory | None = None,
    ):
        self._session = session
        self._basic_auth = "Basic " + base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        self._history = history
        self._namespace = f"dynamic-forever-{region}"
        self._base = URL(f"https://{region}.api.blizzard.com/data/wow/ruleset/{ruleset}/auctions")
        self._house_id = house_id
        self._house_url = self._base / str(house_id)
        self._commodities_url: URL | None = None
        self._refresh_seconds = refresh_seconds
        self._token = ""
        self._token_expires = 0.0
        self._last_modified: dict[str, str] = {}  # url -> Last-Modified, for conditional requests
        self._parts: dict[str, dict[int, Price]] = {}  # "auctions" / "commodities" -> prices
        self._prices: dict[int, Price] | None = None  # None until the first snapshot is loaded

    @property
    def ready(self) -> bool:
        return self._prices is not None

    def price(self, item_id: int) -> Price | None:
        """Lowest price of an item, None if it is not listed (or no snapshot is loaded yet)."""
        return (self._prices or {}).get(item_id)

    async def run(self) -> None:
        """Loads the house list once, then refreshes the snapshot forever."""
        await self._check_house()
        while True:
            try:
                await self.refresh()
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as error:
                log.warning("Auction house refresh failed: %s", error)
            await asyncio.sleep(self._refresh_seconds)

    async def refresh(self) -> None:
        changed = False
        regular = await self._get(self._house_url)
        if regular is not None:  # None = not modified since the last download
            changed = True
            self._parts["auctions"] = lowest_prices(regular.get("auctions", []), "buyout")
            href = (regular.get("commodities") or {}).get("href")
            self._commodities_url = URL(href) if href else None
            if not href:
                self._parts.pop("commodities", None)
        if self._commodities_url is not None:
            commodities = await self._get(self._commodities_url)
            if commodities is not None:
                changed = True
                self._parts["commodities"] = lowest_prices(commodities.get("auctions", []), "unit_price")
        if not changed:
            return
        prices = merge(*self._parts.values())
        if prices == self._prices:  # same snapshot again (no Last-Modified support): store it only once
            return
        self._prices = prices
        log.info("Auction house %s: prices for %d items", self._house_id, len(self._prices))
        if self._history:
            self._history.record(self._snapshot_time(), self._prices)

    def _snapshot_time(self) -> int:
        """Blizzard's Last-Modified, so a snapshot downloaded twice (e.g. after a restart) is stored once."""
        times = []
        for value in self._last_modified.values():
            try:
                times.append(int(parsedate_to_datetime(value).timestamp()))
            except (TypeError, ValueError):
                pass
        return max(times, default=int(time.time()))

    async def _check_house(self) -> None:
        """Logs the available houses (helps choosing AH_HOUSE_ID) and warns if ours is missing."""
        try:
            index = await self._get(self._base / "index")
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            log.warning("Could not load the auction house list: %s", error)
            return
        names = house_names(index or {})
        log.info("Auction houses: %s", ", ".join(f"{id_} {name}" for id_, name in sorted(names.items())))
        if names and self._house_id not in names:
            log.warning("AH_HOUSE_ID %s is not in that list", self._house_id)

    async def _get(self, url: URL, retry: bool = True) -> dict | None:
        """GET with namespace and bearer token. Returns None on 304 Not Modified."""
        url = url.update_query(namespace=self._namespace)
        headers = {"Authorization": f"Bearer {await self._access_token()}"}
        if modified := self._last_modified.get(str(url)):
            headers["If-Modified-Since"] = modified
        async with self._session.get(url, headers=headers, timeout=_TIMEOUT) as response:
            if response.status == 401 and retry:  # token revoked or expired early
                self._token = ""
                return await self._get(url, retry=False)
            if response.status == 304:
                return None
            response.raise_for_status()
            body = await response.json(content_type=None)
            if modified := response.headers.get("Last-Modified"):
                self._last_modified[str(url)] = modified
            return body

    async def _access_token(self) -> str:
        if not self._token or time.monotonic() >= self._token_expires:
            async with self._session.post(
                _TOKEN_URL,
                data={"grant_type": "client_credentials"},
                headers={"Authorization": self._basic_auth},
                timeout=_TIMEOUT,
            ) as response:
                response.raise_for_status()
                body = await response.json(content_type=None)
            self._token = body["access_token"]
            self._token_expires = time.monotonic() + body.get("expires_in", 3600) - _TOKEN_MARGIN
        return self._token
