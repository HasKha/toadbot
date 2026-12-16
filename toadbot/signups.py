"""Signup reactions: finds the emotes a post offers, reacts with them, and tallies who signed up for /listsignups.

chosen.py reads the people the host then picks.
"""

from __future__ import annotations

import collections
import logging
from typing import Iterable, Sequence

import discord
import emoji

from .emotes import CUSTOM_EMOTE_RE, usable_emote
from .events import EMBED_LIMIT, extract_entry, forwarded_from, message_text

log = logging.getLogger("toadbot")

MAX_REACTIONS = 20  # Discord's limit of distinct reactions on one message
REACTION_MEMORY = 1000  # posts whose emotes are remembered, to react only to emotes an edit adds
VARIATION_SELECTOR = "\ufe0f"
TAIL_RESERVE = 20  # room kept in a signup line for " …and N more"
REACTION_PERMISSIONS = ("add_reactions",)  # only signup reactions need it


def find_emotes(text: str) -> list[str]:
    """Returns the custom and fully-qualified unicode emotes in text, without repeats, in order of appearance, at most
    20."""
    found = [(m.start(), m.group()) for m in CUSTOM_EMOTE_RE.finditer(text)]
    found += [
        (e["match_start"], e["emoji"])
        for e in emoji.emoji_list(text)
        if emoji.EMOJI_DATA[e["emoji"]]["status"] == emoji.STATUS["fully_qualified"]  # skips a bare ™ or ©
    ]
    return list(dict.fromkeys(e for _, e in sorted(found)))[:MAX_REACTIONS]


def emote_key(mark: str) -> str:
    """Returns what makes two emotes the same. For a custom one that is its ID, since its name can change. For unicode
    it is the emoji without variation selectors."""
    custom = CUSTOM_EMOTE_RE.fullmatch(mark)
    return custom.group(2) if custom else mark.replace(VARIATION_SELECTOR, "")


def signup_emojis(message: discord.Message) -> list[str]:
    """Returns the emotes to offer as signup reactions. Empty for a post that isn't an event, and for a forward, whose
    signups are on the original."""
    if forwarded_from(message) or extract_entry(message, 1) is None:
        return []
    return find_emotes(message_text(message))


def signup_line(mark: str, user_ids: Sequence[int], budget: int) -> str:
    """Returns '<emote> **N**: @a @b'. Cuts it short with '…and K more' if the mentions would pass `budget`
    characters."""
    line = f"{mark} **{len(user_ids)}**" + (":" if user_ids else "")
    shown = 0
    for user_id in user_ids:
        mention = f" <@{user_id}>"
        if len(line) + len(mention) > budget - TAIL_RESERVE:
            break
        line += mention
        shown += 1
    if shown < len(user_ids):
        line += f" …and {len(user_ids) - shown} more"
    return line


def format_signups(rows: Sequence[tuple[str, Sequence[int]]], limit: int = EMBED_LIMIT) -> str:
    """Returns one line per emote. Each gets an equal share of `limit`, so a huge list can't hide another emote's
    count."""
    budget = limit // len(rows) - 1  # -1 for the newline between lines
    return "\n".join(signup_line(mark, user_ids, budget) for mark, user_ids in rows)


def players_line(rows: Sequence[tuple[str, Sequence[int]]], host: int | None) -> str:
    """Returns '-# Players: N (incl. host)'. Everyone signed up counts once, however many emotes they picked, and so
    does the host. Without a host, since a bot posted the event, it is just '-# Players: N'."""
    players = {user_id for _, user_ids in rows for user_id in user_ids} | ({host} if host is not None else set())
    return f"-# Players: {len(players)}" + (" (incl. host)" if host is not None else "")


async def signup_rows(message: discord.Message) -> list[tuple[str, list[int]]]:
    """Returns (emote, user ids) for each reaction on the post, super reactions included. Leaves out bots."""
    rows = []
    # A loop, since an async comprehension inside another comprehension is a SyntaxError before Python 3.11.
    for r in message.reactions:
        user_ids = [u.id async for u in r.users() if not u.bot]
        if r.burst_count:  # super reactions, which users() leaves out unless asked for them
            user_ids += [u.id async for u in r.users(type=discord.ReactionType.burst) if not u.bot]
        rows.append((str(r.emoji), list(dict.fromkeys(user_ids))))  # once each, even for someone in both lists
    return rows


class ReactionChannel:
    """Signup reactions in one channel, which may or may not be a source. There is one per channel, however many lists
    it feeds, so the bot reacts to each post once."""

    def __init__(self, client: discord.Client, channel_id: int):
        self.client = client
        self.channel_id = channel_id
        self.label = str(channel_id)
        self.state = "ok"  # last known state: "ok", "no permission" or "not found"
        # Post id -> its emotes already handled: reacted, failed, or from before the bot started. An edit then only gets
        # reactions for the emotes it added. In memory only, for the most recent posts.
        self.seen_emotes: collections.OrderedDict[int, set[str]] = collections.OrderedDict()

    def where(self) -> str:
        """Returns '#name' for logs, or the ID if the channel can't be found."""
        channel = self.client.get_channel(self.channel_id)
        return f"#{channel.name}" if isinstance(channel, discord.abc.GuildChannel) else self.label

    def check(self) -> bool:
        """Returns whether the bot may add reactions in this channel. Logs when that changes.

        Without the permission, the bot just doesn't react, and everything else keeps working."""
        channel = self.client.get_channel(self.channel_id)
        if not isinstance(channel, discord.abc.GuildChannel):
            state = "not found"
        elif all(getattr(channel.permissions_for(channel.guild.me), name) for name in REACTION_PERMISSIONS):
            state = "ok"
        else:
            state = "no permission"
        if state != self.state:
            if state == "ok":
                log.info("[%s] Signup reactions are back on", self.where())
            elif state == "not found":
                log.warning("[%s] Reaction channel not found (wrong ID in config.json, or the bot isn't in "
                            "that server): no signup reactions there. Everything else keeps working.", self.label)
            else:
                log.warning("[%s] Missing Add Reactions: new posts won't get signup reactions until it's "
                            "granted. Everything else keeps working.", self.where())
        self.state = state
        return state == "ok"

    def remember(self, message_id: int, keys: set[str]) -> None:
        self.seen_emotes[message_id] = keys
        self.seen_emotes.move_to_end(message_id)
        while len(self.seen_emotes) > REACTION_MEMORY:
            self.seen_emotes.popitem(last=False)  # drops the post sent or edited longest ago

    def forget(self, message_ids: Iterable[int]) -> None:
        for i in message_ids:
            self.seen_emotes.pop(i, None)

    async def add_reactions(self, message: discord.Message, *, edited: bool = False) -> None:
        """Reacts with the post's signup emotes that haven't been handled yet."""
        await self.react(message, self.claim(message, edited=edited))

    def claim(self, message: discord.Message, *, edited: bool = False) -> list[str]:
        """Returns the post's signup emotes not handled yet, and marks them handled.

        It doesn't wait, so call it as soon as a post arrives. Opening a thread sends an edit event, which then can't
        take them.

        - When a post is sent, all its emotes are new. On an edit, only the ones the edit added are.
        - Each emote is tried once per post. So a bot that keeps editing its post, or an emote the bot can't use, costs
          nothing.
        - A post from before the bot started gets no reactions. Rescans don't call this, and the first edit the bot sees
          of such a post only records its emotes."""
        emotes = signup_emojis(message)
        known = self.seen_emotes.get(message.id)
        if edited and known is None:
            self.remember(message.id, {emote_key(e) for e in emotes})
            return []
        known = known or set()
        new = [e for e in emotes if emote_key(e) not in known]
        self.remember(message.id, known | {emote_key(e) for e in new})
        return new

    async def react(self, message: discord.Message, emotes: list[str]) -> None:
        """Reacts with emotes from claim(), using the bot's version of another server's emotes (emotes.py). Logs and
        skips one that fails."""
        if not emotes or not self.check():
            return
        # Without repeats, since several of the post's emotes can match the same one, like quick DPS and ranged quick
        # DPS.
        guild_id = message.guild.id if message.guild else None
        for mark in dict.fromkeys(usable_emote(self.client, e, guild_id) for e in emotes):
            try:
                await message.add_reaction(mark)
            except discord.HTTPException as e:
                log.warning("[%s] Couldn't react with %s on %s: %s", self.label, mark, message.jump_url, e)
