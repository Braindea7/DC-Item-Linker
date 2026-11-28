"""Formats resolved items as Discord markdown: as a list, or inline in the original text."""

from __future__ import annotations

from dataclasses import dataclass

from .parser import BRACKETED

THREAD_NAME_LIMIT = 100


@dataclass(frozen=True)
class Link:
    name: str  # as written in chat
    label: str  # item name from Wowhead
    url: str


def render_list(links: list[Link]) -> str:
    return "\n".join(f"[{link.label}]({link.url})" for link in links)


def render_inline(content: str, links: list[Link]) -> str:
    """Turns each [Name] with a found item into [Name](<url>); the <> suppresses link previews."""
    urls = {link.name.casefold(): link.url for link in links}

    def link_or_keep(match) -> str:
        url = urls.get(match.group(1).strip().casefold())
        return f"[{match.group(1)}](<{url}>)" if url else match.group(0)

    return BRACKETED.sub(link_or_keep, content)


def thread_name(links: list[Link]) -> str:
    name = "🔗 " + ", ".join(link.label for link in links)
    return name if len(name) <= THREAD_NAME_LIMIT else name[: THREAD_NAME_LIMIT - 1] + "…"
