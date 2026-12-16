"""Chosen people: who the host picked for each role, read from the @mentions beside the post's emotes.

Signups (reactions) say who wants a role. The host edits the post to say who got it. /pingchosen and /remind ping them.

/pingchosen can also give the name to squad-join. It puts GW2's chat command, `/sqjoin <character or account name>`, in
a code block for the chosen to copy.
"""

from __future__ import annotations

import re
from typing import Sequence

import discord

from .signups import find_emotes

MENTION_RE = re.compile(r"<@!?(\d+)>")  # a user mention. Role mentions (<@&id>) don't match

Rows = Sequence[tuple[str, Sequence[int]]]  # (emote, user ids), one per role


def chosen_rows(text: str) -> list[tuple[str, list[int]]]:
    """Returns (emote, user ids) for each line of a post with an emote and @mentions.

    - A line like '<emote> @a @b' says who got that role.
    - A line with an emote and no mentions is an open role, and is skipped.
    - A line with several emotes counts for the first one.
    - Someone mentioned on a line without an emote has no role. They are there for another reason, such as being the
      host."""
    rows = []
    for line in text.splitlines():
        emotes = find_emotes(line)
        users = list(dict.fromkeys(int(i) for i in MENTION_RE.findall(line)))
        if emotes and users:
            rows.append((emotes[0], users))
    return rows


def host_id(message: discord.Message) -> int | None:
    """Returns the event's host, to ping along with the chosen. That is the post's author, or None if a bot posted
    it."""
    return None if message.author.bot else message.author.id


def squad_join_text(name: str) -> str:
    """Returns a code block with '/sqjoin <name>', to copy into GW2's chat. Drops backticks and line breaks, which no
    GW2 name has, so the name can't close the block early."""
    name = " ".join(name.replace("`", "").split())
    return f"```\n/sqjoin {name}\n```"


def chosen_text(rows: Rows, host: int | None = None) -> str:
    """Returns one line per role, '<emote> <@a> <@b>', then the host's line if there is one."""
    lines = [f"{mark} " + " ".join(f"<@{u}>" for u in users) for mark, users in rows]
    if host is not None:
        lines.append(f"Host: <@{host}>")
    return "\n".join(lines)
