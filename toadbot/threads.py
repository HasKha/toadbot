"""Event threads. In a channel with "threads" on, the bot opens a thread on each new event post and adds the poster. The
channel needn't be listed anywhere.

Whoever reacts to an event post later, with any emote, is added to its thread, whoever opened it. On a forward, the bot
opens no thread, and adds nobody to one someone else opened.

Where past threads are closed too (closing.py), reacting after the event doesn't reopen the closed thread.
"""

from __future__ import annotations

import collections
import datetime
import logging
import re
import time

import discord

from .closing import close_at
from .events import TIMESTAMP_RE, extract_entry, forwarded_from, make_preview, message_text

log = logging.getLogger("toadbot")

# Only event threads need these.
THREAD_PERMISSIONS = ("create_public_threads", "send_messages_in_threads")
AUTO_ARCHIVE_MINUTES = 10080  # a week, Discord's longest, since events are often posted days ahead
THREAD_NAME_LIMIT = 100  # Discord's limit
DEFAULT_THREAD_NAME = "Event"
CUSTOM_EMOTE_NAME_RE = re.compile(r"<a?:(\w+):\d+>")
MENTION_MARKUP_RE = re.compile(r"<(?:@[!&]?|#)\d+>")
DROPPED_RE = re.compile(r"[*_~`|()]")  # markdown symbols, and the parentheses a timestamp often leaves empty
TRIM = " \t-–—·,"
DATE_SEPARATOR = " | "
DAY = 86400  # seconds. Guild Wars 2's daily reset is at 00:00 UTC all year, so at every multiple of this.
NO_THREAD_MEMORY = 1000  # posts known to have no thread, so reactions to a chat message cost one lookup


def thread_name(message: discord.Message, zone: datetime.tzinfo) -> str:
    """Returns the thread's name: the first line of the post that says something, then the event's time and date,
    such as "Raid night | R-2 Fri Dec 12".

    - The line is plain text, since thread names show markup raw. Timestamps, mentions, parentheses and markdown
      symbols are dropped, colons become spaces, and custom emotes become their name.
    - The time and date are the start the list shows: the time from reset_offset, the date in `zone`. A post listed as
      "on fill" gets neither, even if it has a timestamp."""
    text = message_text(message)
    entry = extract_entry(message, 1)
    date = event_date(entry.timestamp, zone) if entry is not None and not entry.on_fill else None
    suffix = f"{DATE_SEPARATOR}{reset_offset(entry.timestamp)} {date}" if date else ""
    title = DEFAULT_THREAD_NAME
    for line in make_preview(text, max_lines=10, width=1000).splitlines():
        line = TIMESTAMP_RE.sub("", line)
        line = MENTION_MARKUP_RE.sub("", line)
        line = CUSTOM_EMOTE_NAME_RE.sub(r" \1 ", line)
        line = " ".join(DROPPED_RE.sub("", line).replace(":", " ").split()).strip(TRIM)
        if line:
            title = line
            break
    room = THREAD_NAME_LIMIT - len(suffix)  # the time and date stay whole, so the title is cut to make room
    if len(title) > room:
        title = title[: room - 1] + "…"
    return title + suffix


def reset_offset(timestamp: int) -> str:
    """Returns the hours from the nearest Guild Wars 2 daily reset, such as "R-2", "R+0" or "R+1.5". Exactly 12 hours
    from both resets is "R-12"."""
    hours = ((timestamp + DAY // 2) % DAY - DAY // 2) / 3600
    return f"R{round(hours, 2) + 0.0:+g}"  # adding 0.0 turns a rounded -0.0 into 0.0


def event_date(timestamp: int, zone: datetime.tzinfo) -> str | None:
    """Returns the day in `zone`, such as 'Fri Dec 12', with no zero padding. Returns None for a timestamp Python can't
    place. Discord accepts `<t:...>` far past Python's limits, which raises:
    - ValueError past the year 9999
    - OverflowError past the platform's time_t
    - OSError for some on Windows"""
    try:
        when = datetime.datetime.fromtimestamp(timestamp, zone)
    except (ValueError, OverflowError, OSError):
        return None
    return f"{when:%a %b} {when.day}"


def has_event_thread(message: discord.Message) -> bool:
    """Returns whether the bot opens a thread on this post and adds people to it. It does for an event post that isn't a
    forward."""
    return forwarded_from(message) is None and extract_entry(message, 1) is not None


class ThreadChannel:
    """Event threads in one channel. There is one per channel, however many lists it feeds."""

    def __init__(self, client: discord.Client, channel_id: int, zone: datetime.tzinfo,
                 close_after_hours: float | None = None):
        self.client = client
        self.channel_id = channel_id
        self.zone = zone  # "timezone" in config.json, for the date in thread names
        self.close_after_hours = close_after_hours  # "close_past_threads" in this channel, or None when off
        self.label = str(channel_id)
        self.state = "ok"  # last known state: "ok", "no permission" or "not found"
        # Posts whose thread lookup found none, most recent last. The client's cache is checked first and holds a thread
        # opened later, so this never hides one.
        self.no_thread: collections.OrderedDict[int, None] = collections.OrderedDict()

    def where(self) -> str:
        """Returns '#name' for logs, or the ID if the channel can't be found."""
        channel = self.client.get_channel(self.channel_id)
        return f"#{channel.name}" if isinstance(channel, discord.abc.GuildChannel) else self.label

    def check(self) -> bool:
        """Returns whether the bot may open threads and add people to them here. Logs when that changes.

        Without the permissions, the bot just doesn't open threads, and everything else keeps working."""
        channel = self.client.get_channel(self.channel_id)
        if not isinstance(channel, discord.abc.GuildChannel):
            state = "not found"
        elif all(getattr(channel.permissions_for(channel.guild.me), name) for name in THREAD_PERMISSIONS):
            state = "ok"
        else:
            state = "no permission"
        if state != self.state:
            if state == "ok":
                log.info("[%s] Event threads are back on", self.where())
            elif state == "not found":
                log.warning("[%s] Thread channel not found (wrong ID in config.json, or the bot isn't in that "
                            "server): no event threads there. Everything else keeps working.", self.label)
            else:
                log.warning("[%s] Missing Create Public Threads or Send Messages in Threads: new posts won't get "
                            "event threads until they're granted. Everything else keeps working.", self.where())
        self.state = state
        return state == "ok"

    async def open_thread(self, message: discord.Message) -> None:
        """Opens a thread on a new post if it's an event post, and adds whoever posted it."""
        if not has_event_thread(message) or not self.check():
            return
        try:
            thread = await message.create_thread(name=thread_name(message, self.zone),
                                                 auto_archive_duration=AUTO_ARCHIVE_MINUTES)
        except discord.HTTPException as e:  # such as when someone else opened one first
            log.warning("[%s] Couldn't open a thread on %s: %s", self.label, message.jump_url, e)
            return
        if not message.author.bot:  # an event bot's post has nobody to add
            await self.add(thread, message.author)

    async def add_reactor(self, post_id: int, user: discord.abc.Snowflake) -> None:
        """Adds someone who reacted to post `post_id` to its thread, if it's an event post with one and not a
        forward."""
        if not self.check():
            return
        thread = self.client.get_channel(post_id)  # a thread started from a message shares its id
        if thread is None:  # not cached, so it's archived or there is none
            if post_id in self.no_thread:
                return
            try:
                thread = await self.client.fetch_channel(post_id)
            except discord.NotFound:
                self.no_thread[post_id] = None
                while len(self.no_thread) > NO_THREAD_MEMORY:
                    self.no_thread.popitem(last=False)
                return
            except discord.HTTPException as e:
                log.warning("[%s] Couldn't look up the thread of %s: %s", self.label, post_id, e)
                return
        if getattr(thread, "parent_id", None) != self.channel_id:
            return
        try:
            post = await self.client.get_channel(self.channel_id).fetch_message(post_id)
        except discord.NotFound:
            return  # the post was deleted, and its thread stayed
        except discord.HTTPException as e:
            log.warning("[%s] Couldn't read %s: %s", self.label, post_id, e)
            return
        if not has_event_thread(post):  # someone opened a thread on a chat message or a forward
            return
        if thread.archived and self.close_after_hours is not None:
            at = close_at(post, self.close_after_hours * 3600)
            if at is not None and at <= time.time():
                return  # the event is over, so its thread stays closed
        await self.add(thread, user)

    async def add(self, thread: discord.Thread, user: discord.abc.Snowflake) -> None:
        try:
            if thread.archived:  # people can't be added to an archived thread
                thread = await thread.edit(archived=False)
            await thread.add_user(user)
        except discord.HTTPException as e:  # such as when the thread is locked
            log.warning("[%s] Couldn't add %s to the thread %s: %s", self.label, user.id, thread.id, e)
