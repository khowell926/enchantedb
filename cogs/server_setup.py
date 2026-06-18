"""`/setup` — build the Lentix server's roles, categories, and channels."""

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import embeds


class ServerSetup(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="setup",
        description="Build the Lentix server structure (roles, categories, channels).",
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def setup(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        created = []

        roles = await self._ensure_roles(guild, created)
        await self._ensure_channels(guild, roles, created)
        await self._seed_intro(guild)

        summary = "\n".join(f"• {item}" for item in created) or "Everything already existed."
        embed = discord.Embed(
            title="✅ Server setup complete",
            description=summary,
            color=config.BRAND_COLOR,
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    async def _ensure_roles(self, guild: discord.Guild, created: list) -> dict:
        roles = {}
        wanted = {
            config.ROLE_ADMIN: discord.Permissions(manage_messages=True, manage_channels=True),
            config.ROLE_VIP: discord.Permissions.none(),
            config.ROLE_MEMBER: discord.Permissions.none(),
        }
        for name, perms in wanted.items():
            role = discord.utils.get(guild.roles, name=name)
            if role is None:
                role = await guild.create_role(name=name, permissions=perms, hoist=True)
                created.append(f"Role: {name}")
            roles[name] = role
        return roles

    async def _ensure_channels(self, guild: discord.Guild, roles: dict, created: list):
        vip_role = roles[config.ROLE_VIP]
        admin_role = roles[config.ROLE_ADMIN]

        for category_name, channels in config.SERVER_STRUCTURE.items():
            category = discord.utils.get(guild.categories, name=category_name)
            if category is None:
                category = await guild.create_category(category_name)
                created.append(f"Category: {category_name}")

            for channel_name, channel_type in channels:
                existing = discord.utils.get(guild.channels, name=channel_name)
                if existing is not None:
                    continue

                overwrites = None
                if channel_name in config.VIP_CHANNELS:
                    overwrites = {
                        guild.default_role: discord.PermissionOverwrite(view_channel=False),
                        vip_role: discord.PermissionOverwrite(view_channel=True),
                        admin_role: discord.PermissionOverwrite(view_channel=True),
                    }

                if channel_type == "voice":
                    await guild.create_voice_channel(
                        channel_name, category=category, overwrites=overwrites or {}
                    )
                else:
                    await guild.create_text_channel(
                        channel_name,
                        category=category,
                        overwrites=overwrites or {},
                        news=(channel_type == "news" and "COMMUNITY" in guild.features),
                    )
                created.append(f"Channel: {channel_name}")

    async def _seed_intro(self, guild: discord.Guild):
        intro = discord.utils.get(guild.text_channels, name=config.CH_INTRO)
        if intro is None:
            return
        # Only seed if the channel is empty so /setup stays idempotent.
        async for _ in intro.history(limit=1):
            return
        await intro.send(embed=embeds.intro_embed())

    @setup.error
    async def setup_error(self, interaction: discord.Interaction, error):
        message = (
            "🚫 You need the **Administrator** permission to run this."
            if isinstance(error, app_commands.MissingPermissions)
            else f"⚠️ Setup failed: {error}"
        )
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ServerSetup(bot))
