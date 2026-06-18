"""Pick, parlay, grading, and record commands."""

import discord
from discord import app_commands
from discord.ext import commands

import config
import database
from utils import embeds


def _target_channel(guild: discord.Guild, tier: str) -> discord.TextChannel | None:
    name = config.CH_VIP_PICKS if tier == "vip" else config.CH_FREE_PICKS
    return discord.utils.get(guild.text_channels, name=name)


class Picks(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    tier_choices = [
        app_commands.Choice(name="Free", value="free"),
        app_commands.Choice(name="VIP", value="vip"),
    ]

    @app_commands.command(name="pick", description="Post a single betting pick.")
    @app_commands.describe(
        matchup="e.g. DET Tigers @ HOU Astros",
        selection="e.g. DET Tigers Live Moneyline",
        odds="American odds, e.g. +150 or -110",
        units="Stake in units (default 1)",
        tier="Free or VIP channel",
        boost="Profit boost % (optional)",
    )
    @app_commands.choices(tier=tier_choices)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def pick(
        self,
        interaction: discord.Interaction,
        matchup: str,
        selection: str,
        odds: str,
        units: float = 1.0,
        tier: app_commands.Choice[str] = None,
        boost: int = 0,
    ):
        tier_value = tier.value if tier else "free"
        details = f"**{selection}**\n{matchup}"
        pick_id = database.add_pick(
            guild_id=interaction.guild_id,
            author_id=interaction.user.id,
            kind="single",
            title=selection,
            details=details,
            odds=odds,
            units=units,
            boost=boost,
            tier=tier_value,
        )
        await self._publish(interaction, pick_id, "single", selection, details,
                            odds, units, boost, tier_value)

    @app_commands.command(name="parlay", description="Post a parlay (legs separated by ;).")
    @app_commands.describe(
        title="A short name for the parlay, e.g. '3-Leg MLB Special'",
        legs="Legs separated by ';' e.g. 'Over 3.5 K — Lauer; DET ML; Over 2.5 STL'",
        odds="Total American odds, e.g. +250",
        units="Stake in units (default 1)",
        tier="Free or VIP channel",
        boost="Profit boost % (optional)",
    )
    @app_commands.choices(tier=tier_choices)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def parlay(
        self,
        interaction: discord.Interaction,
        title: str,
        legs: str,
        odds: str,
        units: float = 1.0,
        tier: app_commands.Choice[str] = None,
        boost: int = 0,
    ):
        tier_value = tier.value if tier else "free"
        leg_list = [leg.strip() for leg in legs.split(";") if leg.strip()]
        details = "\n".join(f"✅ {leg}" for leg in leg_list)
        pick_id = database.add_pick(
            guild_id=interaction.guild_id,
            author_id=interaction.user.id,
            kind="parlay",
            title=f"{title} ({len(leg_list)} Picks)",
            details=details,
            odds=odds,
            units=units,
            boost=boost,
            tier=tier_value,
        )
        await self._publish(interaction, pick_id, "parlay",
                            f"{title} ({len(leg_list)} Picks)", details,
                            odds, units, boost, tier_value)

    async def _publish(self, interaction, pick_id, kind, title, details,
                       odds, units, boost, tier_value):
        channel = _target_channel(interaction.guild, tier_value)
        if channel is None:
            await interaction.response.send_message(
                f"⚠️ Couldn't find the target channel. Run `/setup` first.",
                ephemeral=True,
            )
            return

        embed = embeds.pick_embed(
            pick_id=pick_id, kind=kind, title=title, details=details,
            odds=odds, units=units, boost=boost, tier=tier_value,
        )
        message = await channel.send(embed=embed)
        database.set_message(pick_id, message.id, channel.id)
        await interaction.response.send_message(
            f"✅ Posted to {channel.mention} as pick `#{pick_id}`.", ephemeral=True
        )

    @app_commands.command(name="grade", description="Grade a pick won/lost/push.")
    @app_commands.describe(pick_id="The pick ID shown on the slip", result="Outcome")
    @app_commands.choices(
        result=[
            app_commands.Choice(name="Won", value="won"),
            app_commands.Choice(name="Lost", value="lost"),
            app_commands.Choice(name="Push", value="push"),
        ]
    )
    @app_commands.checks.has_permissions(manage_messages=True)
    async def grade(
        self,
        interaction: discord.Interaction,
        pick_id: int,
        result: app_commands.Choice[str],
    ):
        row = database.get_pick(pick_id)
        if row is None or row["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                f"⚠️ No pick `#{pick_id}` in this server.", ephemeral=True
            )
            return

        database.grade_pick(pick_id, result.value)
        await interaction.response.defer(ephemeral=True, thinking=True)

        # Update the original slip in place.
        await self._refresh_message(interaction.guild, row, result.value)
        # Announce in #wins-losses.
        await self._post_result(interaction.guild, row, result.value)

        await interaction.followup.send(
            f"✅ Pick `#{pick_id}` graded **{result.name}**.", ephemeral=True
        )

    async def _refresh_message(self, guild, row, result):
        if not row["channel_id"] or not row["message_id"]:
            return
        channel = guild.get_channel(row["channel_id"])
        if channel is None:
            return
        try:
            message = await channel.fetch_message(row["message_id"])
        except discord.NotFound:
            return
        embed = embeds.pick_embed(
            pick_id=row["id"], kind=row["kind"], title=row["title"],
            details=row["details"], odds=row["odds"], units=row["units"],
            boost=row["boost"], tier=row["tier"], result=result,
        )
        await message.edit(embed=embed)

    async def _post_result(self, guild, row, result):
        channel = discord.utils.get(guild.text_channels, name=config.CH_WINS_LOSSES)
        if channel is None:
            return
        badge = {"won": "🟢 WON", "lost": "🔴 LOST", "push": "⚪ PUSH"}[result]
        await channel.send(
            f"{badge} — **{row['title']}** ({row['odds']}, {row['units']:g}u) "
            f"`#{row['id']}`"
        )

    @app_commands.command(name="record", description="Show the running W/L record.")
    async def record(self, interaction: discord.Interaction):
        stats = database.record(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.record_embed(stats))

    @pick.error
    @parlay.error
    @grade.error
    async def perm_error(self, interaction: discord.Interaction, error):
        if isinstance(error, app_commands.MissingPermissions):
            msg = "🚫 Only staff (Manage Messages) can post or grade picks."
        else:
            msg = f"⚠️ Something went wrong: {error}"
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Picks(bot))
