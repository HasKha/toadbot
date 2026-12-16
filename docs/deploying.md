# Deploying to the Pi

The live bot runs on the maintainer's Raspberry Pi 4 (arm64), reached as `ssh rpi`. The Pi is also the LAN's DNS server.
Pi-hole runs in the same Compose stack, so a change to the stack must not take it down.

For running the bot anywhere else, see [setup.md](setup.md#run-it).

## Layout on the Pi

- `~/toadbot`: a git clone of this repo. Compose builds the bot from it (`build: ../toadbot`).
- `~/stack/compose.yaml`: the Pi's Compose file, with the `pihole` and `toadbot` services. It is in no repo.
- `~/stack/toadbot.env`: the bot's token and other environment variables. It holds secrets, so never print it.
- `~/stack/toadbot.json`: the live `config.json`, with the channel IDs. It is mounted as `/app/config.json:ro`.

This repo holds only the bot. It has no Compose, Pi-hole or other Pi files.

## Deploying a change

Edit code on the Windows machine, never on the Pi. Both checkouts can commit and push, so they can diverge. Check before
overwriting either. The remote is `github:HasKha/toadbot.git`, where `github` is a `Host` alias in each machine's
`~/.ssh/config`.

1. Get the change onto the Pi, in one of these ways:
   - **It is pushed.** Check that the Pi's checkout is clean and has nothing unpushed, with `git status --short` and
     `git log origin/main..HEAD`. Then run `git pull --ff-only` there.
   - **It is not committed.** Copy every changed or new file that `git status --short` lists here to the same path under
     `rpi:toadbot/`. Copy tests and docs too, so a commit made on either machine is complete. Say which files you
     copied. Pushing is the maintainer's call.
   - **The Pi must match `origin/main`.** Run the same two checks there first, so you lose no unpushed commit or local
     change. Then run `git reset --hard origin/main`.
2. Rebuild and restart, and read the startup logs:

   ```bash
   cd ~/stack && docker compose up -d --build toadbot
   docker compose logs --since 2m toadbot
   ```

A good start has no permission warnings, and logs:

- `Logged in as ...`
- the channels of each feature
- `Watching #... found N timestamped posts`, once per list

## Changing the config

1. If the change needs new code, deploy the code first. The old code exits on a config format it does not know.
2. Copy `~/stack/toadbot.json` to `toadbot.json.old`, and keep it until the bot has started cleanly.
3. Edit `~/stack/toadbot.json`.
4. Run `docker compose restart toadbot` in `~/stack`.

## Looking into a problem

### A crash loop

Stop the bot first with `docker compose stop toadbot`, then diagnose. Every restart logs in again, and Discord's daily
login limit is low.

### Logs

Run `docker compose logs --since 2h toadbot` in `~/stack`. Add `| sed "s/\x1b\[[0-9;]*m//g"` to strip the colours.

### A live message, as the bot sees it

This reads the message with the bot's token from inside the container, so the token is never printed. It shows the
message's flags and content, and its reactions with whether the bot placed them.

```bash
cd ~/stack && docker compose exec -T toadbot python - <<"EOF"
import os, json, urllib.request
url = "https://discord.com/api/v10/channels/CHANNEL_ID/messages/MESSAGE_ID"
req = urllib.request.Request(url, headers={"Authorization": "Bot " + os.environ["DISCORD_TOKEN"],
                                           "User-Agent": "DiscordBot (toadbot, 1)"})
m = json.load(urllib.request.urlopen(req))
print(m.get("edited_timestamp"), m.get("flags"), [(r["emoji"], r["me"]) for r in m.get("reactions", [])])
print(repr(m["content"]))
EOF
```

A 404 means a wrong channel or a deleted message.

### One-off runs

`docker compose run` under a `timeout` leaves its container behind. Remove it afterwards.
