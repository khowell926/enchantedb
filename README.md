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
  `wins-losses`, `announcements`, `support`, `crypto-signals`, `general`,
  `discord-intro`, voice).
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

## Crypto price-timing engine 📈

Members play the Cash App / Kalshi **hourly BTC markets** ("BTC price at 6am ≥
$62,800 — Yes @ 42%"). The bot ships a self-contained toolkit for timing those
moves and pricing those bets, backed by **live Coinbase data** (no API key).

- **`/price BTC`** — live price, 24h change, and a one-line timing read.
- **`/signal BTC [interval]`** — full **BUY / SELL / NEUTRAL** score
  (`-100…+100`) with the reasons behind it, blending RSI, EMA 9/21 trend, MACD
  momentum, and Bollinger stretch. Mean-reversion weighted at the extremes:
  it fades blow-off tops and leans into capitulation.
- **`/strike BTC strike:62800 minutes:60 market_pct:42`** — the headline
  feature. Given where BTC is *now* and its recent realized volatility, it
  computes the **fair probability** of finishing above the strike (zero-drift
  geometric-Brownian-motion model) and compares it to the market's quoted odds
  to flag **+EV value on YES / NO** — or tells you to **pass**.
- **`/cryptoalerts on`** — staff toggle. A scheduler watches `CRYPTO_WATCH`
  coins and posts to **`#crypto-signals`** whenever one flashes a strong signal
  (de-duplicated so it only pings on a *change* of state).

> ⚠️ **Not financial advice.** No tool can predict crypto — these are
> statistical estimates from recent price action. The edge comes from spotting
> when the *market's* price disagrees with a volatility-based fair value, not
> from a crystal ball. Never stake more than you can lose.

All the maths lives in the dependency-light `crypto/` package and is unit-tested
offline (`python tests/test_crypto.py`).

### Standalone terminal monitor — `crypto_monitor/`

For traders who want live **30-second scalping alerts** outside Discord, the repo
also ships a self-contained CLI tool: real-time EMA/RSI/Bollinger/MACD/volume
alerts with a colored terminal dashboard, file logging, backtesting, optional
Discord/Telegram/email push, and a bonus Streamlit web UI. It pulls candles from
Binance (CCXT/CoinGecko fallback) and runs independently of the bot.

```bash
python -m crypto_monitor --symbols BTCUSDT ETHUSDT --interval 1m
python -m crypto_monitor --backtest --synthetic      # offline demo
```

See [`crypto_monitor/README.md`](crypto_monitor/README.md) for full docs.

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
bot.py               # entrypoint, loads cogs, syncs slash commands
config.py            # branding, roles, server structure, crypto settings
database.py          # SQLite persistence + record/units math + alert subs
utils/embeds.py      # betting-slip, record, and crypto embeds
cogs/server_setup.py # /setup
cogs/picks.py        # /pick /parlay /grade /record
cogs/welcome.py      # member join handling
cogs/crypto.py       # /price /signal /strike /cryptoalerts + alert loop
crypto/indicators.py # RSI, EMA, MACD, Bollinger, realized volatility
crypto/signals.py    # composite BUY/SELL timing score
crypto/probability.py# strike fair-value + edge (GBM model)
crypto/market_data.py# live Coinbase price/candle fetching
tests/test_crypto.py # offline unit tests for the engine
```

## Notes

- Picks are stored in SQLite at `data/enchantedb.sqlite3` (git-ignored).
- Net units use American odds and apply any profit boost on winning picks.
- Never commit your real `.env` / bot token.
