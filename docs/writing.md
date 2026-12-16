# Writing

How docs and comments read.

## Sentences

- Short. One idea per sentence. End it with a period.
- Subject first, then verb, then object. No heavy clause before the point.
- Name who acts: "The bot deletes it", not "It is deleted".
- A colon introduces a list or a short definition. Never chain clauses with colons, semicolons or dashes.
- Plain words. Cut filler: "itself", "own", "as it is", "in turn".

## What to cut

Deleting beats rephrasing.

- Sentences about the text: "This page shows…", "X is explained in Y". At most "See X.", when the reader would not find
  X otherwise.
- Sentences that restate the code, or another doc.
- Asides, hedges and history the reader does not act on.

## What to keep

Every load-bearing fact, in fewer words:

- numbers, names and units
- when a thing is null or valid, and how long it lives
- what breaks if a rule is broken
- what Discord was seen to do
- why a non-obvious choice was made

Shorter, never vaguer.

## Lists

- Bullets for parallel facts, cases or conditions.
- Numbers for steps in order.

## Docs

- Each doc has one reader: the people in a server, whoever runs the bot, or whoever works on it. Docs for the first two
  speak to them as "you".
- Lines stop at 120 columns, so a diff shows what changed. Markdown cannot wrap a table row, so a table whose cells hold
  prose is a list instead.

## Comments

- A comment describes the code, never the change. It must read as true had the code always been this way. *now*,
  *instead* and *no longer* mean it is narrating.
- A fact lives beside what it is about, however long it takes. A comment on a number says where it came from and what
  bounds it.
- A docstring starts with what the function does: "Returns…", "Adds…".
