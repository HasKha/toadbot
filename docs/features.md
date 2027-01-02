# Features

What each feature does, for the people running the bot. [setup.md](setup.md#configure-it) has the settings.

An *event post* is a post with a Discord timestamp (`<t:1760000000:F>`) or "on fill" in it. Its start time is its
earliest timestamp.

These hold for every feature you turn on per channel:

- Each works alone. A channel can have threads or reactions without being listed.
- The [invite link](setup.md#create-the-bot-in-discord) grants every permission named here, except Manage Threads. A
  channel's own settings can still deny one.
- Without a permission it needs, a feature stops in that channel. The bot logs a warning once, and everything else keeps
  working. The feature resumes within a minute of you granting the permission.

The bot has no database. On startup it scans its channels again, then follows new, edited and deleted posts.

## Event list

`"list_in"` keeps a sorted list of a channel's upcoming events in a list channel. Each entry has the time, the author,
the post's first lines and a link. The bot edits its list messages in place.

A channel can feed several lists, and a list can collect several channels.

What it lists:

- **Timestamps** anywhere in a post: its text, its embeds or its layout components, a newer message format some bots
  use.
- **"On fill"** events, which start as soon as enough people join. "on-fill" and "onfill" in any case count too. The
  list shows *On fill* and sorts them by when they were posted. If the post also has a timestamp before that, the
  timestamp wins.
- **Forwards** from any server, even one the bot is not in. The entry links to the original and shows *fwd by* whoever
  forwarded it. Discord's copy is frozen, so the bot never sees later edits to the original.

It cannot list a plain link to a message in a server the bot is not in.

An event leaves the list 2 hours after it starts. [`KEEP_AFTER_START_HOURS`](setup.md#env) changes that.

To take an event off the list sooner, edit the post and cross out all of its text: `~~text~~`. Undo it to list the event
again.

- Crossing out each line works too. If any text is left uncrossed, even a role ping, the event stays listed.
- Only the list changes. The post's thread, reactions and reminders carry on.

Each entry starts with a random custom emoji of the list channel's server. An event keeps its emoji.

**Permissions:** View Channel and Read Message History in both channels. Send Messages and Embed Links in the list
channel. If a list misses one, only that list stops.

## Event threads

`"threads"` opens a thread on each new event post and adds the poster. The thread is named after the post's first line
and the event's time and date, such as "Raid night | R-2 Fri Dec 12". An "on fill" post gets no time or date.

- The time is in hours from the nearest Guild Wars 2 daily reset (00:00 UTC). "R-2" is 2 hours before it, "R+1.5" an
  hour and a half after.
- The date is in the [`"timezone"`](setup.md#configjson) setting's time zone. Changing it does not rename threads.
- These posts get no thread: forwards, posts from before the bot started, and posts that only become events when edited.
- On a post made by a bot, it opens the thread and adds nobody.
- A thread archives after a week without activity, the longest Discord allows.

Whoever reacts to an event post, with any emote, is added to its thread. This includes threads someone else opened.

- If the thread is archived, the bot reopens it. It does not if [past threads](#past-threads) are closed in the channel
  and this one's time has passed.
- Reactions on a forward, and reactions by bots, add nobody.

**Permissions:** Create Public Threads and Send Messages in Threads.

## Signup reactions

`"signup_reactions"` adds each emote in a new event post as a reaction, so people can click one to sign up. It works
with custom and unicode emotes, up to 20, Discord's limit.

- When someone edits the post, only the emotes the edit added get a reaction.
- The bot tries each emote once per post. It skips one it cannot use, and logs a warning.
- Forwards get no reactions.
- A post from before the bot started gets none either. The first edit the bot sees only records its emotes. Emotes that
  later edits add get a reaction.

**Permissions:** Add Reactions. Use External Emojis for emotes from a server other than the channel's.

### Emotes from other servers

A bot can only use custom emotes from servers it is in. For any other, it looks for its own version of the emote in all
of its servers. To give it more emotes, add them to any server it is in. A separate server saves slots in yours. You do
not need to restart it.

An emote with the same name always wins, ignoring case and underscores. Otherwise the bot recognizes GW2 classes and
roles anywhere in the name:

| The post's emote | The bot's emote |
|---|---|
| `:0_mesmer_troubadour:` | `:Troubadour:` |
| `:84_Troubadour:` | `:Troubadour:` |
| `:VLQuickDPSRanged:` | `:quickdps:` |
| `:quick_ranged_dps:` | `:quickdps:` |
| `:qDPS:` | `:quickdps:` |
| `:VLCondiDPS:` | `:condidps:`, or else `:dps:` |
| `:chrono:`, `:VLChrono:` | `:Chronomancer:` |

- **Roles** are dps, heal and tank, alone or with quick(ness) or alac(rity).
- Quick or alac alone counts as its dps, unless the bot has an emote for just the boon. So `:alac:` is `:alacdps:`.
- A name with several terms counts as the first of these it has: elite specialization, role with quick or alac,
  profession, role. So `:quick_dps_herald:` is Herald.
- The start of a class's name counts as the full name, if it has 4 letters or more and fits only one class. It has to be
  a separate word: `:VLChrono:` but not `:leychrono:`.
- `SHORT_NAMES` in `toadbot/emotes.py` lists other short names, like `:mes:` and `:fb:`. `NOT_SHORT` lists words that
  never count, like `:dead:` and `:range:`. If a word gets a wrong class, add it there.
- `:toad:` counts as `:toadpog:`, unless the bot has a `:toad:`. `CHAT_ALIASES` in `toadbot/emotes.py` holds such pairs.
- Emotes that match the same one share a reaction. `:VLQuickDPS:` and `:VLQuickDPSRanged:` share `:quickdps:`.

The bot skips an emote when a match would be wrong or unclear:

- An elite specialization it has no emote for. It does not use the profession's.
- Quick heal and alac heal, if it has no `:quickheal:` or `:alacheal:`. With `:heal:` for both, nobody could tell them
  apart.
- A name with two roles, like `:HealTank:`, or with both quick and alac.
- Other abbreviations and misspellings, like `:sb:`, which could be Soulbeast or Spellbreaker.

Give the bot's emotes plain full names. One with anything else in its name, like `:toad_druid:`, or a short name, like
`:chrono:`, only matches the same name.

When Guild Wars 2 adds elite specializations, add them to `SPECIALIZATIONS` in `toadbot/emotes.py`. Check
whether `SHORT_NAMES` and `NOT_SHORT` need new words too.

## Past forwards

`"delete_past_forwards": 2` deletes a forwarded event post 2 hours after the event starts.

- If that time has already passed when someone posts the forward, the bot deletes it at once.
- A forward without a timestamp is deleted 4 hours after it was posted, whatever the setting. This includes "on fill"
  forwards and forwards that are not events. A time in plain text, like "Friday 8pm", is not a timestamp.
- A forward with a thread stays, even if the thread is closed. If the thread is deleted later, the bot deletes the
  forward on its next startup.
- The channel's own posts always stay.
- On startup, the bot scans the channel and deletes the forwards whose time passed while it was off. It does the same
  when it gets its permissions back. [`HISTORY_LIMIT`](setup.md#env) limits the scan.
- A deleted forward leaves the event list too, even if `KEEP_AFTER_START_HOURS` is longer.

**Permissions:** Read Message History and Manage Messages.

## Past threads

`"close_past_threads": 4` closes (archives) the thread on an event post 4 hours after the event starts. The channel's
list of threads then holds only the events still to come.

- Anyone can still read a closed thread. A message in it reopens it, and the bot then leaves it open.
- If an edit changes the start time, the closing time moves with it.
- Threads on forwards and on "on fill" posts stay open, until Discord archives them after a week without activity.
- On startup, the bot closes the open threads whose time passed while it was off.

**Permissions:** none for the threads the bot opened. Manage Threads for threads someone else opened. Without it, those
stay open, and the bot logs each one.

## Pats

When someone reacts to one of the bot's messages with a pat emote, the bot replies with a happy noise, like *happy toad
noises* 🐸. It works in every channel except list channels, and needs no setup.

- The pat emote is `:ToadPat:`. [`"pat_emotes"`](setup.md#configjson) changes it, or turns pats off.
- The bot answers at most one pat per channel every 15 seconds.
- Pats from bots get no answer.

**Permissions:** Send Messages, or Send Messages in Threads in a thread.
