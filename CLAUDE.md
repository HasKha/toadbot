# toadbot

A Discord bot (discord.py) that lists event posts, opens a thread on each, adds signup reactions and has slash commands
for an event's thread. The [README](README.md) lists the features.

## Rules for every session

- **Never write to Claude's memory directory**: nothing under `~/.claude/.../memory/`, nothing outside this repo. What
  is worth remembering goes in the same change that taught it: context and the non-obvious, **never what the source
  already says plainly**.
- **A fact lives in one place.** A detail about a function, a constant or a Discord quirk is a comment beside it.
  `docs/` holds what people using or running the bot need, and processes and how-tos for working on it. The README only
  introduces the bot and links to the docs.
- **A doc covers one area a task needs.** An area that grows gets a doc of its own rather than widening another's. Read
  only the docs the task needs, from the index below.
- **Docs and comments follow [writing.md](docs/writing.md).**
- **The repo is public.** No tokens, LAN addresses or Discord server and channel IDs in it. Say where such a value lives
  (a file on the Pi, `.env`) instead.

## Docs

- [commands.md](docs/commands.md): what people in a server see: signing up, choosing people, the slash commands
- [features.md](docs/features.md): what a feature does, its limits and its permissions
- [setup.md](docs/setup.md): creating the bot in Discord, `config.json`, `.env`, running it
- [development.md](docs/development.md): code layout, adding a feature or a setting
- [writing.md](docs/writing.md): writing or reviewing any doc or comment
- [deploying.md](docs/deploying.md): deploying to the Pi, reading its logs, checking a live message, a crash loop

## Conventions

- **One feature, one module.** `bot.py` only builds features and routes Discord events to them. Slash commands live in
  `commands.py` and stay thin. Tests are `tests/test_<feature>.py`, and share the fakes in `tests/conftest.py`. They
  never connect to Discord.
- **Python 3.9+**, as the README promises: `from __future__ import annotations` in every module, no `match`, and no
  async comprehension inside another comprehension (a test checks this).
- **No database.** State is in memory and rebuilt by rescanning channels on startup. Reminders are lost on restart. If a
  feature has state that does not survive a restart, its doc says so.
- **Never exit on a runtime problem.** A restart loop burns Discord's daily login limit. Log the problem and keep going,
  or retry, and keep one channel's problem from affecting the others. Only bad config exits, at startup, with a readable
  message.
- **The bot pings no one by default** (`AllowedMentions.none()`). Pass `AllowedMentions(users=True)` only on messages
  meant to ping.
- **Logs** go to `logging.getLogger("toadbot")`, prefixed with the channel: `"[%s] ..."`.
- **Docs are part of the change.** A user-visible change updates its section in `features.md` or `commands.md`. A new
  feature adds one, as [development.md](docs/development.md#adding-a-feature) says.

## Commands

```bash
.venv/Scripts/python -m pytest   # tests (Windows; .venv/bin/python on Linux)
.venv/Scripts/python -m toadbot   # run (needs .env and config.json)
```
