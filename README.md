# toadbot

A Discord bot for organizing events. You post an event in a channel. The bot lists it, opens a thread on it, collects
signups and reminds people.

An *event post* is a post with a Discord timestamp (`<t:1760000000:F>`) or "on fill" in it.

## Features

You turn these on per channel:

- [Event list](docs/features.md#event-list): keeps a sorted list of upcoming events in another channel.
- [Event threads](docs/features.md#event-threads): opens a thread on each new event post, and adds the poster and
  everyone who reacts.
- [Signup reactions](docs/features.md#signup-reactions): reacts to each new event post with the emotes in it, so people
  can click one to sign up.
- [Past forwards](docs/features.md#past-forwards): deletes forwarded posts some hours after the event starts.
- [Past threads](docs/features.md#past-threads): closes the thread on each event post some hours after the event starts.

These commands work in an event's thread:

- [`/listsignups`](docs/commands.md#listsignups): shows who signed up for each role.
- [`/pingchosen`](docs/commands.md#pingchosen): pings the people the host chose for each role.
- [`/remind`](docs/commands.md#remind): pings the chosen people some minutes before the event starts.
- [`/remindme`](docs/commands.md#remindme): DMs you some minutes before the event starts.

[Pats](docs/features.md#pats) work in every channel. React to one of the bot's messages with `:ToadPat:`, and it answers
with a happy toad noise.

## Setup

You need Python 3.9+ or Docker.

1. [Create the bot in Discord](docs/setup.md#create-the-bot-in-discord).
2. [Configure it](docs/setup.md#configure-it).
3. [Run it](docs/setup.md#run-it).

## Docs

- [commands.md](docs/commands.md): signing up, choosing people and the commands, for the people in your server
- [features.md](docs/features.md): what each feature does, and the permissions it needs
- [setup.md](docs/setup.md): creating, configuring and running the bot
- [development.md](docs/development.md): tests, code layout, adding a feature
