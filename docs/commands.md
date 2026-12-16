# Signing up and commands

For the people in a server with the bot.

## Signing up

React to the event post with the emote of each role you want. If the post has a thread, the bot adds you to it.

## Choosing people

Signups only say who wants a role. The host chooses who gets it, by editing the post. Put the @mentions on the line of
the role's emote:

```
:tank: @name1 @name2
:heal: @name2 @name3
:dps:  @name4 @name5
```

- An emote with no names is an open role.
- A line with several emotes counts for the first one.
- Someone mentioned on a line without an emote is not chosen.
- Names must be real user mentions. Plain text and role mentions do not count.

The host is whoever made the post. A post made by a bot has no host.

## Commands

Run them in the thread of an event post, in a channel the bot is set up for. Errors show only to you.

### /listsignups

Shows one line per emote on the post, with the count and who reacted. It counts every emote, including ones people
added, and leaves bots out.

The last line is the number of players. Each person counts once, however many emotes they picked. The host counts too.

### /pingchosen

Pings everyone the host [chose](#choosing-people), and the host, with one line per role.

`/pingchosen name:Toad Commander` adds the squad-join command in a code block, to copy into GW2's chat:

```
/sqjoin Toad Commander
```

The name can be a character or an account name (`Name.1234`).

### /remind

`/remind minutes:30` does what `/pingchosen` does, 30 minutes before the event starts. The most is 1440 minutes, a day.

- It reads the post again on every edit. You can set it before choosing anyone, and change the start time later.
- If the time comes with no one chosen, it waits for an edit that chooses someone.
- It pings once. It is dropped if the event starts first, or if the post is deleted or loses its start time.
- The same `minutes` again replaces the reminder. Different `minutes` add another one. Reminders due together ping once.
- It refuses events that have started, and posts with no start time, such as "on fill".
- A restart of the bot drops every pending reminder.

### /remindme

`/remindme minutes:30` DMs you 30 minutes before the event starts, whether or not you are chosen. The DM has the post's
first line, its start time in your time zone, and a link to the post.

- Only you see the command's replies.
- It follows the post, refuses posts and is lost on a restart as [`/remind`](#remind) is.
- The same `minutes` again replaces your reminder. It never affects `/remind` or anyone else's `/remindme`.
- If your privacy settings block DMs from the bot, it pings you in the thread.
