# Lentix Premium Betting Group — Discord Bot

> **Lentix Picks** — *Know the game. Win the bet.*

A Discord bot that powers the **Lentix Premium Betting Group** server. It builds
the server layout, posts betting picks and parlays in a clean "slip" format,
grades them, and keeps a transparent, tracked win/loss record (the **DB** in
*enchantedb*).

![Lentix Picks](https://img.shields.io/badge/Lentix-Picks-7B68EE)

## Features

- **`/setup`** — one command builds the full server: roles (`Capper`, `VIP`,
  `Member`), categories, and channels (`free-picks`, `vip-only`, `analysis`,
  `wins-losses`, `announcements`, `support`, `general`, `discord-intro`, voice).
  `vip-only` is automatically locked to the VIP role. Idempotent — safe to re-run.
- **`/pick`** — post a single pick (matchup, selection, odds, units, optional
  profit boost) to `#free-picks` or `#vip-only`.
- **`/parlay`** — post a multi-leg parlay (legs separated by `;`) styled like the
  Lentix betting slip.
- **`/grade`** — mark a pick `Won` / `Lost` / `Push`. Updates the original slip
  in place and announces it in `#wins-losses`.
- **`/record`** — show the running record: W-L, win rate, and net units (odds- and
  boost-aware).
- **Auto-welcome** — new members get the `Member` role and a greeting in
  `#discord-intro`.
- **Concierge** — a chat agent that engages interested members (in DMs, on a
  mention, or when it sees growth intent like *"how much is VIP?"* / *"how do I
  join?"*), answers conversationally, and steers them to your VIP join link with
  a one-tap button. `/join` posts the call-to-action on demand. A per-user
  cooldown keeps it helpful rather than spammy; set the destination with
  `JOIN_LINK` in `.env`.

## Setup

### 1. Create the bot application

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications)
   → **New Application**.
2. **Bot** tab → add a bot → copy the **token**.
3. Under **Privileged Gateway Intents**, enable **Server Members Intent** and
   **Message Content Intent**.
4. **OAuth2 → URL Generator**: scopes `bot` + `applications.commands`;
   permissions `Manage Roles`, `Manage Channels`, `Send Messages`,
   `Embed Links`, `Read Message History`. Use the generated URL to invite the
   bot to your server.

### 2. Configure & run

```bash
git clone <this-repo>
cd enchantedb

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # then edit .env and paste your DISCORD_TOKEN
python bot.py
```

Set `GUILD_ID` in `.env` to your server's ID for instant slash-command updates
during development (global sync can take up to an hour).

### 3. First run in Discord

1. Invite the bot, then run **`/setup`** (needs Administrator).
2. Post your first play: `/pick matchup:"DET @ HOU" selection:"DET Live ML" odds:+150 tier:Free`
3. Grade it: `/grade pick_id:1 result:Won` → it shows up in `#wins-losses`.
4. Check `/record` any time.

## Project layout

```
bot.py              # entrypoint, loads cogs, syncs slash commands
config.py           # branding, roles, and the server structure /setup builds
database.py         # SQLite persistence + record/units math
utils/embeds.py     # betting-slip + record embeds
cogs/server_setup.py# /setup
cogs/picks.py       # /pick /parlay /grade /record
cogs/welcome.py     # member join handling
cogs/concierge.py   # /join + chat agent that steers members to the VIP link
```

## Notes

- Picks are stored in SQLite at `data/enchantedb.sqlite3` (git-ignored).
- Net units use American odds and apply any profit boost on winning picks.
- Never commit your real `.env` / bot token.
