"""crypto_monitor — a lightweight real-time crypto scalping alert tool.

Monitors live OHLCV data for one or more symbols (BTCUSDT, ETHUSDT, …), computes
a configurable set of technical indicators (EMA cross, RSI, Bollinger Bands,
MACD, Stochastic, volume spikes), and fires colored terminal + logged + optional
webhook alerts on a short interval — built for traders who want 30-second signals
without staring at charts.

Run it:  ``python -m crypto_monitor --symbols BTCUSDT ETHUSDT``
Backtest: ``python -m crypto_monitor --backtest --symbols BTCUSDT``

The package is intentionally modular:

* ``config``     — typed configuration, loaded from defaults → config.json → CLI.
* ``data``       — OHLCV fetchers (Binance REST, CCXT, CoinGecko) with retries.
* ``indicators`` — pandas/numpy indicator calculations.
* ``alerts``     — turn indicator state into de-duplicated Alert objects.
* ``notify``     — console / file / Discord / Telegram / email delivery.
* ``ui``         — colored terminal dashboard + audible beeps.
* ``backtest``   — evaluate signal performance on historical candles.
* ``monitor``    — the continuous live loop.
"""

__version__ = "1.0.0"
