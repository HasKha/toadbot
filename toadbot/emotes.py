"""Matching another server's custom emote to one the bot can use, by name.

A bot can only react with custom emotes from servers it's in. Servers name their copies of the same GW2 icon
differently (:Troubadour~1:, :0_mesmer_troubadour:, :84_Troubadour:), so beyond the same name, GW2 classes and roles
are recognized inside a name. Nothing else is compared loosely: short chat emotes (:anger:, :W1:) turn up inside, or
look like, names they have nothing to do with, and a wrong reaction is a wrong role to sign up for.
"""

from __future__ import annotations

import re
from typing import Iterable

import discord

# A name can end in ~1, ~2...: Discord adds it when the poster has several emotes with the same name.
CUSTOM_EMOTE_RE = re.compile(r"<a?:([\w~]+):(\d+)>")

# Each profession's elite specializations. One missing here (a new one) is still matched by its exact name, but
# :mesmer_newspec: counts as its profession until it's added.
SPECIALIZATIONS = {
    "guardian": ("dragonhunter", "firebrand", "willbender", "luminary"),
    "warrior": ("berserker", "spellbreaker", "bladesworn", "paragon"),
    "revenant": ("herald", "renegade", "vindicator", "conduit"),
    "engineer": ("scrapper", "holosmith", "mechanist", "amalgam"),
    "ranger": ("druid", "soulbeast", "untamed", "galeshot"),
    "thief": ("daredevil", "deadeye", "specter", "antiquary"),
    "elementalist": ("tempest", "weaver", "catalyst", "evoker"),
    "mesmer": ("chronomancer", "mirage", "virtuoso", "troubadour"),
    "necromancer": ("reaper", "scourge", "harbinger", "ritualist"),
}
PROFESSIONS = frozenset(SPECIALIZATIONS)
SPECS = frozenset(s for specs in SPECIALIZATIONS.values() for s in specs)
BOONS = frozenset({"quick", "alac"})
ROLES = frozenset({"dps", "heal", "tank"})
DAMAGE = frozenset({"condi", "power"})  # only tells two emotes of the same role apart

# Words ending in "a" that can come before a role: the "a" of :megadps: isn't alac's, like the one of :VLADPS: is.
NOT_ALAC = "".join(f"(?<!{word[:-1]})" for word in ("mega", "giga", "ultra", "extra", "meta", "alpha", "beta"))
# Spellings of the above, replaced in order in a name as written (any case, with its separators).
SPELLINGS = [(re.compile(pattern, re.IGNORECASE), term) for pattern, term in (
    # Words with a term in them by chance (but HealThief is fine), then GW2 names that aren't classes or roles.
    (r"(?<![a-z])stranger|palace|tankard|health(?!ief)", "-"),
    (r"vale_?guardian|amalgamate|arc_?dps|dps_?(?:report|log|meter)", "-"),
    (r"quickness", "quick"), (r"alacrity", "alac"), (r"healer", "heal"),
    (r"spectre", "specter"), (r"berzerker", "berserker"),
    (r"q(?=dps|heal)|(?<![a-z])q_(?=dps|heal)", "quick"),
    (NOT_ALAC + r"a(?=dps|heal)|(?<![a-z])a_(?=dps|heal)", "alac"),
)]
# A term as one word or part of one, or split into whole words (dragon_hunter): :orange_red: isn't a ranger.
TERM_RES = [(term, re.compile(rf"{term}|(?<![a-z]){'_*'.join(term)}(?![a-z])"))
            for group in (SPECS, PROFESSIONS, BOONS, ROLES, DAMAGE) for term in sorted(group)]


def plain_name(name: str) -> str:
    """An emote's name without what doesn't tell two emotes apart: case, underscores and Discord's ~1."""
    return re.sub(r"~\d+$", "", name).replace("_", "").lower()


def gw2_terms(name: str) -> tuple[frozenset[str], bool]:
    """The GW2 terms in an emote's name, and whether it's made of nothing else (digits and separators aside).

    The profession is left out beside its elite specialization: mesmer_troubadour is just troubadour.
    """
    text = name
    for pattern, term in SPELLINGS:
        text = pattern.sub(term, text)
    # OrangeRed -> orange_red, VLDragonHunter -> vl_dragon_hunter, but DPSs stays one word.
    text = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]{2})|[\d~]", "_", text).lower()
    terms = set()
    for term, pattern in TERM_RES:
        text, found = pattern.subn(" ", text)  # a space, so what's around it doesn't join into another term
        if found:
            terms.add(term)
    if terms & SPECS:
        terms -= PROFESSIONS
    return frozenset(terms), bool(terms) and not text.strip(" _")


def gw2_subject(terms: frozenset[str]) -> frozenset[str]:
    """What an emote with these terms stands for: its elite specialization, else a boon with its role, else its
    profession, else a role or boon alone."""
    boons, roles = terms & BOONS, terms & ROLES
    return terms & SPECS or (boons and roles and boons | roles) or terms & PROFESSIONS or boons | roles


def closest_emoji(name: str, emojis: Iterable[discord.Emoji], guild_id: int | None = None) -> discord.Emoji | None:
    """The emoji to use for an emote with this name, or None if none fits.

    One with the same name, else one named after the same GW2 class or role and nothing the emote isn't: quickdps is
    used for VLQuickDPSRanged, but not for quickheal or dps. Of several, the most specific (condidps over dps), then
    one from the server `guild_id`, then the oldest, so the choice is stable.
    """
    emojis = list(emojis)

    def preference(e: discord.Emoji) -> tuple[bool, int]:
        return e.guild_id != guild_id, e.id

    plain = plain_name(name)  # empty for :__:, often a blank spacer: not the same as another
    same = [e for e in emojis if plain and plain_name(e.name) == plain]
    if same:
        return min(same, key=preference)
    terms, _ = gw2_terms(name)
    subject = gw2_subject(terms)
    if not subject:
        return None
    fits = []
    for e in emojis:
        own, only_gw2 = gw2_terms(e.name)
        if only_gw2 and own <= terms and gw2_subject(own) == subject:
            fits.append(((-len(own), *preference(e)), e))
    return min(fits, key=lambda fit: fit[0])[1] if fits else None


def usable_emote(client: discord.Client, mark: str, guild_id: int | None = None) -> str:
    """The emote to react with, in the server `guild_id`, for one written in a post: itself if the bot can use it, else
    the bot's closest one, from any server it's in. Unchanged if there's none."""
    custom = CUSTOM_EMOTE_RE.fullmatch(mark)
    if not custom:
        return mark  # unicode: always usable
    usable = [e for e in client.emojis if e.is_usable()]
    if any(e.id == int(custom.group(2)) for e in usable):
        return mark
    return str(closest_emoji(custom.group(1), usable, guild_id) or mark)
