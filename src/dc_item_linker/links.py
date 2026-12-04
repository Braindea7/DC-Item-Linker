"""Formats resolved items as Discord markdown: as a list, or inline in the original text."""

from __future__ import annotations

from dataclasses import dataclass

from .auction import Price
from .history import Stats, Verdict, sparkline
from .parser import BRACKETED

THREAD_NAME_LIMIT = 100
MIN_HISTORY_DAYS = 2  # a price history line with a single day says nothing
_VERDICT_ICONS = {Verdict.GOOD: "🟢", Verdict.NORMAL: "🟡", Verdict.HIGH: "🔴"}


@dataclass(frozen=True)
class Link:
    name: str  # as written in chat
    label: str  # item name from Wowhead
    url: str
    priced: bool = False  # auction data was available for this lookup
    price: Price | None = None  # with priced=True: None means not listed
    stats: Stats | None = None  # price history, if there is any


def format_money(copper: int) -> str:
    """12345 -> '1g 23s 45c'; zero parts are left out."""
    gold, rest = divmod(copper, 10_000)
    silver, copper = divmod(rest, 100)
    parts = [f"{value}{unit}" for value, unit in ((gold, "g"), (silver, "s"), (copper, "c")) if value]
    return " ".join(parts) or "0c"


def current_price(link: Link) -> str:
    if not link.priced:
        return ""
    if link.price is None:
        return "AH: not listed"
    cheapest = ", ".join(f"{format_money(unit)} ×{units}" for unit, units in link.price.levels)
    return f"AH: {cheapest} ({link.price.quantity} listed)"


def verdict(stats: Stats | None) -> str:
    """'🟢 good price (-18%)', empty without a verdict."""
    if not stats or not stats.verdict:
        return ""
    change = f" ({stats.change:+.0%})" if stats.change is not None else ""
    return f"{_VERDICT_ICONS[stats.verdict]} {stats.verdict.value}{change}"


def history_note(stats: Stats) -> str:
    """'14d ▂▃▅▃▁ · median 1g 50s · low 1g 10s · high 2g · 🟢 good price (-18%)'"""
    parts = [
        f"{stats.days}d {sparkline(stats.daily)}",
        f"median {format_money(stats.median)}",
        f"low {format_money(stats.low)}",
        f"high {format_money(stats.high)}",
    ]
    return " · ".join(parts + [verdict(stats)] if stats.verdict else parts)


def render_list(links: list[Link]) -> str:
    """One line per item; with enough price history a second, small line (Discord '-#' subtext).

    Until the history covers MIN_HISTORY_DAYS, a verdict (if any) goes on the first line instead.
    """
    lines = []
    for link in links:
        price = current_price(link)
        line = f"[{link.label}]({link.url})" + (f" · {price}" if price else "")
        if link.stats and link.stats.days >= MIN_HISTORY_DAYS:
            lines += [line, f"-# {history_note(link.stats)}"]
        else:
            note = verdict(link.stats)
            lines.append(line + (f" · {note}" if note else ""))
    return "\n".join(lines)


def cheapest_price(link: Link) -> str:
    """Short form for inline use: only the cheapest price level."""
    if not link.priced:
        return ""
    return "AH: not listed" if link.price is None else f"AH: {format_money(link.price.unit)}"


def render_inline(content: str, links: list[Link]) -> str:
    """Turns each [Name] with a found item into [Name](<url>); the <> suppresses link previews.

    Inline there is only room for the cheapest price and the verdict, so the sentence stays readable.
    """
    by_name = {link.name.casefold(): link for link in links}

    def link_or_keep(match) -> str:
        link = by_name.get(match.group(1).strip().casefold())
        if not link:
            return match.group(0)
        note = " ".join(part for part in (cheapest_price(link), verdict(link.stats)) if part)
        return f"[{match.group(1)}](<{link.url}>)" + (f" ({note})" if note else "")

    return BRACKETED.sub(link_or_keep, content)


def thread_name(links: list[Link]) -> str:
    name = "🔗 " + ", ".join(link.label for link in links)
    return name if len(name) <= THREAD_NAME_LIMIT else name[: THREAD_NAME_LIMIT - 1] + "…"
