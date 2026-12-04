# DC-Item-Linker

A small, self-hosted Discord bot that turns `[Item Name]` in chat into a [Wowhead](https://www.wowhead.com) link.

It is built for **World of Warcraft guild chat bridges**. In-game item links arrive in Discord as plain text,
e.g. `[Engineering: Arcanite Dragonling]`. The bot reads along passively; nobody has to type a slash command.

```
#in-game-chat
  Thrall: who can craft [Engineering: Arcanite Dragonling]?
    └─ 🧵 🔗 Arcanite Dragonling
         DC-Item-Linker: Arcanite Dragonling → https://www.wowhead.com/forever/item=16022
```

## Features

- **Passive:** every message is scanned for `[...]`, including messages from bridges, other bots and webhooks.
- **Only real items:** each name is looked up first. Unknown names are ignored silently (and logged).
- **Profession links:** prefixes such as `Engineering:` or `Ingenieurskunst:` are stripped, so the crafted item is found.
- **Any WoW version and language:** Retail, WoW: Forever, Classic, … in English, German, French, …
  A localized search falls back to English, so mixed-language chats work.
- **Three output modes:** reply, thread or inline repost (see [Link modes](#link-modes)).
- **Auction house prices (WoW: Forever, optional):** current lowest price from one auction house you choose, plus
  a self-built 14-day price history with median, trend and a buy verdict (see [Auction house prices](#auction-house-prices)).
- **Lightweight:** one container of about 200 MB that runs as non-root, with an in-memory cache. The only database
  is the optional SQLite price history.

## Quick start (Docker)

1. **Create the bot** at <https://discord.com/developers/applications> → *New Application* → *Bot*:
   - *Reset Token* and copy it.
   - Turn on **Message Content Intent** under *Privileged Gateway Intents*.
   - Recommended: make the app private (see [Keep the app private](#keep-the-app-private)).
2. **Invite the bot**: replace `YOUR_APP_ID` with the *Application ID* (page *General Information*):
   ```
   https://discord.com/oauth2/authorize?client_id=YOUR_APP_ID&scope=bot&permissions=309774593024
   ```
   This covers all three modes. For `thread` only, the bot needs: *View Channels*, *Read Message History*,
   *Create Public Threads* and *Send Messages in Threads*.
3. **Configure and run:**
   ```sh
   git clone https://github.com/Braindea7/DC-Item-Linker.git
   cd DC-Item-Linker
   cp .env.example .env    # set DISCORD_TOKEN, WOWHEAD_BRANCH, LINK_MODE, ...
   docker compose up -d --build
   docker compose logs -f  # "Logged in as ..., link mode thread"
   ```

Without Compose:

```sh
docker build -t dc-item-linker .
docker run -d --name dc-item-linker --restart unless-stopped --env-file .env dc-item-linker
```

### Keep the app private

Each instance runs with one fixed configuration (WoW version, language, mode) on your own host. A public bot
would let any server use your instance and your Wowhead quota with your settings. Others should host their own
copy instead. Unverified apps are also limited to 100 servers.

Discord requires this order:

1. *Installation* → **Install Link: None** → *Save Changes*. Also turn off **User Install**; only **Guild Install**
   is needed. Without this step, Discord rejects the next one with "Private applications cannot have a default
   authorization link".
2. *Bot* → turn off **Public Bot** → *Save Changes*.

The bot stays on servers it already joined. As the owner, you can still invite it with the link from step 2 above.

## Configuration

All settings are environment variables (`.env`):

| Variable | Default | Meaning |
|---|---|---|
| `DISCORD_TOKEN` | – | **required** |
| `WOWHEAD_BRANCH` | *(empty = Retail)* | WoW version as Wowhead path: `forever`, `classic`, `mop-classic`, `cata`, `ptr` |
| `WOWHEAD_LOCALE` | *(empty = English)* | `de`, `fr`, `es`, `it`, `pt`, `ru`, `ko`, `cn`. Language of the links; searched first, then English |
| `LINK_MODE` | `reply` | `reply`, `thread` or `repost` |
| `CHANNEL_IDS` | *(all)* | Comma-separated channel IDs to watch; their threads are included |
| `MAX_LINKS_PER_MESSAGE` | `5` | Upper limit per message |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, … |
| `AH_HOUSE_ID` | *(empty = no prices)* | Auction house to price items from, see below |
| `BLIZZARD_CLIENT_ID` / `BLIZZARD_CLIENT_SECRET` | – | Blizzard API client, required with `AH_HOUSE_ID` |
| `AH_REGION` | `eu` | `eu` or `us` |
| `AH_RULESET` | `2` | Any valid ruleset (`1` PvP, `2` Normal, `3` Roleplay, `15` Roleplay PvP); it does not filter |
| `AH_REFRESH_MINUTES` | `20` | How often the snapshot is checked (minimum 5; Blizzard updates about hourly) |
| `AH_HISTORY_DAYS` | `14` | Days of price history to keep; `0` = no history |
| `AH_DB_PATH` | `data/prices.sqlite3` | SQLite file of the price history |

## Auction house prices

Only for **WoW: Forever**. Blizzard publishes Forever auctions under a *ruleset* instead of a connected realm. The
API is undocumented; this bot uses the routes reported by the community
(`/data/wow/ruleset/{ruleset}/auctions/{house}` and `/commodities`, namespace `dynamic-forever-{region}`).

1. Create an API client at <https://develop.battle.net/access/clients> and put its ID and secret into `.env`.
2. Set `AH_REGION` and `AH_HOUSE_ID`. At startup the bot logs all houses with ID and name. Blizzard names them only
   "Alliance/Horde/Blackwater Auction House", so the realm type comes from community findings (unofficial, same IDs in
   EU and US):

   | Realm type | Alliance | Horde | Blackwater (neutral) |
   |---|---|---|---|
   | PvP | `110` | `113` | `116` |
   | Normal (PvE) | `111` | `114` | `117` |
   | *(empty, unused)* | `112` | `115` | `118` |
   | Roleplay | `119` | `120` | `121` |
   | Roleplay PvP | `123` | `124` | `125` |

   Every ruleset lists all 15 houses with identical content. `AH_RULESET` must be valid but does not filter; the house
   ID decides. To be sure, compare a rarely listed item with the in-game auction house.

There is no per-item API. The bot downloads the whole house in the background (several MB, only when it changed),
keeps the three cheapest price levels per item and answers from memory. The first prices appear a few seconds after
startup.

```
Arcanite Bar · AH: 34g 50s ×1, 34g 75s 75c ×10, 34g 75s 87c ×1 (419 listed)
14d ▃▄▅▅▆▄▃▂▂▃▄▃▂▁ · median 1g 50s · low 1g 10s · high 2g · 🟢 good price (-18%)
```

- **Price:** the up to three cheapest price levels with their units, as the in-game auction house shows them, and
  the total units listed. The API returns every seller's listing separately; listings with the same unit price
  (buyout ÷ stack size) are combined into one level. Bid-only auctions are ignored. Items that are not on sale show
  "not listed".
- **Reference price:** the median of those three price levels. A single bait or scam listing (e.g. one unit far below
  or above market) does not move it. History and verdict are based on it.
- **History:** every new snapshot is stored in SQLite with all three price levels and their units. Old rows are deleted after
  `AH_HISTORY_DAYS`. The sparkline shows the median reference price per day.
- **Verdict:** current reference price against the median of the period: ≤ −15 % 🟢 good price,
  ≥ +15 % 🔴 above average, otherwise 🟡 normal. It needs at least 12 snapshots, so it shows up after about half a day.
- `reply` and `thread` add the history as a small second line once it covers two days; before that, the verdict
  (if any) is appended to the price line. `repost` shows only the cheapest price and the verdict inline, e.g.
  `[Arcanite Bar](…) (AH: 34g 50s 🟡 normal price (-8%))`.
- Docker Compose keeps the database in the volume `price-history`. With `docker run`, add `-v price-history:/app/data`.

## Link modes

| Mode | Result | Extra permissions |
|---|---|---|
| `reply` | The bot replies to the message with the links | *Send Messages* |
| `thread` | The bot opens a thread on the message, posts the links and archives the thread right away | *Create Public Threads*, *Send Messages in Threads* |
| `repost` | The original is replaced by a look-alike webhook copy (same name and avatar) with inline links | *Manage Messages*, *Manage Webhooks* |

### Official WoW guild chat bridge → use `thread`

Channels linked to World of Warcraft only accept messages from users who authorized the game. Discord rejects
replies and webhook posts from bots there with `403 Forbidden (error code: 20062)`. Threads on bridge messages
work. Because they are archived immediately, they leave the channel list but stay reachable from the original
message ("1 message ›").

### `repost` caveats

- Discord does not let bots edit other people's messages. The bot sends a copy through its own webhook, then
  deletes the original, which stays visible for about a second.
- Only plain text is reposted. Messages with attachments, embeds, stickers, polls or replies get a `reply` instead.
  So do messages that would exceed 2000 characters and channels without webhooks.
- If a bridge relays Discord messages back into the game, the copy may echo there. Test in a separate channel first.

## Development

```sh
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Windows: .venv\Scripts\pip
.venv/bin/pytest
```

On Windows, `run-local.ps1` starts the bot with the settings from `.env`.

| Module | Responsibility |
|---|---|
| `parser.py` | find `[names]`, strip profession prefixes |
| `wowhead.py` | search Wowhead, pick the best match, cache |
| `links.py` | Discord markdown for list, inline text and thread name |
| `bot.py` | Discord client and the three link modes |
| `auction.py` | Blizzard OAuth, auction house snapshots, lowest price per item |
| `history.py` | SQLite price history, statistics, verdict |
| `config.py` | environment variables |

## Limitations

- The lookup uses Wowhead's unofficial search endpoint `/{branch}/{locale}/search?q=…&json`. It finds **items only**,
  no spells or quests. If Wowhead changes its format, the bot stays silent and logs warnings.
- Wowhead rate-limits by IP. The cache keeps the load low for normal guild chat.
- The Forever auction API is unofficial and may change. If it fails, links are posted without prices and the bot
  logs warnings. Prices are asking prices, not sales. Item variants (suffixes, bonuses) share one price.

## License

[GPL-3.0](LICENSE). Not affiliated with Blizzard Entertainment or Wowhead.
