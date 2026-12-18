"""Event posts: reads a message into an Entry, and renders the sorted list of entries."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import Iterable, Sequence

import discord

# Discord's timestamp markup, such as <t:1700000000> or <t:1700000000:F>.
TIMESTAMP_RE = re.compile(r"<t:(-?\d+)(?::[a-zA-Z])?>")
# An "on fill" event starts as soon as enough people join. The list puts it at the time it was posted.
ON_FILL_RE = re.compile(r"\bon[\s-]?fill\b", re.IGNORECASE)
MENTIONS_ONLY_RE = re.compile(r"(?:<(?:@[!&]?|#)\d+>\s*)+")
BRAILLE_BLANK = "⠀"
STRIKETHROUGH_RE = re.compile(r"~~.+?~~", re.DOTALL)  # Discord strikes through line breaks too
# What can be left around the strikethroughs of a crossed-out post: blanks, and heading, quote, list, bold and underline
# markers.
UNSTRUCK_RE = re.compile(rf"[\s{BRAILLE_BLANK}#>*_-]*")

EMBED_LIMIT = 4096  # max characters in an embed description
EMPTY_TEXT = "No events scheduled"


@dataclass(frozen=True)
class Entry:
    timestamp: int
    author_id: int
    preview: str
    url: str  # for a forward, the original post's
    message_id: int
    on_fill: bool = False  # listed by when it was posted, not by a timestamp
    forwarded: bool = False
    crossed_out: bool = False  # kept out of the list, but its thread is still an event's


def component_text(components: Iterable) -> list[str]:
    """Returns the text of layout components (Components V2), which some bots use instead of content and embeds."""
    parts = []
    for component in components:
        if isinstance(component, discord.TextDisplay):
            parts.append(component.content)
        parts += component_text(getattr(component, "children", ()))  # containers, sections, rows
    return parts


def message_text(message: discord.Message) -> str:
    """Returns a post's content, embed text and component text, so posts made by event bots count too.

    A forward has no content. Its text is in the snapshot of the original."""
    parts = [message.content, *component_text(message.components)]
    embeds = list(message.embeds)
    for snapshot in message.message_snapshots:
        parts += [snapshot.content, *component_text(snapshot.components)]
        embeds += snapshot.embeds
    for embed in embeds:
        parts += [embed.title or "", embed.description or ""]
        for field in embed.fields:
            parts += [field.name or "", field.value or ""]
    return "\n".join(p for p in parts if p)


def is_crossed_out(message: discord.Message) -> bool:
    """Returns whether a post's whole body is struck through, as one ~~block~~ or piece by piece.

    The body is the text the author typed. Embeds and components only count in a post without any, since Discord adds an
    embed to a post with a link, and the author can't strike that through."""
    typed = "\n".join(part.content for part in (message, *message.message_snapshots) if part.content)
    body = typed or message_text(message)
    rest, struck = STRIKETHROUGH_RE.subn("", body)
    return struck > 0 and UNSTRUCK_RE.fullmatch(rest) is not None


def make_preview(text: str, max_lines: int, width: int = 120) -> str:
    lines = []
    for raw in text.splitlines():
        # Bots often pad their posts with blank Braille characters.
        line = raw.replace(BRAILLE_BLANK, "").strip()
        line = line.lstrip("#>").strip()  # heading/quote markers would break the layout
        if not line or MENTIONS_ONLY_RE.fullmatch(line):  # such as a role ping alone on its line
            continue
        if len(line) > width:
            line = line[: width - 1] + "…"
        lines.append(line)
        if len(lines) == max_lines:
            break
    return "\n".join(lines)


def forwarded_from(message: discord.Message) -> discord.MessageReference | None:
    ref = message.reference
    if ref is not None and ref.type is discord.MessageReferenceType.forward:
        return ref
    return None


def extract_entry(message: discord.Message, preview_lines: int) -> Entry | None:
    text = message_text(message)
    stamps = [int(s) for s in TIMESTAMP_RE.findall(text)]
    posted = int(message.created_at.timestamp())
    if ON_FILL_RE.search(text):
        stamps.append(posted)
    if not stamps:
        return None
    timestamp = min(stamps)  # so "<start> - <end>" is listed under the start
    forward = forwarded_from(message)
    return Entry(
        timestamp=timestamp,
        author_id=message.author.id,
        preview=make_preview(text, preview_lines),
        url=forward.jump_url if forward else message.jump_url,
        message_id=message.id,
        on_fill=timestamp == posted and bool(ON_FILL_RE.search(text)),
        forwarded=forward is not None,
        crossed_out=is_crossed_out(message),
    )


def pick_emoji(entry: Entry, emojis: Sequence[str]) -> str:
    """Returns a random emoji, seeded by the message so it stays the same on every render."""
    return random.Random(entry.message_id).choice(emojis) if emojis else ""


def render_entry(entry: Entry, emoji: str = "") -> str:
    ts = entry.timestamp
    prefix = f"{emoji} " if emoji else ""
    when = f"**On fill** (posted <t:{ts}:R>)" if entry.on_fill else f"**<t:{ts}:f>** (<t:{ts}:R>)"
    who = f"fwd by <@{entry.author_id}>" if entry.forwarded else f"<@{entry.author_id}>"
    lines = [f"{prefix}{when} · {who} · [jump]({entry.url})"]
    lines += [f"> {line}" for line in entry.preview.splitlines()]
    return "\n".join(lines)


def upcoming(entries: Iterable[Entry], now: float, keep_seconds: float) -> list[Entry]:
    """Returns the entries to list: not crossed out, and not started or started less than keep_seconds ago."""
    return [e for e in entries if not e.crossed_out and e.timestamp + keep_seconds > now]


def render_pages(entries: Iterable[Entry], emojis: Sequence[str] = (), empty_text: str = EMPTY_TEXT) -> list[str]:
    """Renders the sorted list, split into pages that each fit in one embed."""
    pages: list[str] = []
    current = ""
    for entry in sorted(entries, key=lambda e: (e.timestamp, e.url)):
        block = render_entry(entry, pick_emoji(entry, emojis))
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) > EMBED_LIMIT and current:
            pages.append(current)
            current = block
        else:
            current = candidate
    pages.append(current or empty_text)
    return pages
