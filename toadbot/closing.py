"""Past threads. In a channel with "close_past_threads" on, the bot closes (archives) the thread on an event post some
hours after the event starts. The channel's list of threads then holds only the events still to come.

- Only event posts with a fixed start time count. An "on fill" event has none, and a forward is someone else's event.
- A thread opened or reopened after its closing time stays open, since someone wants to talk about the event.
- The bot can close the threads it opened (threads.py). With Manage Threads it can close anyone's.
"""

from __future__ import annotations

import asyncio
import logging
import time

import discord

from .events import extract_entry, forwarded_from
from .forwards import RETRY_LATER_SECONDS, TRANSIENT_ERRORS

log = logging.getLogger("toadbot")

MAX_WAIT_SECONDS = 3600  # a safety net: run() looks at least hourly


def close_at(message: discord.Message, after_seconds: float) -> float | None:
    """Returns when to close the thread on a post, `after_seconds` after its start. Returns None for a forward, and for
    a post that isn't an event with a fixed start."""
    if forwarded_from(message) is not None:
        return None
    entry = extract_entry(message, 1)
    if entry is None or entry.on_fill:
        return None
    return entry.timestamp + after_seconds


class ThreadCloser:
    """Closes past threads in one channel. Holds the event posts waiting for their time, and runs the task that closes
    their threads."""

    def __init__(self, client: discord.Client, channel_id: int, after_hours: float):
        self.client = client
        self.channel_id = channel_id
        self.after_hours = after_hours  # after the event starts
        self.label = str(channel_id)
        # Event post id, which is also its thread's id -> when to close the thread. A post without a thread stays here
        # until its time. So does a deleted post, since its thread outlives it. At that time, the bot only closes a
        # thread that's open.
        self.due: dict[int, float] = {}
        self.changed = asyncio.Event()  # set when a post is added, to wake run() in case it's due sooner

    def where(self) -> str:
        """Returns '#name' for logs, or the ID if the channel can't be found."""
        channel = self.client.get_channel(self.channel_id)
        return f"#{channel.name}" if isinstance(channel, discord.abc.GuildChannel) else self.label

    def track(self, post: discord.Message) -> None:
        """Remembers when to close the thread on a new or edited post. Forgets the post if it's no longer an event."""
        at = close_at(post, self.after_hours * 3600)
        if at is None:
            self.due.pop(post.id, None)
            return
        self.due[post.id] = at
        self.changed.set()

    async def starter_post(self, thread: discord.Thread) -> discord.Message | None:
        """Returns the post a thread here was started from. Returns None if it was deleted, can't be read, or if the
        thread wasn't started from a post."""
        if thread.starter_message is not None:  # from the client's message cache, with no request
            return thread.starter_message
        try:
            return await self.client.get_channel(self.channel_id).fetch_message(thread.id)
        except discord.NotFound:
            return None
        except discord.HTTPException as e:
            log.warning("[%s] Couldn't read the post of the thread %s: %s", self.label, thread.id, e)
            return None

    async def follow(self, thread: discord.Thread) -> None:
        """Tracks the post of a thread here that was opened or unarchived, to close the thread after its event.

        This is mostly for threads on posts from before the bot started. The bot already tracks newer posts."""
        if thread.id in self.due or thread.archived:
            return
        post = await self.starter_post(thread)
        if post is not None:
            self.track(post)

    async def rescan(self) -> None:
        """Follows the threads open here, including any whose event ended while the bot was off.

        Discord sends the active threads with the guild when the bot connects. So this only fetches their posts, if not
        cached."""
        channel = self.client.get_channel(self.channel_id)
        if channel is None:
            log.warning("[%s] Channel not found (wrong ID in config.json, or the bot isn't in that server): past "
                        "threads there won't be closed. Everything else keeps working.", self.label)
            return
        for thread in list(getattr(channel, "threads", ())):  # only text channels have threads
            await self.follow(thread)

    async def rescan_logged(self) -> None:
        """Runs rescan() and logs any failure, so it can't affect the other features."""
        try:
            await self.rescan()
        except Exception:
            log.exception("[%s] Scanning for open event threads failed", self.label)

    def seconds_until_next(self) -> float:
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
                await self.close_due()
            except Exception:
                log.exception("[%s] Failed to close past event threads", self.label)

    def may_close(self, thread: discord.Thread) -> bool:
        """Returns whether the bot may archive this thread. It may if it opened the thread or has Manage Threads."""
        if thread.owner_id == self.client.user.id:
            return True
        channel = self.client.get_channel(self.channel_id)
        if not isinstance(channel, discord.abc.GuildChannel):
            return False
        return channel.permissions_for(channel.guild.me).manage_threads

    async def close_due(self) -> None:
        """Closes the threads whose event is over. Drops each post once its time comes, whether or not its thread
        closed. An edit that moves the start time, or the thread opening again, tracks it again."""
        now = time.time()
        for post_id in [i for i, at in self.due.items() if at <= now]:
            # Looked up again, since an edit may have moved this time while an earlier thread was being closed.
            at = self.due.get(post_id)
            if at is None or at > now:
                continue
            del self.due[post_id]
            # Discord sends every active thread with the guild and its updates, so they are all cached. If this one
            # isn't, it is already closed or there is none.
            thread = self.client.get_channel(post_id)
            if getattr(thread, "parent_id", None) != self.channel_id or thread.archived:
                continue
            if thread.archive_timestamp.timestamp() >= at:
                continue  # opened or reopened since its closing time, so someone wants it open
            if not self.may_close(thread):
                log.info("[%s] Not closing the thread %s: someone else opened it, and closing it needs Manage "
                         "Threads", self.where(), post_id)
                continue
            try:
                await thread.edit(archived=True)
            except discord.NotFound:
                continue
            except TRANSIENT_ERRORS as e:
                # The thread isn't at fault, so try again later rather than leave it open.
                self.due[post_id] = time.time() + RETRY_LATER_SECONDS
                log.warning("[%s] Couldn't close the thread %s, trying again in %d minutes: %r", self.label, post_id,
                            RETRY_LATER_SECONDS // 60, e)
                continue
            except discord.HTTPException as e:
                log.warning("[%s] Couldn't close the thread %s: %s", self.label, post_id, e)
                continue
            log.info("[%s] Closed the thread %s: its event started over %g hours ago", self.where(), post_id,
                     self.after_hours)
