"""Reminders. Some minutes before an event starts, /remind pings its chosen people and /remindme DMs one person.

A reminder reads its post again on every edit, so it uses a new start time or new picks. It is sent once, and dropped
once the event starts or loses its start time. Reminders are only in memory, so a restart drops them.
"""

from __future__ import annotations

import asyncio
import logging
import time

import discord

from .chosen import Rows, chosen_rows, chosen_text, host_id
from .events import Entry, extract_entry, message_text

log = logging.getLogger("toadbot")


def refusal(entry: Entry | None) -> str | None:
    """Returns why a post can't get a reminder, or None if it can. It needs a fixed start time still in the future."""
    if entry is None or entry.on_fill:
        return "This post has no fixed start time (no timestamp, or \"on fill\"), so there's nothing to remind before."
    if entry.timestamp <= time.time():
        return "This event has already started."
    return None


def confirmation(entry: Entry, minutes: int, replaced: bool, dm: bool = False) -> str:
    """Returns the reply to /remind, or to /remindme with dm on, once the reminder is set."""
    fire_at = entry.timestamp - minutes * 60
    due = fire_at <= time.time()
    if dm:
        what, when = "DM you", "right away" if due else f"at <t:{fire_at}:t> (<t:{fire_at}:R>)"
    else:
        what = "ping the chosen people"
        when = "as soon as someone is chosen"
        if not due:
            when = f"at <t:{fire_at}:t> (<t:{fire_at}:R>), or {when}"
    note = f" This replaces the {minutes}-minute reminder already set." if replaced else ""
    return f"Reminder set: I'll {what} {when}.{note}"


def reminder_text(timestamp: int, rows: Rows, host: int | None = None) -> str:
    return f"⏰ Starting <t:{timestamp}:R>!\n" + chosen_text(rows, host)


def dm_text(entry: Entry, post_url: str) -> str:
    """Returns a /remindme DM: the start from now and in the reader's time zone, the post's first line, and a link to
    the post.

    The first line isn't bolded. It often has markdown, which wrapping would break."""
    return f"⏰ Starting <t:{entry.timestamp}:R> (<t:{entry.timestamp}:F>): {entry.preview}\n{post_url}"


class Reminders:
    """Holds the pending reminders, one task each, and the edit signals that wake them."""

    def __init__(self) -> None:
        # Post id -> key -> its task. Holding the task keeps it from being garbage-collected. The key is the minutes
        # before the start for a /remind, and (user id, minutes) for a /remindme.
        self.pending: dict[int, dict[int | tuple[int, int], asyncio.Task]] = {}
        self.edits: dict[int, asyncio.Event] = {}  # post id -> set on its next edit, to wake its reminders
        # Post id -> who was reminded -> when, so reminders due together send once. Who is a user id for a DM, or None
        # for the thread.
        self.pinged: dict[int, dict[int | None, float]] = {}

    def set(self, thread: discord.Thread, source: discord.abc.Messageable, minutes: int,
            user: discord.abc.User | None = None) -> bool:
        """Starts a reminder for the post this thread was started from. It goes in the thread, or to `user` in a DM.
        Returns whether it replaced one.

        The same `minutes` set twice, by the same user for a DM, replaces the first. Both would send otherwise."""
        key = minutes if user is None else (user.id, minutes)
        posts = self.pending.setdefault(thread.id, {})
        # A new reminder sends even if an earlier one already reminded them, since someone asked for it after that.
        # Otherwise it would say it's set, then stay silent.
        self.pinged.get(thread.id, {}).pop(None if user is None else user.id, None)
        replaced = posts.pop(key, None)
        if replaced is not None:
            replaced.cancel()
        task = asyncio.create_task(self.run(thread, source, minutes, user))
        posts[key] = task
        task.add_done_callback(lambda t: self.done(thread.id, key, t))
        return replaced is not None

    def post_edited(self, post_id: int) -> None:
        """Wakes the post's pending reminders, so they read it again."""
        edited = self.edits.pop(post_id, None)
        if edited is not None:
            edited.set()

    def cancel(self, post_ids: set[int]) -> None:
        """Drops the reminders for these deleted posts."""
        for i in post_ids:
            for task in self.pending.get(i, {}).values():
                task.cancel()  # its done callback cleans up

    def done(self, post_id: int, key, task: asyncio.Task) -> None:
        posts = self.pending.get(post_id)
        if posts is not None and posts.get(key) is task:  # a replaced task's successor is there by now, so keep it
            del posts[key]
        if not posts:
            self.pending.pop(post_id, None)
            self.edits.pop(post_id, None)
            self.pinged.pop(post_id, None)
        if not task.cancelled() and task.exception() is not None:
            log.error("Reminder for %s failed", post_id, exc_info=task.exception())

    async def run(self, thread: discord.Thread, source: discord.abc.Messageable, minutes: int,
                  user: discord.abc.User | None = None) -> None:
        """Pings the post's chosen people, or DMs `user`, `minutes` before the event starts.

        - It reads the post again on every edit. So a new start time moves the reminder, and it pings the latest picks.
        - A /remind that is due with no one chosen waits for an edit that chooses someone.
        - It ends when the event starts or loses its start time, or when the post or thread is deleted."""
        post_id = thread.id
        who = None if user is None else user.id
        said_waiting = False
        try:
            while True:
                edited = self.edits.setdefault(post_id, asyncio.Event())  # before reading, so no edit slips past
                # Each reminder fetches the post on each edit. discord.py waits out rate limits, so a busy post only
                # delays its reminders. If that delay ever shows, share one fetch per edit.
                message = await source.fetch_message(post_id)
                entry = extract_entry(message, 1)
                now = time.time()
                if entry is None or entry.on_fill or entry.timestamp <= now:
                    log.info("[%s] Dropping the reminder for %s: the event has started or has no start time",
                             source.id, post_id)
                    return
                fire_at = entry.timestamp - minutes * 60
                if fire_at <= now:
                    pinged = self.pinged.setdefault(post_id, {})
                    if pinged.get(who, 0) >= fire_at:
                        return  # another reminder has pinged them since this one came due
                    if user is not None:
                        pinged[who] = now
                        await self.send_dm(thread, source, user, dm_text(entry, message.jump_url))
                        return
                    rows = chosen_rows(message_text(message))
                    if rows:
                        pinged[who] = now  # before sending, so other reminders woken by this edit skip
                        await thread.send(reminder_text(entry.timestamp, rows, host_id(message)),
                                          allowed_mentions=discord.AllowedMentions(users=True))
                        return
                    if not said_waiting:
                        log.info("[%s] Reminder for %s is due but no one is chosen: waiting for the post to be "
                                 "edited", source.id, post_id)
                        said_waiting = True
                # Not due yet, or due with no one chosen. Waits for an edit or for the next time that matters. That is
                # when it's due, or after that the start, to drop it.
                wake_at = fire_at if fire_at > now else entry.timestamp
                try:
                    await asyncio.wait_for(edited.wait(), wake_at - now)
                except asyncio.TimeoutError:
                    pass
        except discord.NotFound:
            pass  # the post or its thread was deleted
        except discord.HTTPException:
            log.exception("[%s] Couldn't send the reminder for %s", source.id, post_id)

    async def send_dm(self, thread: discord.Thread, source: discord.abc.Messageable, user: discord.abc.User,
                      text: str) -> None:
        """DMs `text` to `user`. If their DMs are closed to the bot, pings them with it in the thread."""
        try:
            await user.send(text)
        except discord.Forbidden:
            log.info("[%s] Couldn't DM %s their reminder for %s: pinging them in the thread", source.id, user.id,
                     thread.id)
            await thread.send(f"<@{user.id}> I couldn't DM you this reminder (your DMs are closed to me):\n{text}",
                              allowed_mentions=discord.AllowedMentions(users=[user]))  # not names in the post's line
