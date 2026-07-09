"""Optional Streamlit web dashboard (bonus).

Run it with:

    pip install streamlit
    streamlit run crypto_monitor/dashboard.py

It reuses the same config, fetchers, indicators, and alert engine as the CLI, so
the web view and the terminal view always agree. Kept out of the core import
path so Streamlit stays an optional dependency.
"""

from __future__ import annotations

import time

try:
    import streamlit as st
except ImportError:  # pragma: no cover - streamlit is an optional extra
    raise SystemExit(
        "Streamlit is not installed. Run:  pip install streamlit\n"
        "then:  streamlit run crypto_monitor/dashboard.py"
    )

from crypto_monitor import indicators
from crypto_monitor.alerts import AlertEngine
from crypto_monitor.config import Config
from crypto_monitor.data import FetchError, get_fetcher


def _color(direction: str) -> str:
    return {"bullish": "🟢", "bearish": "🔴", "neutral": "🟡"}.get(direction, "")


def main() -> None:
    st.set_page_config(page_title="crypto_monitor", page_icon="📈", layout="wide")
    st.title("📈 crypto_monitor — live signals")

    with st.sidebar:
        st.header("Settings")
        symbols_raw = st.text_input("Symbols (comma-separated)", "BTCUSDT,ETHUSDT")
        interval = st.selectbox("Interval", ["1m", "5m", "15m", "1h"], index=0)
        refresh = st.number_input("Refresh seconds", 5, 300, 30, step=5)
        source = st.selectbox(
            "Source", ["auto", "coinbase", "binanceus", "binance", "ccxt",
                       "coingecko"])
        run = st.toggle("Live", value=True)

    symbols = [s.strip().upper() for s in symbols_raw.split(",") if s.strip()]
    config = Config.load(overrides={"symbols": symbols, "interval": interval,
                                    "source": source, "color": False, "sound": False})

    # Persist the alert engine + history across reruns.
    if "engine" not in st.session_state:
        st.session_state.engine = AlertEngine(config)
        st.session_state.alerts = []
    engine: AlertEngine = st.session_state.engine

    fetcher = get_fetcher(config)
    cols = st.columns(len(symbols) or 1)

    for col, symbol in zip(cols, symbols):
        with col:
            st.subheader(symbol)
            try:
                df = fetcher.fetch_ohlcv(symbol)
            except FetchError as exc:
                st.error(f"{exc}")
                continue
            ind = indicators.compute(df, config)
            st.metric("Price", f"${ind.price:,.2f}")
            rsi = ind.get("rsi")
            if rsi is not None:
                st.metric("RSI(14)", f"{rsi:.1f}")
            hist = ind.get("macd_hist")
            if hist is not None:
                st.metric("MACD hist", f"{hist:+.2f}")
            st.line_chart(df["close"], height=180)
            for alert in engine.evaluate(symbol, ind):
                st.session_state.alerts.insert(
                    0, f"{_color(alert.direction)} {alert.timestamp:%H:%M:%S} "
                       f"{alert.symbol} — {alert.title}: {alert.detail}")

    st.divider()
    st.subheader("Recent alerts")
    for line in st.session_state.alerts[:25]:
        st.write(line)

    if run:
        time.sleep(int(refresh))
        st.rerun()


if __name__ == "__main__":
    main()
