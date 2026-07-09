"""Crypto price-timing commands and scheduled BUY/SELL alerts.

Slash commands
--------------
* ``/price``   — spot price + a one-line timing read for a coin.
* ``/signal``  — full indicator breakdown and BUY / SELL / HOLD score.
* ``/strike``  — fair-value probability for a Kalshi-style "price above $X at
                 time T" bet, and the edge vs. the market's quoted odds.
* ``/cryptoalerts`` — staff toggle for the scheduled alert loop, which posts to
                 ``#crypto-signals`` whenever a watched coin flashes a strong
                 signal.

The heavy lifting lives in the pure ``crypto`` package; this module is just the
Discord glue plus live-data fetching.
"""

from __future__ import annotations

import logging

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
import database
from crypto import indicators, market_data, probability, signals
from utils import embeds

log = logging.getLogger("lentix.crypto")

# Annualization factor per candle interval (periods per year).
_SECONDS_PER_YEAR = 365 * 24 * 3600


def _periods_per_year(interval: str) -> float:
    gran = market_data.GRANULARITY.get(interval, 3600)
    return _SECONDS_PER_YEAR / gran


class Crypto(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.session: aiohttp.ClientSession | None = None
        # (guild_id, symbol) -> last alerted label, to avoid repeat spam.
        self._last_alert: dict[tuple[int, str], str] = {}

    async def cog_load(self):
        # trust_env lets aiohttp honour HTTPS_PROXY when running behind a proxy.
        self.session = aiohttp.ClientSession(trust_env=True)
        self.alert_loop.start()

    async def cog_unload(self):
        self.alert_loop.cancel()
        if self.session:
            await self.session.close()

    # -- shared data helpers -------------------------------------------------

    async def _load(self, symbol: str, interval: str):
        """Fetch spot + closes for a symbol; returns (spot, closes)."""
        closes = await market_data.fetch_closes(
            self.session, symbol, interval, config.CRYPTO_LOOKBACK
        )
        spot = await market_data.fetch_spot(self.session, symbol)
        return spot, closes

    # -- /price --------------------------------------------------------------

    @app_commands.command(name="price", description="Live crypto price + quick timing read.")
    @app_commands.describe(symbol="Ticker, e.g. BTC, ETH, SOL")
    async def price(self, interaction: discord.Interaction, symbol: str = "BTC"):
        await interaction.response.defer()
        try:
            spot, closes = await self._load(symbol, config.CRYPTO_INTERVAL)
            sig = signals.build_signal(closes)
        except (market_data.MarketError, ValueError) as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        sym = symbol.strip().upper()
        chg = indicators.pct_change(closes, min(24, len(closes) - 1))
        await interaction.followup.send(
            f"**{sym}** ${spot:,.2f}  ({chg:+.2f}% / 24h)  —  "
            f"{embeds._signal_emoji(sig.label)} **{sig.label}** ({sig.score:+.0f})"
        )

    # -- /signal -------------------------------------------------------------

    @app_commands.command(name="signal", description="Full BUY/SELL timing signal for a coin.")
    @app_commands.describe(
        symbol="Ticker, e.g. BTC, ETH, SOL",
        interval="Candle timeframe (default 1h)",
    )
    @app_commands.choices(
        interval=[app_commands.Choice(name=k, value=k)
                  for k in ("5m", "15m", "1h", "6h", "1d")]
    )
    async def signal(
        self,
        interaction: discord.Interaction,
        symbol: str = "BTC",
        interval: app_commands.Choice[str] = None,
    ):
        await interaction.response.defer()
        tf = interval.value if interval else config.CRYPTO_INTERVAL
        try:
            _spot, closes = await self._load(symbol, tf)
            sig = signals.build_signal(closes)
        except (market_data.MarketError, ValueError) as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        await interaction.followup.send(
            embed=embeds.crypto_signal_embed(symbol.strip().upper(), tf, sig)
        )

    # -- /strike -------------------------------------------------------------

    @app_commands.command(
        name="strike",
        description="Fair-value odds for a 'price above $X at time T' bet.",
    )
    @app_commands.describe(
        symbol="Ticker, e.g. BTC",
        strike="The strike price, e.g. 62800",
        minutes="Minutes until the market resolves, e.g. 60",
        market_pct="Optional: the market's quoted YES % (e.g. 42) to compute edge",
    )
    async def strike(
        self,
        interaction: discord.Interaction,
        symbol: str,
        strike: float,
        minutes: float,
        market_pct: float | None = None,
    ):
        await interaction.response.defer()
        if strike <= 0 or minutes <= 0:
            await interaction.followup.send(
                "⚠️ Strike and minutes must be positive.", ephemeral=True
            )
            return
        try:
            spot, closes = await self._load(symbol, config.CRYPTO_INTERVAL)
            vol = indicators.realized_vol(
                closes, _periods_per_year(config.CRYPTO_INTERVAL)
            )
        except (market_data.MarketError, ValueError) as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return

        model_p = probability.prob_above(spot, strike, minutes, vol)
        market_prob = None if market_pct is None else market_pct / 100.0
        # When no market price is given, compare against a coin flip so we still
        # produce a defined recommendation object.
        edge = probability.evaluate_edge(
            model_p,
            market_prob if market_prob is not None else model_p,
            config.CRYPTO_EDGE_THRESHOLD,
        )
        await interaction.followup.send(
            embed=embeds.crypto_strike_embed(
                symbol.strip().upper(), spot, strike, minutes, vol, edge, market_prob
            )
        )

    # -- /cryptoalerts -------------------------------------------------------

    @app_commands.command(
        name="cryptoalerts",
        description="Turn scheduled crypto alerts on/off for this server.",
    )
    @app_commands.describe(state="on or off")
    @app_commands.choices(
        state=[
            app_commands.Choice(name="on", value="on"),
            app_commands.Choice(name="off", value="off"),
        ]
    )
    @app_commands.checks.has_permissions(manage_messages=True)
    async def cryptoalerts(
        self,
        interaction: discord.Interaction,
        state: app_commands.Choice[str],
    ):
        enabled = state.value == "on"
        channel = discord.utils.get(
            interaction.guild.text_channels, name=config.CH_CRYPTO
        )
        if enabled and channel is None:
            await interaction.response.send_message(
                f"⚠️ No #{config.CH_CRYPTO} channel found. Run `/setup` first.",
                ephemeral=True,
            )
            return
        channel_id = channel.id if channel else 0
        database.set_crypto_alerts(interaction.guild_id, channel_id, enabled)
        if enabled:
            watch = ", ".join(config.CRYPTO_WATCH)
            await interaction.response.send_message(
                f"✅ Crypto alerts **on** in {channel.mention}. Watching "
                f"**{watch}** every {config.CRYPTO_ALERT_INTERVAL_MIN} min "
                f"(fires at signal ≥ {config.CRYPTO_ALERT_MIN_SCORE}).",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                "🛑 Crypto alerts **off** for this server.", ephemeral=True
            )

    @cryptoalerts.error
    async def _alerts_error(self, interaction: discord.Interaction, error):
        if isinstance(error, app_commands.MissingPermissions):
            msg = "🚫 Only staff (Manage Messages) can toggle crypto alerts."
        else:
            msg = f"⚠️ Something went wrong: {error}"
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)

    # -- scheduled alert loop ------------------------------------------------

    @tasks.loop(minutes=config.CRYPTO_ALERT_INTERVAL_MIN)
    async def alert_loop(self):
        subs = database.active_crypto_alerts()
        if not subs:
            return
        for symbol in config.CRYPTO_WATCH:
            try:
                closes = await market_data.fetch_closes(
                    self.session, symbol, config.CRYPTO_INTERVAL, config.CRYPTO_LOOKBACK
                )
                sig = signals.build_signal(closes)
            except (market_data.MarketError, ValueError) as exc:
                log.warning("alert fetch failed for %s: %s", symbol, exc)
                continue
            if abs(sig.score) < config.CRYPTO_ALERT_MIN_SCORE:
                continue
            for sub in subs:
                key = (sub["guild_id"], symbol)
                if self._last_alert.get(key) == sig.label:
                    continue  # already alerted at this state; wait for a change
                channel = self.bot.get_channel(sub["channel_id"])
                if channel is None:
                    continue
                try:
                    await channel.send(
                        content="🚨 **Crypto timing alert**",
                        embed=embeds.crypto_signal_embed(
                            symbol, config.CRYPTO_INTERVAL, sig
                        ),
                    )
                    self._last_alert[key] = sig.label
                except discord.DiscordException as exc:
                    log.warning("alert send failed in %s: %s", sub["channel_id"], exc)

    @alert_loop.before_loop
    async def _before_alert_loop(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(Crypto(bot))
