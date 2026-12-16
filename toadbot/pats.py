"""Pats. When someone reacts to one of the bot's messages with a pat emote ("pat_emotes" in config.json), the bot
replies to that message with a happy noise.

Pats aren't turned on per channel, since the bot's messages (command replies, reminders) are wherever people use it.
List channels are left out, since the bot takes each of its messages there for a page of the list.
"""

from __future__ import annotations

import logging
import random
import re
import time
from typing import Iterable

import discord
import emoji

log = logging.getLogger("toadbot")

NOISES = (
    "*happy toad noises*",
    "*happy ribbit*",
    "*contented croak*",
    "*blinks slowly, pleased*",
    "*wiggles happily*",
    "*puffs up proudly*",
)
TOAD = "\U0001f438"
COOLDOWN_SECONDS = 15  # per channel, so a pile of pats gets one reply
CUSTOM_EMOTE_RE = re.compile(r"<a?:(\w+):\d+>|:?(\w+):?")  # <:ToadPat:123>, :ToadPat: or ToadPat
# Skin tones and the emoji-style selector. Dropping them makes a 👍🏽 the configured 👍, and a ❤ without the selector the
# configured ❤️.
EMOJI_VARIANTS_RE = re.compile("[\U0001f3fb-\U0001f3ff\ufe0f]")


def emote_keys(text: str) -> set[str]:
    """Returns what a configured pat emote matches, to compare with reaction_key(). Empty if it can't be an emote.

    - An emoji matches only that emoji.
    - A name matches a custom emote's name, in any case. If it's also a Discord :shortcode: (":thumbsup:", ":heart:"),
      it matches that emoji too."""
    text = text.strip()
    if emoji.is_emoji(text):
        return {reaction_key(text)}
    match = CUSTOM_EMOTE_RE.fullmatch(text)
    if not match:
        return set()
    name = (match.group(1) or match.group(2)).lower()
    unicode = emoji.emojize(f":{name}:", language="alias")
    return {name, reaction_key(unicode)} if emoji.is_emoji(unicode) else {name}


def reaction_key(name: str) -> str:
    """Returns a reaction's emoji.name in the form emote_keys() gives. The name is a custom emote's name, or the unicode
    emoji."""
    return EMOJI_VARIANTS_RE.sub("", name).lower()


class Pats:
    """Replies to pats on the bot's messages, at most once per channel every COOLDOWN_SECONDS."""

    def __init__(self, client: discord.Client, emotes: Iterable[str], skip_channels: Iterable[int] = ()):
        self.client = client
        self.keys = set().union(*map(emote_keys, emotes))  # empty when pats are off
        self.skip_channels = frozenset(skip_channels)
        self.last_reply: dict[int, float] = {}  # channel id -> time.monotonic() of its last pat reply

    def is_pat(self, payload: discord.RawReactionActionEvent) -> bool:
        name = payload.emoji.name  # None for a deleted custom emote
        return name is not None and reaction_key(name) in self.keys

    async def on_reaction(self, payload: discord.RawReactionActionEvent) -> None:
        """Replies with a happy noise if the reaction is a pat on one of the bot's messages. The caller filters out
        bots."""
        if (payload.message_author_id != self.client.user.id or not self.is_pat(payload)
                or payload.channel_id in self.skip_channels):
            return
        now = time.monotonic()
        if now - self.last_reply.get(payload.channel_id, float("-inf")) < COOLDOWN_SECONDS:
            return
        self.last_reply[payload.channel_id] = now
        # A partial message needs no fetch, and works in threads that aren't cached.
        message = self.client.get_partial_messageable(payload.channel_id).get_partial_message(payload.message_id)
        try:
            await message.reply(f"{random.choice(NOISES)} {TOAD}")
        except discord.HTTPException as e:  # such as no Send Messages there
            log.warning("[%s] Couldn't answer a pat on message %s: %s", payload.channel_id, payload.message_id, e)
