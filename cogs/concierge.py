"""Concierge — a chat agent that engages interested members and steers them
toward the VIP join link.

It listens for growth intent (someone asking about VIP, pricing, how to join,
or whether the picks are legit), replies conversationally, and always offers a
one-tap button to the configured ``JOIN_LINK``. To stay helpful rather than
spammy it:

* only replies in public channels when there is clear growth intent (or the
  bot is mentioned) — configurable via ``CONCIERGE_PUBLIC_REPLIES``;
* always replies to DMs and mentions;
* enforces a per-user cooldown so it never nudges the same person repeatedly.

It is transparent about being an automated assistant and carries an
18+/bet-responsibly note.
"""

import random
import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import embeds


def _link_view() -> discord.ui.View | None:
    """A view with a single link button to JOIN_LINK, or None if unusable."""
    url = (config.JOIN_LINK or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        return None
    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Button(
            label="Join VIP", style=discord.ButtonStyle.link, url=url, emoji="💎"
        )
    )
    return view


# Topic detection. Each topic has trigger keywords and a few conversational
# replies; the join embed + button carries the actual call to action. Topics
# marked ``growth=True`` are strong enough to trigger a reply in public
# channels; softer ones (like greetings) only fire in DMs or on a mention.
_TOPICS = [
    {
        "name": "pricing",
        "growth": True,
        "keywords": ("price", "pricing", "cost", "how much", "$", "fee", "fees",
                     "worth it", "expensive", "cheap", "promo", "discount", "deal"),
        "replies": [
            "Great question — the current VIP rate and any live promos are on the "
            "join page. Take a peek 👇",
            "Happy to break it down! Pricing (and whatever deal is running right "
            "now) is right here 👇",
        ],
    },
    {
        "name": "benefits",
        "growth": True,
        "keywords": ("what is vip", "what's vip", "whats vip", "vip", "perks",
                     "benefit", "benefits", "premium", "upgrade", "membership",
                     "member", "difference between"),
        "replies": [
            "VIP gets you the premium plays 48h early, live injury/line updates, "
            "and the full #vip-only room. Grab it here 👇",
            "Short version: earlier picks, more of them, and live updates the free "
            "channel doesn't get. Here's the door 👇",
        ],
    },
    {
        "name": "join",
        "growth": True,
        "keywords": ("join", "sign up", "signup", "subscribe", "how do i", "how to",
                     "link", "where do i", "get in", "sign me up", "register"),
        "replies": [
            "Love it. 🔥 One tap and you're in 👇",
            "Let's get you on the board — tap below to join 👇",
        ],
    },
    {
        "name": "trust",
        "growth": True,
        "keywords": ("legit", "scam", "real", "proof", "record", "results",
                     "track record", "trust", "roi", "profit", "does it work",
                     "guarantee"),
        "replies": [
            f"Fair to ask — every pick is tracked publicly in #{config.CH_WINS_LOSSES}, "
            "wins and losses. Check it, then decide 👇",
            "We keep the record fully transparent — see #"
            f"{config.CH_WINS_LOSSES} for the real W-L, then jump in when you're "
            "ready 👇",
        ],
    },
    {
        "name": "greeting",
        "growth": False,
        "keywords": ("hi", "hey", "hello", "sup", "yo", "help", "info",
                     "question", "?"),
        "replies": [
            "Hey! 🤖 I'm the Lentix concierge. I can point you to the free picks or "
            "get you set up with VIP — here's the fast track 👇",
            "👋 Lentix concierge here. Ask me anything about VIP, or jump straight "
            "in below 👇",
        ],
    },
]

# Default reply when intent is unclear but a response is warranted (DM/mention).
_DEFAULT_REPLIES = [
    "I'm the Lentix concierge 🤖 — I can tell you about VIP, our tracked record, "
    "or get you signed up. Here's the quickest way in 👇",
    "Happy to help! Most folks want VIP access or want to see the record first. "
    "Either way, start here 👇",
]

# Keywords across all growth topics — used to decide whether to speak up in a
# public channel at all.
_GROWTH_KEYWORDS = tuple(
    kw for topic in _TOPICS if topic["growth"] for kw in topic["keywords"]
)


class Concierge(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._last_nudge: dict[int, float] = {}  # user_id -> monotonic timestamp

    # -- helpers ------------------------------------------------------------
    def _match_topic(self, text: str) -> dict | None:
        """Return the best-matching topic for ``text`` (lowercased), or None."""
        best, best_score = None, 0
        for topic in _TOPICS:
            score = sum(1 for kw in topic["keywords"] if kw in text)
            if score > best_score:
                best, best_score = topic, score
        return best

    def _on_cooldown(self, user_id: int) -> bool:
        last = self._last_nudge.get(user_id)
        return last is not None and (time.monotonic() - last) < config.CONCIERGE_COOLDOWN

    # -- slash command ------------------------------------------------------
    @app_commands.command(
        name="join", description="Get the link to join Lentix VIP."
    )
    async def join(self, interaction: discord.Interaction):
        view = _link_view()
        await interaction.response.send_message(
            embed=embeds.join_embed(), view=view, ephemeral=True
        )

    # -- conversational listener -------------------------------------------
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        # Never respond to bots (including ourselves) or empty/system messages.
        if message.author.bot or not message.content.strip():
            return
        # Don't step on prefix commands.
        if message.content.startswith(self.bot.command_prefix):
            return

        content = message.content.lower()
        is_dm = message.guild is None
        mentioned = self.bot.user in message.mentions
        topic = self._match_topic(content)
        has_growth_intent = any(kw in content for kw in _GROWTH_KEYWORDS)

        # Decide whether this message warrants a reply.
        if is_dm or mentioned:
            should_reply = True
        elif config.CONCIERGE_PUBLIC_REPLIES and has_growth_intent:
            should_reply = True
        else:
            should_reply = False
        if not should_reply:
            return

        # Respect the per-user cooldown so we stay helpful, not spammy.
        if self._on_cooldown(message.author.id):
            return

        if topic is not None:
            reply = random.choice(topic["replies"])
        else:
            reply = random.choice(_DEFAULT_REPLIES)

        self._last_nudge[message.author.id] = time.monotonic()
        try:
            await message.reply(
                reply,
                embed=embeds.join_embed(),
                view=_link_view(),
                mention_author=False,
            )
        except discord.HTTPException:
            # Missing permissions in this channel, etc. — fail quietly.
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Concierge(bot))
