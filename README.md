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
- **Lightweight:** one container of about 200 MB that runs as non-root, has no database and keeps an in-memory cache.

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
| `config.py` | environment variables |

## Limitations

- The lookup uses Wowhead's unofficial search endpoint `/{branch}/{locale}/search?q=…&json`. It finds **items only**,
  no spells or quests. If Wowhead changes its format, the bot stays silent and logs warnings.
- Wowhead rate-limits by IP. The cache keeps the load low for normal guild chat.

## License

[GPL-3.0](LICENSE). Not affiliated with Blizzard Entertainment or Wowhead.
