# Development

## Tests

```bash
.venv/Scripts/pip install -r requirements-dev.txt   # Windows; .venv/bin/pip on Linux
.venv/Scripts/python -m pytest
```

The tests never connect to Discord. `tests/conftest.py` holds the fakes they share.

## Code layout

The code is in `toadbot/`. Each feature has its own module, and its tests are in `tests/test_<feature>.py`.

- `bot.py`: the Discord client. It builds the features and routes Discord events to them.
- `settings.py`: reads `config.json` and `.env`.
- `commands.py`: the slash commands. Each one replies, and calls its feature's module. They are tested with the feature.
- `events.py`: reads a post into an event, and renders the event list.
- `mapping.py`: one list channel and the channels it collects. It scans them and updates the list. Its tests are in
  `test_event_list.py`, with those of `events.py`.
- `threads.py`: event threads.
- `signups.py`: signup reactions and `/listsignups`.
- `emotes.py`: matches another server's emote to one of the bot's.
- `forwards.py`: past forwards.
- `closing.py`: past threads.
- `chosen.py`: reads who the host chose, for `/pingchosen` and `/remind`.
- `reminders.py`: `/remind` and `/remindme`.
- `pats.py`: pats.

## Adding a feature

1. Put its logic in a module of its own. If it needs Discord events, give it a method, and call that from the matching
   `on_...` handler in `bot.py`.
2. If it has a slash command, register it in `register()` in `commands.py`. The handler only reads the interaction and
   replies.
3. If it has a setting, add it as below.
4. If it needs a new permission, update the number in the [invite link](setup.md#create-the-bot-in-discord) and the list
   after it.
5. Add `tests/test_<feature>.py`.
6. Document it in [features.md](features.md), or in [commands.md](commands.md) for a command. Add a line to the
   [README](/README.md#features) and to [Code layout](#code-layout).

## Adding a setting

For a setting of one channel:

1. Add it to `ChannelConfig` and `FEATURE_KEYS` in `settings.py`, and validate it in `read_channel()`.
2. Build the feature in `ToadBot.build()`, from `config.channels_with(...)`.

For a setting of the whole bot:

1. Add it to `CONFIG_KEYS` in `settings.py`.
2. Read and validate it in `read_config_file()`, into `ConfigFile`.
3. Pass it on to `Config` in `load_config()`.

For both, add it to `config.example.json` and to [setup.md](setup.md#configjson).
