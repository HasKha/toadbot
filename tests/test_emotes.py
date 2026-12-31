"""Tests for matching other servers' emotes to the bot's own (emotes.py). Run with: pytest"""

from types import SimpleNamespace as NS

import pytest
from conftest import CUSTOM, EVENT, HEART, client_for, edit, fake_message, send

from toadbot.chosen import chosen_rows
from toadbot.emotes import BOONS, DAMAGE, NOT_SHORT, PROFESSIONS, ROLES, SHORT_NAMES, SPECS, closest_emoji
from toadbot.signups import find_emotes


class FakeEmoji(NS):
    """An emoji in one of the bot's servers."""

    def __init__(self, name, id, usable=True, guild_id=1):
        super().__init__(name=name, id=id, guild_id=guild_id, is_usable=lambda: usable)

    def __str__(self):
        return f"<:{self.name}:{self.id}>"


# Classes and roles, among the chat emotes a server has. Some chat emotes are inside a class's name.
CHAT = ("anger", "range", "guard", "gw2", "beast", "brand", "scrap", "hunter", "no", "W1", "t4", "o7", "palace",
        "toad_dance")
NAMES = ("Mesmer", "Troubadour", "Necromancer", "Reaper", "Ranger", "Druid", "Guardian", "Herald", "Firebrand",
         "quickdps", "alacdps", "dps", "heal")
OWN = [FakeEmoji(name, i) for i, name in enumerate(NAMES + CHAT, 1)]


def match(name, own=OWN):
    found = closest_emoji(name, own)
    return found and found.name


def emojis(*names):
    return [FakeEmoji(name, i) for i, name in enumerate(names, 1)]


@pytest.mark.parametrize("name, expected", [
    ("Troubadour", "Troubadour"),
    ("troubadour", "Troubadour"),
    ("Troubadour~1", "Troubadour"),
    ("0_mesmer_troubadour", "Troubadour"),
    ("84_Troubadour", "Troubadour"),
    ("VLQuickDPS", "quickdps"),
    ("VLQuickDPSRanged", "quickdps"),
    ("leyrangedquickdps", "quickdps"),
    ("VLAlacDPS", "alacdps"),
    ("quick_ranged_dps", "quickdps"),  # apart
    ("DPSAlac", "alacdps"),  # swapped
    ("QuicknessDPS", "quickdps"),
    ("alacrity_dps", "alacdps"),
    ("qDPS", "quickdps"),
    ("84_aDPS", "alacdps"),
    ("VLADPS", "alacdps"),
    ("VLaDPS", "alacdps"),
    ("leyadps", "alacdps"),
    ("a_dps", "alacdps"),
    ("VLQDPS", "quickdps"),
    ("q_dps", "quickdps"),
    ("megadps", "dps"),  # not "a dps"
    ("Mega_DPS", "dps"),
    ("UltraDPS", "dps"),
    ("condi_dps", "dps"),
    ("VLDPS", "dps"),
    ("leydps", "dps"),
    ("DPSs", "dps"),
    ("Healer", "heal"),
    ("leyheal", "heal"),
    ("necromancer_reaper", "Reaper"),
    ("84_Mesmer", "Mesmer"),
    ("leyranger", "Ranger"),
    ("BestRanger", "Ranger"),
    ("best_ranger", "Ranger"),
    ("ToadDance", "toad_dance"),
    ("ToadDance~1", "toad_dance"),
])
def test_matches_the_bots_own_emote(name, expected):
    assert match(name) == expected


@pytest.mark.parametrize("name, expected", [
    ("quick_dps_herald", "Herald"),
    ("quick_dps_firebrand", "Firebrand"),
    ("guardian_dps", "Guardian"),
    ("QuickGuardian", "Guardian"),
    ("HealMesmer", "Mesmer"),
    ("guardian_quick_dps", "quickdps"),
])
def test_spec_then_boon_with_role_then_profession_then_role(name, expected):
    assert match(name) == expected


@pytest.mark.parametrize("name", [
    "Scourge", "necromancer_scourge",  # a spec the bot has no emote for doesn't get its profession's
    "QuickHeal", "AlacHeal",  # two roles one heal reaction couldn't tell apart
    "Soulbeast", "Dragonhunter", "Scrapper",  # chat emotes are inside these
    "vale_guardian", "ValeGuardian", "arcdps", "arc_dps", "dpsreport", "dps_meter",  # GW2, but not a class or role
    "orange_red", "OrangeRed", "range_rifle", "RangeRifle", "the_alliance",  # a term only across two words
    "HealTank", "QuickAlacDPS",  # two roles, or both boons
    "big_palace", "stranger_things", "healthy", "healthbar", "oh_no", "W5", "T3", "o_O", "ranged", "gw2_logo", "84_", "1234",
])
def test_no_match(name):
    assert match(name) is None


@pytest.mark.parametrize("name", ["Ranger", "84_Ranger", "Guardian", "GW2_Mesmer"])
def test_chat_emotes_never_beat_the_class(name):
    assert match(name) in ("Ranger", "Guardian", "Mesmer")


def test_the_same_name_wins_digits_included():
    assert match("W5", emojis("W1", "W5")) == "W5"
    assert match("84_quickdps", emojis("quickdps", "84_QuickDPS")) == "84_QuickDPS"


def test_the_most_specific_emote_wins_but_never_one_that_says_more():
    own = emojis("dps", "condidps", "quickherald", "Herald", "toad_druid")
    assert match("VLCondiDPS", own) == "condidps"
    assert match("VLPowerDPS", own) == "dps"
    assert match("84_Herald", own) == "Herald"
    assert match("84_Druid", own) is None  # toad_druid isn't a plain class icon


def test_words_with_a_term_in_them_by_chance():
    own = emojis("alac", "tank", "Amalgam")
    assert [match(name, own) for name in ("big_palace", "tankard", "conjured_amalgamate")] == [None] * 3
    assert [match(name, own) for name in ("VLAlac", "leytank", "84_Amalgam")] == ["alac", "tank", "Amalgam"]


def test_quick_and_alac_heal_use_their_own_emotes():
    own = emojis("heal", "quickheal", "AlacHealer")
    for quick, alac in (("QuickHeal", "AlacHeal"), ("qHeal", "aHeal"), ("VLQHeal", "VLAHeal")):
        assert (match(quick, own), match(alac, own)) == ("quickheal", "AlacHealer")


def test_a_boon_alone_is_its_dps_unless_the_bot_has_the_boon():
    own = emojis("dps", "alacheal", "alacdps", "quickdps")
    assert [match(name, own) for name in ("alac", "VLAlac", "Alacrity", "quick")] == ["alacdps"] * 3 + ["quickdps"]
    assert match("VLAlac", emojis("alacdps", "alac")) == "alac"
    assert match("alac", emojis("dps", "alacheal")) is None
    assert match("quick_alac", own) is None


def test_names_in_two_words_and_other_spellings():
    own = emojis("Dragonhunter", "Specter", "Berserker")
    assert [match(name, own) for name in ("84_dragon_hunter", "VLDragonHunter", "VLSpectre", "Berzerker")] == [
        "Dragonhunter", "Dragonhunter", "Specter", "Berserker"]
    assert match("VLSpecter", emojis("Spectre")) == "Spectre"


@pytest.mark.parametrize("name, expected", [
    ("chrono", "Chronomancer"),
    ("Chrono~1", "Chronomancer"),
    ("84_chrono", "Chronomancer"),
    ("VLChrono", "Chronomancer"),
    ("qChrono", "Chronomancer"),
    ("quickchrono", "Chronomancer"),
    ("mes_chrono", "Chronomancer"),  # the specialization, as with full names
    ("VLMes", "Mesmer"),
    ("guard", "Guardian"),  # not the chat emote :guardian_dance:
    ("Chronom", "Chronomancer"),
    ("mesm", "Mesmer"),
    ("anti", "Antiquary"),
    ("VLSpb", "Spellbreaker"),
    ("wb", "Willbender"),
    ("cat", None), ("her", None),  # too short to tell
    ("HealFB", None),  # a spec the bot has no emote for
    ("range", None), ("dead", None), ("dragon", None), ("spec", None),  # the start of a class, but a word of its own
    ("theme", None), ("synchronous", None), ("vale_guard", None), ("ValeGuard", None),
])
def test_short_class_names_match_the_full_one(name, expected):
    own = emojis("guardian_dance", "Chronomancer", "Mesmer", "Guardian", "Ranger", "Deadeye", "Dragonhunter", "Specter",
                 "Catalyst", "Herald", "Antiquary", "Spellbreaker", "Willbender")
    assert match(name, own) == expected


def test_every_short_name_is_one_class():
    assert SHORT_NAMES
    assert set(SHORT_NAMES.values()) <= PROFESSIONS | SPECS
    for short, name in SHORT_NAMES.items():
        assert match(f"84_{short}", emojis(*sorted(PROFESSIONS | SPECS))) == name, short


def test_every_blocked_word_would_otherwise_be_a_class():
    classes = PROFESSIONS | SPECS
    for word in NOT_SHORT:
        assert len(word) >= 4 and sum(c.startswith(word) for c in classes) == 1, word
        assert match(word, emojis(*sorted(classes))) is None, word


def test_the_start_of_two_classes_is_neither(monkeypatch):
    monkeypatch.setattr("toadbot.emotes.PROFESSIONS", PROFESSIONS | {"chronicler"})
    own = emojis("Chronomancer")
    assert [match(name, own) for name in ("chron", "chrono")] == [None, "Chronomancer"]


def test_the_bots_own_short_names_only_match_the_same_name():
    own = emojis("guard", "Guardian")  # :guard: is often a chat emote
    assert [match(name, own) for name in ("84_Guardian", "84_guard", "Guard")] == ["Guardian", "Guardian", "guard"]


def test_toad_is_toadpog_unless_the_bot_has_toad():
    own = emojis("toad_dance", "ToadPog")
    assert [match(name, own) for name in ("toad", "Toad~1", "toad_druid")] == ["ToadPog", "ToadPog", None]
    assert match("Toad", emojis("ToadPog", "toad")) == "toad"
    assert match("toad", emojis("toad_dance")) is None


def test_names_of_only_underscores_are_not_the_same():
    assert match("___", emojis("__")) is None


def test_own_names_can_be_decorated():
    assert match("84_Troubadour", emojis("2_Mesmer_Troubadour")) == "2_Mesmer_Troubadour"


def test_every_class_matches_itself_with_the_usual_decorations():
    classes = sorted(PROFESSIONS | SPECS)
    assert len(classes) == 9 + 36
    own = emojis("quickdps", "dps", "heal", *classes)
    for name in classes:
        for post in (name, f"84_{name.title()}", f"VL{name.title()}", f"ley{name}", f"heal_{name}",
                     f"Heal{name.title()}", f"{name}DPS"):
            assert match(post, own) == name, post


def test_no_gw2_term_is_inside_another():
    terms = PROFESSIONS | SPECS | BOONS | ROLES | DAMAGE
    assert [(a, b) for a in terms for b in terms if a != b and a in b] == []


def test_same_name_in_two_servers_prefers_the_posts_server_then_the_oldest():
    own = [FakeEmoji("druid", 9, guild_id=1), FakeEmoji("Druid", 3, guild_id=2), FakeEmoji("Druid", 5, guild_id=2)]
    for name in ("Druid", "84_Druid"):
        assert closest_emoji(name, own, guild_id=1).id == 9
        assert closest_emoji(name, own, guild_id=7).id == 3


# --- in signup reactions ---

def client_with(*emojis):
    client, _ = client_for((1, 2))
    client._connection._emojis = {e.id: e for e in emojis}
    return client


def test_reacts_with_its_own_version_of_foreign_emotes():
    client = client_with(*OWN)
    send(client, message := fake_message(f"{EVENT} <:Troubadour~1:900> {HEART} <a:VLQuickDPS:901>"))
    assert message.calls == ["<:Troubadour:2>", HEART, "<:quickdps:10>"]


def test_an_emote_the_bot_can_use_is_kept():
    client = client_with(*OWN, FakeEmoji("84_Troubadour", 50))
    send(client, message := fake_message(f"{EVENT} <:84_Troubadour:50>"))
    assert message.calls == ["<:84_Troubadour:50>"]


def test_unusable_emojis_are_not_picked():
    client = client_with(FakeEmoji("Druid", 1, usable=False), FakeEmoji("Druid", 2))
    send(client, message := fake_message(f"{EVENT} <:druid:900>"))
    assert message.calls == ["<:Druid:2>"]


def test_without_a_match_the_posts_emote_is_tried():
    client = client_with(*OWN)
    send(client, message := fake_message(f"{EVENT} {CUSTOM}"))
    assert message.calls == [CUSTOM]


def test_emotes_with_the_same_match_give_one_reaction():
    client = client_with(*OWN)
    send(client, message := fake_message(f"{EVENT} <:VLQuickDPS:900> <:VLQuickDPSRanged:901>"))
    assert message.calls == ["<:quickdps:10>"]


def test_the_posts_server_is_preferred():
    client = client_with(FakeEmoji("Druid", 1, guild_id=2), FakeEmoji("Druid", 2, guild_id=1))
    send(client, message := fake_message(f"{EVENT} <:84_Druid:900>"))  # in server 1
    assert message.calls == ["<:Druid:2>"]


def test_a_foreign_emote_added_by_an_edit_is_matched():
    client = client_with(*OWN)
    send(client, fake_message(EVENT, mid=5))
    edit(client, edited := fake_message(f"{EVENT} <:84_Troubadour:900>", mid=5))
    assert edited.calls == ["<:Troubadour:2>"]


def test_find_emotes_reads_names_with_a_duplicate_suffix():
    assert find_emotes("<:Troubadour~1:900>") == ["<:Troubadour~1:900>"]
    assert chosen_rows("<:Troubadour~1:900> <@5>") == [("<:Troubadour~1:900>", [5])]
