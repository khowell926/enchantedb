"""Typed configuration for the monitor.

Precedence (lowest → highest):

1. dataclass defaults below,
2. values from a ``config.json`` file,
3. command-line arguments.

Everything is plain stdlib + a dataclass so the config layer has no third-party
dependencies and is trivial to test.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class NotifierConfig:
    """Optional outbound notification channels. All disabled by default."""

    discord_webhook: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    email_smtp_host: str | None = None
    email_smtp_port: int = 587
    email_user: str | None = None
    email_password: str | None = None
    email_to: str | None = None


@dataclass(slots=True)
class Config:
    """All tunable knobs for a monitoring session."""

    # --- market / data ----------------------------------------------------
    symbols: list[str] = field(default_factory=lambda: ["BTCUSDT"])
    interval: str = "1m"                    # candle timeframe
    source: str = "auto"                    # auto|coinbase|binanceus|binance|ccxt|coingecko
    candles_limit: int = 200                # how many candles to keep in memory
    alert_interval: int = 30                # seconds between loop iterations

    # --- indicator toggles ------------------------------------------------
    enabled_indicators: list[str] = field(
        default_factory=lambda: ["ema", "rsi", "bbands", "macd", "volume"]
    )

    # --- indicator parameters --------------------------------------------
    ema_fast: int = 12
    ema_slow: int = 26
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    bb_period: int = 20
    bb_std: float = 2.0
    bb_squeeze_pct: float = 0.05            # bandwidth below this fraction == squeeze
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    stoch_k: int = 14
    stoch_d: int = 3
    stoch_oversold: float = 20.0
    stoch_overbought: float = 80.0
    volume_lookback: int = 20
    volume_spike_mult: float = 2.0

    # --- output -----------------------------------------------------------
    color: bool = True
    sound: bool = True
    clear_screen: bool = True
    log_file: str = "alerts.log"

    # --- resilience -------------------------------------------------------
    max_retries: int = 4
    retry_backoff: float = 2.0             # seconds; doubles each retry
    request_timeout: float = 10.0

    # --- notifiers --------------------------------------------------------
    notifiers: NotifierConfig = field(default_factory=NotifierConfig)

    # ---------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path | None = None, overrides: dict[str, Any] | None = None) -> "Config":
        """Build a config from defaults, an optional JSON file, and overrides."""
        data: dict[str, Any] = {}
        if path:
            p = Path(path)
            if p.exists():
                data = json.loads(p.read_text())
        cfg = cls.from_dict(data)
        if overrides:
            cfg.apply(overrides)
        cfg.validate()
        return cfg

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known and k != "notifiers"}
        cfg = cls(**kwargs)
        if isinstance(data.get("notifiers"), dict):
            ncfg_fields = {f.name for f in fields(NotifierConfig)}
            cfg.notifiers = NotifierConfig(
                **{k: v for k, v in data["notifiers"].items() if k in ncfg_fields}
            )
        return cfg

    def apply(self, overrides: dict[str, Any]) -> None:
        """Overlay non-None values (used for CLI args, which default to None)."""
        known = {f.name for f in fields(self)}
        for key, value in overrides.items():
            if value is None or key not in known:
                continue
            setattr(self, key, value)

    def validate(self) -> None:
        if not self.symbols:
            raise ValueError("at least one symbol is required")
        self.symbols = [s.strip().upper() for s in self.symbols if s.strip()]
        if self.ema_fast >= self.ema_slow:
            raise ValueError("ema_fast must be < ema_slow")
        if self.alert_interval < 1:
            raise ValueError("alert_interval must be >= 1 second")
        # Ensure we always pull enough candles to seed the slowest indicator.
        need = max(self.ema_slow, self.bb_period, self.macd_slow + self.macd_signal,
                   self.rsi_period, self.stoch_k, self.volume_lookback) + 5
        self.candles_limit = max(self.candles_limit, need)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)
