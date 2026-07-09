"""The continuous live-monitoring loop with graceful shutdown."""

from __future__ import annotations

import logging
import signal
import threading

from . import indicators, ui
from .alerts import AlertEngine
from .config import Config
from .data import FetchError, get_fetcher
from .notify import NotifierHub

log = logging.getLogger("crypto_monitor.monitor")


class Monitor:
    def __init__(self, config: Config):
        self.config = config
        self.fetcher = get_fetcher(config)
        self.engine = AlertEngine(config)
        self.hub = NotifierHub(config)
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _install_signal_handlers(self) -> None:
        def handler(_signum, _frame):
            print("\n\033[90mShutting down…\033[0m")
            self._stop.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, handler)
            except ValueError:  # not in main thread (e.g. Streamlit) — ignore
                pass

    def _poll_once(self) -> list[tuple[str, indicators.IndicatorSet]]:
        snapshots = []
        for symbol in self.config.symbols:
            try:
                df = self.fetcher.fetch_ohlcv(symbol)
            except FetchError as exc:
                log.warning("skip %s: %s", symbol, exc)
                continue
            ind = indicators.compute(df, self.config)
            for alert in self.engine.evaluate(symbol, ind):
                self.hub.dispatch(alert)
            snapshots.append((symbol, ind))
        return snapshots

    def run(self) -> None:
        self._install_signal_handlers()
        log.info("monitoring %s every %ds via %s",
                 ", ".join(self.config.symbols), self.config.alert_interval,
                 self.config.source)
        while not self._stop.is_set():
            try:
                snapshots = self._poll_once()
                if snapshots:
                    ui.render_dashboard(snapshots, self.config,
                                        self.config.alert_interval)
                else:
                    print("⚠️  no data this cycle — will retry")
            except Exception as exc:  # never let one bad cycle kill the loop
                log.error("poll cycle error: %s", exc)
            # Interruptible sleep so Ctrl+C is instant.
            self._stop.wait(self.config.alert_interval)
        print("Goodbye — happy trading. 👋")
