# crypto_monitor 📈

A lightweight, real-time crypto **indicator alert** tool for short-term scalping
and monitoring — get 30-second signals in a clean colored terminal (or a
Streamlit web dashboard) without staring at charts all day.

It monitors one or more symbols (BTCUSDT, ETHUSDT, …), pulls OHLCV candles from
**Binance** (with automatic **CCXT → CoinGecko** fallback), computes a
configurable set of indicators, and fires **colored + logged + optional
webhook** alerts only when a signal *changes state* (no spam).

## Signals

| Indicator | Alerts on |
|---|---|
| **EMA 12/26 cross** | bullish / bearish crossover |
| **RSI (14)** | oversold `< 30` / overbought `> 70` |
| **Bollinger Bands (20, 2)** | price tags upper/lower band, or a **squeeze** |
| **MACD (12/26/9)** | histogram flips positive/negative |
| **Stochastic (14,3)** | oversold / overbought (opt-in) |
| **Volume spike** | volume ≥ 2× its trailing average |

All thresholds and periods are configurable.

## Install

```bash
cd crypto_monitor
pip install -r requirements.txt          # requests, pandas, numpy
# optional extras:
pip install colorama ccxt streamlit simpleaudio
```

Requires **Python 3.11+**.

## Run

```bash
# From the repo root:
python -m crypto_monitor --symbols BTCUSDT ETHUSDT --interval 1m

# 30s is the default refresh; change it:
python -m crypto_monitor --symbols BTCUSDT --alert-interval 15

# Pick indicators and disable the beep / screen-clear:
python -m crypto_monitor --indicators ema rsi macd volume --no-sound --no-clear

# Use a JSON config (CLI args still override it):
python -m crypto_monitor --config crypto_monitor/config.example.json
```

Press **Ctrl+C** any time for a clean shutdown. Every alert is appended to
`alerts.log` (tab-separated, timestamped).

### Backtest mode

Score how the signals would have performed on historical (or synthetic) candles,
measured by forward return `N` bars after each alert:

```bash
python -m crypto_monitor --backtest --symbols BTCUSDT --horizon 5
python -m crypto_monitor --backtest --synthetic          # offline, no network
```

```
Backtest — BTCUSDT  (forward horizon: 5 bars)
--------------------------------------------------------------
signal          count    win%    avg edge %
EMA_CROSS          14   42.9%       -0.043%
MACD               36   41.7%       -0.044%
RSI                23   34.8%       -0.099%
...
```

> ⚠️ Backtest = quick signal sanity check, **not** a trading simulator: no fees,
> slippage, or position sizing. Past signal behaviour ≠ future results.

### Web dashboard (bonus)

```bash
pip install streamlit
streamlit run crypto_monitor/dashboard.py
```

Same config, fetchers, and alert engine as the CLI — the web and terminal views
always agree.

## Notifications

Console + file logging are always on. Enable outbound channels by filling in the
`notifiers` block of your `config.json`:

```json
"notifiers": {
  "discord_webhook": "https://discord.com/api/webhooks/...",
  "telegram_bot_token": "123:ABC",
  "telegram_chat_id": "987654",
  "email_smtp_host": "smtp.gmail.com",
  "email_user": "you@gmail.com",
  "email_password": "app-password",
  "email_to": "you@gmail.com"
}
```

## Configuration reference

| Key | Default | Meaning |
|---|---|---|
| `symbols` | `["BTCUSDT"]` | symbols to watch |
| `interval` | `1m` | candle timeframe |
| `source` | `auto` | `auto` / `binance` / `ccxt` / `coingecko` |
| `alert_interval` | `30` | seconds between refreshes |
| `enabled_indicators` | `ema,rsi,bbands,macd,volume` | which signals to run |
| `ema_fast/slow` | `12/26` | EMA periods |
| `rsi_period/oversold/overbought` | `14/30/70` | RSI settings |
| `bb_period/std/squeeze_pct` | `20/2.0/0.05` | Bollinger settings |
| `macd_fast/slow/signal` | `12/26/9` | MACD settings |
| `volume_lookback/spike_mult` | `20/2.0` | volume-spike settings |
| `max_retries/retry_backoff` | `4/2.0` | API resilience |

CLI flags override any file value; run `python -m crypto_monitor --print-config`
to see the fully-resolved config.

## Architecture

```
crypto_monitor/
├── config.py       # typed config: defaults → config.json → CLI
├── data.py         # Binance / CCXT / CoinGecko fetchers, retries, fallback
├── indicators.py   # EMA, RSI, Bollinger, MACD, Stochastic, volume (pandas)
├── alerts.py       # indicator state → de-duplicated Alert objects
├── notify.py       # console / file / Discord / Telegram / email delivery
├── ui.py           # colored terminal dashboard + audible beep
├── backtest.py     # replay candles and score signal performance
├── monitor.py      # the live loop + graceful Ctrl+C shutdown
├── cli.py          # argparse entry point (python -m crypto_monitor)
├── dashboard.py    # optional Streamlit web UI
├── sample.py       # synthetic OHLCV for offline demos/tests
└── tests/          # offline unit tests (python crypto_monitor/tests/test_monitor.py)
```

### Extending it

- **New indicator:** add a function in `indicators.py`, surface it in `compute`,
  then add an evaluator in `alerts.py` and register it in `_EVALUATORS`.
- **New notifier:** subclass `Notifier` in `notify.py` and append it in
  `build_notifiers`.

## Disclaimer

Educational tool, **not financial advice**. Technical signals are frequently
wrong; crypto is highly volatile. Never risk more than you can afford to lose.
