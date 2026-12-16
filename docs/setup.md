# Setup

## Create the bot in Discord

1. Go to <https://discord.com/developers/applications> → **New Application**.
2. In the **Bot** tab:
   - **Reset Token**, and copy the token. Discord shows it once. It goes in [`.env`](#env).
   - Turn on **Message Content Intent**. The bot needs it to read posts.
   - Optionally turn off **Public Bot**, so only you can invite it.
3. In the **OAuth2** tab, copy the **Client ID**. Put it in place of `CLIENT_ID` in this link, open it and pick your
   server:

   `https://discord.com/oauth2/authorize?client_id=CLIENT_ID&scope=bot%20applications.commands&permissions=309238000704`

   It grants View Channels, Send Messages, Manage Messages, Embed Links, Read Message History, Add Reactions, Create
   Public Threads, Send Messages in Threads and Use External Emojis. To give a bot already in your server a missing
   permission or the slash commands, open the link again.
4. In Discord, turn on **User Settings → Advanced → Developer Mode**. You can then right-click a channel → **Copy
   Channel ID**, for `config.json`.

Use a dedicated list channel where only the bot can post. Deny **Send Messages** for `@everyone` and allow it for the
bot.

The slash commands register when the bot starts. If they do not show up, reload Discord (Ctrl+R), then look for
"Couldn't register" in the bot's log.

## Configure it

The bot reads two files from the folder you run it in:

- `.env`: the token, and a few settings for the whole bot. Copy `.env.example` to it.
- `config.json`: what the bot does in each channel. Copy `config.example.json` to it.

Git ignores both. Restart the bot after changing either.

### config.json

```json
{
  "channels": [
    {"id": 111111111111111111, "name": "scheduling", "list_in": [222222222222222222, 444444444444444444],
     "signup_reactions": true, "threads": true, "delete_past_forwards": 2, "close_past_threads": 4},
    {"id": 333333333333333333, "name": "partner-events", "list_in": [444444444444444444]},
    {"id": 555555555555555555, "name": "fills", "signup_reactions": true, "threads": true}
  ],
  "pat_emotes": ["ToadPat", ":thumbsup:"],
  "timezone": "America/Los_Angeles"
}
```

In this example:

- `scheduling` has every feature on, and is in two lists.
- `partner-events` is only listed. The second list combines it with `scheduling`.
- `fills` gets reactions and threads, and is not listed.

Each entry in `channels` is one channel. Every feature is off unless the entry turns it on:

- `id`: the channel's ID. Required.
- `name`: a note for whoever reads the file. The bot ignores it.
- `list_in`: the list channels that list this channel's events ([event list](features.md#event-list)).
- `signup_reactions`: `true` to react to event posts with their emotes
  ([signup reactions](features.md#signup-reactions)).
- `threads`: `true` to open a thread on each event post ([event threads](features.md#event-threads)).
- `delete_past_forwards`: hours after the event starts to delete forwarded posts, such as `2` or `1.5`. `true` means 2
  ([past forwards](features.md#past-forwards)).
- `close_past_threads`: hours after the event starts to close its thread, such as `4` or `4.5`. `true` means 4
  ([past threads](features.md#past-threads)).

These are for the whole bot, beside `channels`. Both are optional:

- `pat_emotes`: the emotes that count as [pats](features.md#pats). The default is `["ToadPat"]`, and `[]` turns pats
  off. Each one is a custom emote's name in any case (`"ToadPat"`, `":ToadPat:"`), an emoji (`"👍"`) or its Discord
  shortcode (`":thumbsup:"`). An emoji matches every skin tone.
- `timezone`: the time zone of the dates in thread names, by its
  [tz database name](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones), such as `"Europe/London"` or
  `"UTC"`. The default is `"America/Los_Angeles"`, the US west coast.

The bot exits with an error if the file breaks one of these rules:

- IDs are plain numbers, without quotes.
- Each channel has one entry, which turns on at least one feature.
- A list channel has no entry. The bot would act on its own list posts.
- There are no unknown keys. This catches a misspelled setting.

### .env

Real environment variables override the file.

- `DISCORD_TOKEN`: the bot's token. Required.
- `CONFIG_FILE`: the path to the config file. The default is `config.json`.
- `PREVIEW_LINES`: how many lines of each post the list shows. The default is 3.
- `HISTORY_LIMIT`: how many messages to scan in each channel on startup. The default is all of them.
- `KEEP_AFTER_START_HOURS`: how long an event stays listed after it starts. The default is 2.

### Upgrading an old config.json

The bot refuses a `config.json` in the old format, with `"mappings"` and `"reaction_channels"`. To convert it:

1. Give each source channel an entry. Its `list_in` holds the lists its pairs pointed to.
2. Add `"signup_reactions": true` to each one, unless `reaction_channels` left it out.
3. Give each channel that was only in `reaction_channels` an entry with just `"signup_reactions": true`.

## Run it

With Python 3.9+:

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Windows; .venv/bin/pip on Linux
.venv/Scripts/python -m toadbot
```

With Docker:

```bash
docker build -t toadbot .
docker run -d --name toadbot --env-file .env -v ./config.json:/app/config.json:ro --restart unless-stopped toadbot
```

- The image holds only the code. The config file is mounted, so it can change without a rebuild.
- Create `config.json` first. If it is missing, Docker mounts an empty directory in its place, and the bot exits with
  "Can't read /app/config.json".
- With Compose, use `env_file: .env` and `volumes: ["./config.json:/app/config.json:ro"]`.
