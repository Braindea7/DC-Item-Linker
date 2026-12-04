"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum


class LinkMode(Enum):
    REPLY = "reply"  # answer the message
    THREAD = "thread"  # open a thread on the message and post the links there
    REPOST = "repost"  # replace the message with a webhook copy that has inline links


@dataclass(frozen=True)
class AuctionConfig:
    """WoW: Forever auction house to show prices from."""

    client_id: str
    client_secret: str = field(repr=False)
    house_id: int
    region: str = "eu"
    ruleset: int = 2
    refresh_minutes: float = 20
    history_days: int = 14  # 0 = no price history
    db_path: str = "data/prices.sqlite3"


@dataclass(frozen=True)
class Config:
    discord_token: str = field(repr=False)
    wowhead_branch: str = ""
    wowhead_locale: str = ""
    link_mode: LinkMode = LinkMode.REPLY
    channel_ids: frozenset[int] = frozenset()
    max_links_per_message: int = 5
    log_level: str = "INFO"
    auction: AuctionConfig | None = None  # None = no prices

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
            auction=_parse_auction(os.environ),
        )


def _parse_mode(raw: str) -> LinkMode:
    try:
        return LinkMode(raw.strip().lower())
    except ValueError:
        raise SystemExit(f"LINK_MODE must be one of {[m.value for m in LinkMode]}, got {raw!r}.") from None


def _parse_ids(raw: str) -> frozenset[int]:
    return frozenset(int(part) for part in raw.replace(" ", "").split(",") if part)


def _parse_auction(env) -> AuctionConfig | None:
    """Prices are on when AH_HOUSE_ID is set; then the Blizzard API credentials are required."""
    house = env.get("AH_HOUSE_ID", "").strip()
    if not house:
        return None
    client_id = env.get("BLIZZARD_CLIENT_ID", "").strip()
    client_secret = env.get("BLIZZARD_CLIENT_SECRET", "").strip()
    if not (client_id and client_secret):
        raise SystemExit("AH_HOUSE_ID is set, so BLIZZARD_CLIENT_ID and BLIZZARD_CLIENT_SECRET are required.")
    region = (env.get("AH_REGION", "").strip().lower() or "eu")
    if region not in ("eu", "us"):
        raise SystemExit(f"AH_REGION must be eu or us, got {region!r}.")
    return AuctionConfig(
        client_id=client_id,
        client_secret=client_secret,
        house_id=int(house),
        region=region,
        ruleset=int(env.get("AH_RULESET", "").strip() or 2),
        refresh_minutes=max(5.0, float(env.get("AH_REFRESH_MINUTES", "").strip() or 20)),
        history_days=max(0, int(env.get("AH_HISTORY_DAYS", "").strip() or 14)),
        db_path=env.get("AH_DB_PATH", "").strip() or "data/prices.sqlite3",
    )
