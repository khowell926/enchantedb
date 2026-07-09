"""Embed builders that render picks in the Lentix "betting slip" style."""

import discord

import config

_RESULT_BADGE = {
    "pending": "🟡 Pending",
    "won": "🟢 Won",
    "lost": "🔴 Lost",
    "push": "⚪ Push",
}
_RESULT_COLOR = {
    "pending": config.BRAND_COLOR,
    "won": config.WIN_COLOR,
    "lost": config.LOSS_COLOR,
    "push": config.PUSH_COLOR,
}


def _footer(embed: discord.Embed) -> None:
    embed.set_footer(text=f"{config.BRAND_NAME} • {config.TAGLINE}")


def pick_embed(
    *,
    pick_id: int,
    kind: str,
    title: str,
    details: str,
    odds: str | None,
    units: float,
    boost: int,
    tier: str,
    result: str = "pending",
) -> discord.Embed:
    """Build the embed for a single pick or a parlay.

    ``details`` for a parlay is a newline-separated list of legs; for a single
    pick it is the matchup / market description.
    """
    header = "🎟️ PARLAY" if kind == "parlay" else "🎯 PICK"
    embed = discord.Embed(
        title=f"{header} — {title}",
        description=details,
        color=_RESULT_COLOR.get(result, config.BRAND_COLOR),
    )
    if boost:
        embed.add_field(name="Profit Boost", value=f"🚀 {boost}%", inline=True)
    if odds:
        embed.add_field(name="Odds", value=odds, inline=True)
    embed.add_field(name="Stake", value=f"{units:g}u", inline=True)
    embed.add_field(name="Status", value=_RESULT_BADGE.get(result, result), inline=True)
    embed.add_field(name="Tier", value=tier.upper(), inline=True)
    embed.add_field(name="Pick ID", value=f"`#{pick_id}`", inline=True)
    _footer(embed)
    return embed


def record_embed(stats: dict) -> discord.Embed:
    graded = stats["wins"] + stats["losses"]
    net = stats["net_units"]
    sign = "+" if net >= 0 else ""
    embed = discord.Embed(
        title=f"📊 {config.BRAND_NAME} — Track Record",
        color=config.WIN_COLOR if net >= 0 else config.LOSS_COLOR,
    )
    embed.add_field(
        name="Record",
        value=f"**{stats['wins']}-{stats['losses']}**"
        + (f"-{stats['pushes']}" if stats["pushes"] else ""),
        inline=True,
    )
    embed.add_field(name="Win Rate", value=f"{stats['win_rate']:.1f}%", inline=True)
    embed.add_field(name="Net Units", value=f"{sign}{net:.2f}u", inline=True)
    if graded == 0:
        embed.description = "No graded picks yet — the board is fresh. 🆕"
    _footer(embed)
    return embed


def intro_embed() -> discord.Embed:
    embed = discord.Embed(
        title=f"Welcome to {config.SERVER_NAME} 🎉",
        description=(
            f"**{config.BRAND_NAME} — {config.TAGLINE}**\n\n"
            "Real bets. Real data. Real wins. Here's how to get started:"
        ),
        color=config.BRAND_COLOR,
    )
    embed.add_field(
        name="🆓 #free-picks",
        value="Daily free plays for everyone.",
        inline=False,
    )
    embed.add_field(
        name="💎 #vip-only",
        value="Premium picks 48 hours early + live injury updates. Ask staff about VIP.",
        inline=False,
    )
    embed.add_field(
        name="📈 #analysis & #wins-losses",
        value="Breakdowns behind every pick and our transparent, tracked record.",
        inline=False,
    )
    embed.add_field(
        name="🙋 #support",
        value="Questions? Drop them here and a Capper will help.",
        inline=False,
    )
    _footer(embed)
    return embed


# --- Crypto timing embeds --------------------------------------------------

_CRYPTO_DISCLAIMER = (
    "Estimates from recent price action — not financial advice. "
    "Crypto is volatile; never stake more than you can lose."
)


def _signal_color(score: float) -> int:
    if score >= 20:
        return config.CRYPTO_UP_COLOR
    if score <= -20:
        return config.CRYPTO_DOWN_COLOR
    return config.CRYPTO_NEUTRAL_COLOR


def _signal_emoji(label: str) -> str:
    return {
        "STRONG BUY": "🟢🟢",
        "BUY": "🟢",
        "NEUTRAL": "⚪",
        "SELL": "🔴",
        "STRONG SELL": "🔴🔴",
    }.get(label, "⚪")


def crypto_signal_embed(symbol: str, interval: str, signal) -> discord.Embed:
    """Render a directional timing signal for a coin."""
    snap = signal.snapshot
    embed = discord.Embed(
        title=f"{_signal_emoji(signal.label)} {symbol} — {signal.label}",
        description="\n".join(f"• {r}" for r in signal.reasons),
        color=_signal_color(signal.score),
    )
    embed.add_field(name="Price", value=f"${snap['price']:,.2f}", inline=True)
    embed.add_field(name="Signal", value=f"{signal.score:+.0f} / 100", inline=True)
    embed.add_field(name="Timeframe", value=interval, inline=True)
    embed.add_field(name="RSI(14)", value=f"{snap['rsi']:.0f}", inline=True)
    embed.add_field(
        name="EMA 9 / 21",
        value=f"${snap['ema_fast']:,.0f} / ${snap['ema_slow']:,.0f}",
        inline=True,
    )
    embed.add_field(
        name="MACD hist", value=f"{snap['macd_hist']:+.2f}", inline=True
    )
    embed.set_footer(text=f"{config.BRAND_NAME} • {_CRYPTO_DISCLAIMER}")
    return embed


def crypto_strike_embed(
    symbol: str,
    spot: float,
    strike: float,
    minutes: float,
    annual_vol: float,
    edge,
    market_prob: float | None,
) -> discord.Embed:
    """Render the fair-value probability for a Kalshi-style strike bet."""
    side_up = strike <= spot
    color = config.CRYPTO_UP_COLOR if edge.recommend == "YES" else (
        config.CRYPTO_DOWN_COLOR if edge.recommend == "NO"
        else config.CRYPTO_NEUTRAL_COLOR
    )
    hrs = minutes / 60
    horizon = f"{minutes:.0f} min" if minutes < 90 else f"{hrs:.1f} h"
    embed = discord.Embed(
        title=f"🎯 {symbol} ≥ ${strike:,.0f} in {horizon}?",
        color=color,
    )
    embed.add_field(name="Spot now", value=f"${spot:,.2f}", inline=True)
    embed.add_field(name="Strike", value=f"${strike:,.0f}", inline=True)
    embed.add_field(
        name="Move needed",
        value=f"{(strike / spot - 1) * 100:+.2f}%",
        inline=True,
    )
    embed.add_field(
        name="Fair chance (YES)",
        value=f"**{edge.model_prob * 100:.0f}%**",
        inline=True,
    )
    if market_prob is not None:
        embed.add_field(
            name="Market says", value=f"{market_prob * 100:.0f}%", inline=True
        )
        embed.add_field(
            name="Edge", value=f"{edge.ev_per_dollar * 100:+.1f}% EV", inline=True
        )
        verdict = {
            "YES": "✅ **Value on YES** (above)",
            "NO": "✅ **Value on NO** (below)",
            "PASS": "🟰 No edge — pass",
        }[edge.recommend]
        embed.add_field(name="Verdict", value=verdict, inline=False)
    embed.add_field(
        name="Annualized volatility",
        value=f"{annual_vol * 100:.0f}%",
        inline=True,
    )
    embed.set_footer(text=f"{config.BRAND_NAME} • {_CRYPTO_DISCLAIMER}")
    return embed
