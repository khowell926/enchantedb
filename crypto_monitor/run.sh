#!/usr/bin/env bash
# One-command launcher: sets up a virtualenv on first run, then starts the
# monitor. Any arguments are passed straight through to `python -m crypto_monitor`.
#
#   ./crypto_monitor/run.sh                         # BTC + ETH, 1m, defaults
#   ./crypto_monitor/run.sh --symbols BTCUSDT       # just BTC
#   ./crypto_monitor/run.sh --backtest --synthetic  # offline backtest demo
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
cd "$ROOT"

PY="${PYTHON:-python3}"
VENV="$HERE/.venv"

if [ ! -d "$VENV" ]; then
  echo "First-time setup — creating virtualenv and installing deps…"
  "$PY" -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r "$HERE/requirements.txt"
  echo "Done."
fi

# Default to watching BTC + ETH on 1-minute candles if no args are given.
if [ "$#" -eq 0 ]; then
  set -- --symbols BTCUSDT ETHUSDT --interval 1m
fi

exec "$VENV/bin/python" -m crypto_monitor "$@"
