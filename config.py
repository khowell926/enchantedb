"""Central configuration and branding for the Lentix Premium Betting Group bot.

The server layout below mirrors the live "Lentix Premium Betting Group" Discord:
the channels, categories, and roles defined here are what ``/setup`` builds.
"""

import os

from dotenv import load_dotenv

load_dotenv()

# --- Credentials / runtime -------------------------------------------------
TOKEN = os.getenv("DISCORD_TOKEN", "")
GUILD_ID = int(os.getenv("GUILD_ID")) if os.getenv("GUILD_ID") else None
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/enchantedb.sqlite3")

# --- Branding --------------------------------------------------------------
BRAND_NAME = "Lentix Picks"
SERVER_NAME = "Lentix Premium Betting Group"
TAGLINE = "Know the game. Win the bet."
# Lentix blue/purple gradient — single accent colour for embeds.
BRAND_COLOR = 0x7B68EE
WIN_COLOR = 0x3BA55D
LOSS_COLOR = 0xED4245
PUSH_COLOR = 0xFAA61A

# --- Roles -----------------------------------------------------------------
ROLE_ADMIN = "Capper"        # staff who post & grade picks
ROLE_VIP = "VIP"             # paid members — access to vip-only + early picks
ROLE_MEMBER = "Member"       # everyone who joins

# --- Channels --------------------------------------------------------------
# Channels that should be VIP-gated (hidden from @everyone / Member).
VIP_CHANNELS = {"vip-only"}

# The server structure built by /setup. Order is preserved.
# Each category maps to a list of (channel_name, channel_type) tuples.
SERVER_STRUCTURE = {
    "📌 Picks": [
        ("post-dailyweekly-picks-here", "text"),
        ("free-picks", "text"),
        ("analysis", "text"),
        ("wins-losses", "text"),
        ("announcements", "news"),
        ("support", "text"),
    ],
    "💬 Text Channels": [
        ("general", "text"),
        ("vip-only", "text"),
        ("discord-intro", "text"),
    ],
    "🔊 Voice Channels": [
        ("General", "voice"),
    ],
}

# Channel names the bot posts to programmatically.
CH_FREE_PICKS = "free-picks"
CH_VIP_PICKS = "vip-only"
CH_WINS_LOSSES = "wins-losses"
CH_INTRO = "discord-intro"
CH_ANNOUNCEMENTS = "announcements"

# --- Concierge / growth ----------------------------------------------------
# The call-to-action link the concierge steers interested members toward
# (your VIP signup / checkout / Whop page). Override in .env with JOIN_LINK.
JOIN_LINK = os.getenv("JOIN_LINK", "https://example.com/lentix-vip")
# Minimum seconds before the concierge will nudge the same user again, so it
# stays helpful instead of spammy.
CONCIERGE_COOLDOWN = int(os.getenv("CONCIERGE_COOLDOWN", "180"))
# When True the concierge may reply to growth-intent keywords in public
# channels. When False it only responds to direct mentions and DMs.
CONCIERGE_PUBLIC_REPLIES = os.getenv("CONCIERGE_PUBLIC_REPLIES", "true").lower() != "false"
