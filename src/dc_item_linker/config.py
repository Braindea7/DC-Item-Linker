"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum


class LinkMode(Enum):
    REPLY = "reply"  # answer the message
    THREAD = "thread"  # open a thread on the message and post the links there
    REPOST = "repost"  # replace the message with a webhook copy that has inline links


@dataclass(frozen=True)
class Config:
    discord_token: str
    wowhead_branch: str = ""
    wowhead_locale: str = ""
    link_mode: LinkMode = LinkMode.REPLY
    channel_ids: frozenset[int] = frozenset()
    max_links_per_message: int = 5
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Config:
        token = os.environ.get("DISCORD_TOKEN", "").strip()
        if not token:
            raise SystemExit("DISCORD_TOKEN is not set.")
        return cls(
            discord_token=token,
            wowhead_branch=os.environ.get("WOWHEAD_BRANCH", "").strip("/ "),
            wowhead_locale=os.environ.get("WOWHEAD_LOCALE", "").strip("/ "),
            link_mode=_parse_mode(os.environ.get("LINK_MODE", "reply")),
            channel_ids=_parse_ids(os.environ.get("CHANNEL_IDS", "")),
            max_links_per_message=int(os.environ.get("MAX_LINKS_PER_MESSAGE", "5")),
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        )


def _parse_mode(raw: str) -> LinkMode:
    try:
        return LinkMode(raw.strip().lower())
    except ValueError:
        raise SystemExit(f"LINK_MODE must be one of {[m.value for m in LinkMode]}, got {raw!r}.") from None


def _parse_ids(raw: str) -> frozenset[int]:
    return frozenset(int(part) for part in raw.replace(" ", "").split(",") if part)
