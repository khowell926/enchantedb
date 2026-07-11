"""Lentix Premium Betting Group — Discord bot entrypoint.

Run with:  python bot.py
Requires a DISCORD_TOKEN in your environment or .env file.
"""

import asyncio
import logging

import discord
from discord.ext import commands

import config
import database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("lentix")

INITIAL_COGS = (
    "cogs.server_setup",
    "cogs.picks",
    "cogs.welcome",
    "cogs.concierge",
)


class LentixBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True  # required for welcome/role assignment
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        database.init()
        for ext in INITIAL_COGS:
            await self.load_extension(ext)
            log.info("Loaded %s", ext)

        if config.GUILD_ID:
            guild = discord.Object(id=config.GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %d commands to guild %s", len(synced), config.GUILD_ID)
        else:
            synced = await self.tree.sync()
            log.info("Synced %d commands globally", len(synced))

    async def on_ready(self):
        log.info("Logged in as %s (id=%s)", self.user, self.user.id)
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching, name=config.TAGLINE
            )
        )


async def main():
    if not config.TOKEN:
        raise SystemExit(
            "DISCORD_TOKEN is not set. Copy .env.example to .env and add your token."
        )
    bot = LentixBot()
    async with bot:
        await bot.start(config.TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
