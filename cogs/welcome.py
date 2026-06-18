"""Greet new members and auto-assign the Member role."""

import discord
from discord.ext import commands

import config


class Welcome(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        # Auto-assign the base Member role if it exists.
        role = discord.utils.get(member.guild.roles, name=config.ROLE_MEMBER)
        if role is not None:
            try:
                await member.add_roles(role, reason="Auto-assign on join")
            except discord.Forbidden:
                pass

        intro = discord.utils.get(member.guild.text_channels, name=config.CH_INTRO)
        if intro is not None:
            await intro.send(
                f"👋 Welcome {member.mention} to **{config.SERVER_NAME}**! "
                f"Check out #{config.CH_FREE_PICKS} and our tracked record in "
                f"#{config.CH_WINS_LOSSES}. {config.TAGLINE}"
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(Welcome(bot))
