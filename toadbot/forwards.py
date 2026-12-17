"""Past forwards. In a channel with "delete_past_forwards" on, the bot deletes a forwarded event post some hours after
the event starts. The channel then holds only the forwards still worth reading. A forward without a start time ("on
fill", or not an event at all) is deleted NO_START_HOURS after it was posted. A forward with a thread stays, since
people talked about it there.

The channel's other posts stay, with their threads and signups. A forward is a frozen copy nobody can edit. So the start
time read when it arrives holds, and the bot needn't follow edits.
"""

from __future__ import annotations

import asyncio
import logging
import time

import aiohttp
import discord

from .events import TIMESTAMP_RE, forwarded_from, message_text

log = logging.getLogger("toadbot")

# The startup scan needs Read Message History. Deleting other people's posts needs Manage Messages.
DELETE_PERMISSIONS = ("view_channel", "read_message_history", "manage_messages")
RETRY_SECONDS = 60  # how often to look again while the bot can't delete here
# How long to wait before trying a post again, after a Discord server error (5xx) or a network error. discord.py has
# already retried both a few times.
RETRY_LATER_SECONDS = 300
# What a delete fails with when Discord or the network is at fault, not the post. A dropped connection is an
# aiohttp.ClientError but not always an OSError (ServerDisconnectedError). A slow one is an asyncio.TimeoutError.
TRANSIENT_ERRORS = (discord.DiscordServerError, aiohttp.ClientError, OSError, asyncio.TimeoutError)
MAX_WAIT_SECONDS = 3600  # a safety net: run() looks at least hourly
NO_START_HOURS = 4  # how long a forward without a start time stays after it was posted


def delete_at(message: discord.Message, after_seconds: float) -> float | None:
    """Returns when to delete a forward: `after_seconds` after its start, or NO_START_HOURS after it was posted if it
    has no start time. Returns None for any other post."""
    if forwarded_from(message) is None:
        return None
    # Not extract_entry(), which puts an "on fill" post at the time it was posted even when it also has a later
    # timestamp. That would delete the forward too early.
    stamps = [int(s) for s in TIMESTAMP_RE.findall(message_text(message))]
    if stamps:
        return min(stamps) + after_seconds
    return message.created_at.timestamp() + NO_START_HOURS * 3600


class ForwardCleanup:
    """Deletes past forwards in one channel. Holds the forwards waiting for their time, and runs the task that deletes
    them."""

    def __init__(self, client: discord.Client, channel_id: int, after_hours: float, history_limit: int | None = None):
        self.client = client
        self.channel_id = channel_id
        self.after_hours = after_hours  # after the event starts. Without a start time, NO_START_HOURS counts
        self.history_limit = history_limit
        self.label = str(channel_id)
        self.state = "ok"  # last known state: "ok", "no permission" or "not found"
        self.scanned = False  # whether the startup scan has run. It waits for the permissions
        self.due: dict[int, float] = {}  # forwarded post id -> when to delete it
        self.changed = asyncio.Event()  # set when a forward is added, to wake run() in case it's due sooner

    def where(self) -> str:
        """Returns '#name' for logs, or the ID if the channel can't be found."""
        channel = self.client.get_channel(self.channel_id)
        return f"#{channel.name}" if isinstance(channel, discord.abc.GuildChannel) else self.label

    def check(self) -> bool:
        """Returns whether the bot may read and delete posts in this channel. Logs when that changes.

        Without the permissions, forwards just stay, and everything else keeps working."""
        channel = self.client.get_channel(self.channel_id)
        if not isinstance(channel, discord.abc.GuildChannel) or not isinstance(channel, discord.abc.Messageable):
            state = "not found"
        elif all(getattr(channel.permissions_for(channel.guild.me), name) for name in DELETE_PERMISSIONS):
            state = "ok"
        else:
            state = "no permission"
        if state != "ok":
            # Without View Channel or Read Message History, the bot misses the forwards posted meanwhile. While this is
            # False, watch_access() rescans as soon as it can.
            self.scanned = False
        if state != self.state:
            if state == "ok":
                log.info("[%s] Deleting past forwards is back on", self.where())
            elif state == "not found":
                log.warning("[%s] Channel not found (wrong ID in config.json, or the bot isn't in that server): "
                            "past forwards there won't be deleted. Everything else keeps working.", self.label)
            else:
                log.warning("[%s] Missing Manage Messages or Read Message History: past forwards won't be deleted "
                            "until they're granted. Everything else keeps working.", self.where())
        self.state = state
        return state == "ok"

    def track(self, message: discord.Message) -> bool:
        """Remembers the post if it's a forward to delete. Returns whether it is."""
        at = delete_at(message, self.after_hours * 3600)
        if at is None:
            return False
        self.due[message.id] = at
        self.changed.set()
        return True

    def forget(self, message_ids: set[int]) -> None:
        for i in message_ids:
            self.due.pop(i, None)

    async def rescan(self) -> None:
        """Finds the forwards already in the channel, including any whose time passed while the bot was off."""
        if not self.check():
            return  # watch_access() calls this again until it can
        self.scanned = True  # set before the scan, so a long one isn't started again meanwhile
        channel = self.client.get_channel(self.channel_id)
        found = 0
        async for message in channel.history(limit=self.history_limit):
            found += self.track(message)
        log.info("[%s] Found %d forwards to delete %g hours after they start (%g after posting, without a start time)",
                 self.where(), found, self.after_hours, NO_START_HOURS)

    async def rescan_logged(self) -> None:
        """Runs rescan() and logs any failure, so it can't affect the other features."""
        try:
            await self.rescan()
        except Exception:
            self.scanned = False  # try again on the next access check
            log.exception("[%s] Scanning for forwards failed", self.label)

    def seconds_until_next(self) -> float:
        if self.state != "ok":
            return RETRY_SECONDS
        if not self.due:
            return MAX_WAIT_SECONDS
        return min(max(min(self.due.values()) - time.time(), 0), MAX_WAIT_SECONDS)

    async def run(self) -> None:
        await self.client.wait_until_ready()
        while not self.client.is_closed():
            try:
                await asyncio.wait_for(self.changed.wait(), timeout=self.seconds_until_next())
            except asyncio.TimeoutError:
                pass
            self.changed.clear()
            try:
                await self.delete_due()
            except Exception:
                log.exception("[%s] Failed to delete past forwards", self.label)

    async def has_thread(self, message_id: int) -> bool:
        """Returns whether someone opened a thread on this post, even if the thread is archived since."""
        if self.client.get_channel(message_id) is not None:  # a thread started from a message shares its id
            return True
        try:
            await self.client.fetch_channel(message_id)  # not cached, so it's archived or there is none
        except discord.NotFound:
            return False
        return True

    async def delete_due(self) -> None:
        """Deletes the forwards whose time has come, except those with a thread. Without the permissions, keeps them
        until it has them again."""
        now = time.time()
        for message_id in [i for i, at in self.due.items() if at <= now]:
            if not self.check():
                return
            # Dropped before deleting, so a post that can't be deleted isn't tried again every loop. The next rescan
            # picks it up again, after a restart, a reconnect or access coming back.
            if self.due.pop(message_id, None) is None:
                continue  # deleted by someone else meanwhile
            try:
                # Looked up only now, since a thread can be opened at any time before.
                if await self.has_thread(message_id):
                    log.info("[%s] Keeping the past forward %s: it has a thread", self.where(), message_id)
                    continue
                await self.client.get_channel(self.channel_id).get_partial_message(message_id).delete()
            except discord.NotFound:
                continue
            except TRANSIENT_ERRORS as e:
                # The post isn't at fault, so try again later rather than keep it until a restart.
                self.due[message_id] = time.time() + RETRY_LATER_SECONDS
                log.warning("[%s] Couldn't delete the past forward %s, trying again in %d minutes: %r",
                            self.label, message_id, RETRY_LATER_SECONDS // 60, e)
                continue
            except discord.HTTPException as e:
                log.warning("[%s] Couldn't delete the past forward %s: %s", self.label, message_id, e)
                continue
            log.info("[%s] Deleted the forward %s: its event started over %g hours ago, or it has no start time and was "
                     "posted over %g hours ago", self.where(), message_id, self.after_hours, NO_START_HOURS)
