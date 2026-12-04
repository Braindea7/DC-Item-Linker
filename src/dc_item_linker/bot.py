"""Discord client: reads messages and adds Wowhead links as a reply, in a thread or inline (repost)."""

from __future__ import annotations

import asyncio
import logging

import aiohttp
import discord

from .auction import AuctionHouse
from .config import Config, LinkMode
from .history import PriceHistory
from .links import Link, render_inline, render_list, thread_name
from .parser import extract_item_names
from .wowhead import Wowhead

log = logging.getLogger(__name__)

WEBHOOK_NAME = "DC-Item-Linker"
MESSAGE_LIMIT = 2000
THREAD_ARCHIVE_MINUTES = 60


class ItemLinkerBot(discord.Client):
    def __init__(self, config: Config):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self._config = config
        self._session: aiohttp.ClientSession | None = None
        self._wowhead: Wowhead | None = None
        self._auction_house: AuctionHouse | None = None
        self._history: PriceHistory | None = None
        self._auction_task: asyncio.Task | None = None
        self._webhooks: dict[int, discord.Webhook] = {}  # text channel id -> our webhook there

    async def setup_hook(self) -> None:
        self._session = aiohttp.ClientSession()
        self._wowhead = Wowhead(self._session, self._config.wowhead_branch, self._config.wowhead_locale)
        if ah := self._config.auction:
            if ah.history_days:
                self._history = PriceHistory(ah.db_path, ah.history_days)
            self._auction_house = AuctionHouse(
                self._session, ah.client_id, ah.client_secret, ah.region, ah.ruleset, ah.house_id,
                refresh_seconds=ah.refresh_minutes * 60, history=self._history,
            )
            self._auction_task = asyncio.create_task(self._auction_house.run(), name="auction-house")

    async def close(self) -> None:
        if self._auction_task:
            self._auction_task.cancel()
        if self._session:
            await self._session.close()
        if self._history:
            self._history.close()
        await super().close()

    async def on_ready(self) -> None:
        ah = self._config.auction
        prices = f"AH {ah.region} ruleset {ah.ruleset} house {ah.house_id}" if ah else "no AH prices"
        log.info("Logged in as %s, link mode %s, %s", self.user, self._config.link_mode.value, prices)

    async def on_message(self, message: discord.Message) -> None:
        # Other bots and webhooks are deliberately allowed: guild chat bridges post that way.
        if self._is_own(message) or not self._is_watched(message.channel):
            return
        names = extract_item_names(message.content, self._config.max_links_per_message)
        # Resolve first; only items Wowhead actually knows are posted.
        links = [link for link in await asyncio.gather(*map(self._resolve, names)) if link]
        if len(links) < len(names):
            found = {link.name for link in links}
            log.info("No Wowhead item for %s in #%s", [n for n in names if n not in found], message.channel)
        if not links:
            return
        try:
            await self._deliver(message, links)
        except discord.HTTPException as error:
            log.warning("Could not post links in #%s: %s", message.channel, error)

    # --- delivery modes ------------------------------------------------------

    async def _deliver(self, message: discord.Message, links: list[Link]) -> None:
        mode = self._config.link_mode
        if mode is LinkMode.REPOST and await self._repost(message, links):
            return
        if mode is LinkMode.THREAD and isinstance(message.channel, discord.TextChannel):
            await self._post_in_thread(message, links)
            return
        await message.reply(render_list(links), mention_author=False, suppress_embeds=len(links) > 1)

    async def _post_in_thread(self, message: discord.Message, links: list[Link]) -> None:
        thread = await message.create_thread(name=thread_name(links), auto_archive_duration=THREAD_ARCHIVE_MINUTES)
        await thread.send(render_list(links), suppress_embeds=len(links) > 1)
        # Archived threads leave the channel list but stay reachable from the original message.
        try:
            await thread.edit(archived=True)
        except discord.HTTPException as error:
            log.warning("Could not archive thread %s: %s", thread.name, error)

    async def _repost(self, message: discord.Message, links: list[Link]) -> bool:
        """Sends a look-alike copy with inline links, then deletes the original.

        Returns False (the caller replies instead) if the message cannot be copied faithfully.
        """
        content = render_inline(message.content, links)
        if not _is_plain_text(message) or content == message.content or len(content) > MESSAGE_LIMIT:
            return False
        try:
            webhook, thread = await self._webhook_for(message.channel)
        except (discord.Forbidden, TypeError) as error:
            log.warning("Repost not possible in #%s (%s), replying instead", message.channel, error)
            return False
        await webhook.send(
            content,
            username=message.author.display_name,
            avatar_url=message.author.display_avatar.url,
            thread=thread or discord.utils.MISSING,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await message.delete()  # only after the copy is out, so nothing is lost on failure
        return True

    async def _webhook_for(self, channel) -> tuple[discord.Webhook, discord.Thread | None]:
        """Webhooks belong to the text channel; messages in its threads are sent with `thread=`."""
        thread = channel if isinstance(channel, discord.Thread) else None
        parent = thread.parent if thread else channel
        if not isinstance(parent, discord.TextChannel):
            raise TypeError(f"{type(parent).__name__} has no webhooks")
        if parent.id not in self._webhooks:
            ours = [hook for hook in await parent.webhooks() if hook.user == self.user]
            self._webhooks[parent.id] = ours[0] if ours else await parent.create_webhook(name=WEBHOOK_NAME)
        return self._webhooks[parent.id], thread

    # --- helpers -------------------------------------------------------------

    def _is_own(self, message: discord.Message) -> bool:
        """Own messages and own webhook copies - prevents relinking loops in repost mode."""
        own_webhook_ids = {hook.id for hook in self._webhooks.values()}
        return message.author == self.user or message.webhook_id in own_webhook_ids

    def _is_watched(self, channel) -> bool:
        watched = self._config.channel_ids
        return not watched or channel.id in watched or getattr(channel, "parent_id", None) in watched

    async def _resolve(self, name: str) -> Link | None:
        assert self._wowhead is not None
        item = await self._wowhead.resolve(name)
        if not item:
            return None
        ah = self._auction_house
        if ah and ah.ready:
            price = ah.price(item.id)
            stats = self._history.stats(item.id, price) if self._history else None
            return Link(name, item.name, self._wowhead.item_url(item), priced=True, price=price, stats=stats)
        return Link(name, item.name, self._wowhead.item_url(item))


def _is_plain_text(message: discord.Message) -> bool:
    """Only plain text survives a repost unchanged; anything richer keeps the original."""
    return not (message.attachments or message.embeds or message.stickers or message.reference or message.poll)
