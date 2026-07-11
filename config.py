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
    "📈 Crypto": [
        ("crypto-signals", "text"),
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
CH_CRYPTO = "crypto-signals"

# --- Crypto timing engine --------------------------------------------------
CRYPTO_UP_COLOR = 0x3BA55D       # green — bullish / BUY / above strike
CRYPTO_DOWN_COLOR = 0xED4245     # red — bearish / SELL / below strike
CRYPTO_NEUTRAL_COLOR = 0x747F8D  # grey — no clear edge

# Default coins watched by the scheduled alert loop.
CRYPTO_WATCH = [s.strip().upper() for s in
                os.getenv("CRYPTO_WATCH", "BTC,ETH,SOL").split(",") if s.strip()]
# How often the alert loop checks the tape (minutes).
CRYPTO_ALERT_INTERVAL_MIN = int(os.getenv("CRYPTO_ALERT_INTERVAL_MIN", "15"))
# Only alert when |signal score| clears this (0-100).
CRYPTO_ALERT_MIN_SCORE = int(os.getenv("CRYPTO_ALERT_MIN_SCORE", "45"))
# Candle interval + lookback used for indicators/volatility.
CRYPTO_INTERVAL = os.getenv("CRYPTO_INTERVAL", "1h")
CRYPTO_LOOKBACK = int(os.getenv("CRYPTO_LOOKBACK", "150"))
# Minimum modelled edge (per $1) before a strike bet is flagged as value.
CRYPTO_EDGE_THRESHOLD = float(os.getenv("CRYPTO_EDGE_THRESHOLD", "0.05"))
