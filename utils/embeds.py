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


def join_embed() -> discord.Embed:
    """Call-to-action embed the concierge uses to steer members to VIP."""
    embed = discord.Embed(
        title=f"💎 Go VIP with {config.BRAND_NAME}",
        description=(
            "Ready to level up? VIP members get:\n"
            "• Premium picks **48 hours early**\n"
            "• Live injury & line-movement updates\n"
            "• Full access to **#vip-only**\n\n"
            f"Tap the button below to join. *{config.TAGLINE}*"
        ),
        color=config.BRAND_COLOR,
    )
    embed.add_field(
        name="📊 Proof first",
        value=f"Every pick is tracked — check #{config.CH_WINS_LOSSES} before you decide.",
        inline=False,
    )
    embed.set_footer(text=f"{config.BRAND_NAME} • 18+ • Please bet responsibly.")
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
