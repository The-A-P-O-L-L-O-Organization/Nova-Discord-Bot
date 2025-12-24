import os
import logging
import asyncio
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv
import aiohttp
import json
import pytz

# Load environment variables
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
if TOKEN is None:
    raise ValueError("DISCORD_TOKEN environment variable is not set")
owner_id_str = os.getenv("OWNER_ID")
if owner_id_str is None:
    raise ValueError("OWNER_ID environment variable is not set")
OWNER_ID = int(owner_id_str)
log_channel_id_str = os.getenv("LOG_CHANNEL_ID")
if log_channel_id_str is None:
    raise ValueError("LOG_CHANNEL_ID environment variable is not set")
LOG_CHANNEL_ID = int(log_channel_id_str)

NAVI_CHANNEL_ID = 1411714477006524538

# Setup logging
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    filename="logs/nova.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("nova_bot")

# Intents and bot setup
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    logger.info(f"{bot.user} has connected to Discord!")
    await bot.tree.sync()
    bot.loop.create_task(daily_navi_task())

async def fetch_navi_word():
    """Fetch a random Na'vi word and its English translation from Reykunyu API."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get("https://reykunyu.lu/api/random?holpxay=1&fnel=n") as response:
                response.raise_for_status()
                data = await response.json()
                if isinstance(data, list) and data:
                    word_data = data[0]
                elif isinstance(data, dict):
                    word_data = data
                else:
                    return None, None
                navi_word = word_data.get("na'vi", "Unknown")
                translations = word_data.get("translations", [])
                if translations and isinstance(translations, list):
                    english_translation = translations[0].get("en", "Unknown translation")
                else:
                    english_translation = "Unknown translation"
                return navi_word, english_translation
    except aiohttp.ClientError as e:
        logger.error(f"Error fetching Na'vi word: {e}")
        return None, None

async def post_daily_navi():
    """Post a random Na'vi word to the designated channel."""
    navi_word, translation = await fetch_navi_word()
    if navi_word and translation:
        channel = bot.get_channel(NAVI_CHANNEL_ID)
        if isinstance(channel, discord.TextChannel):
            embed = discord.Embed(
                title="Daily Na'vi Word",
                description=f"**Na'vi:** {navi_word}\n**English:** {translation}",
                color=discord.Color.blue(),
                timestamp=datetime.now(timezone.utc)
            )
            embed.set_footer(text="From Reykunyu")
            await channel.send(embed=embed)
            logger.info(f"Posted daily Na'vi word: {navi_word} - {translation}")

async def daily_navi_task():
    """Daily task to post a random Na'vi word at noon ET."""
    while True:
        eastern = pytz.timezone('US/Eastern')
        now = datetime.now(eastern)
        noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
        if now >= noon:
            noon += timedelta(days=1)
        seconds_to_noon = (noon - now).total_seconds()
        await asyncio.sleep(seconds_to_noon)
        await post_daily_navi()

# Slash command for embed messages
@app_commands.command(name="nova_embed", description="Nova announces world info as an embed.")
@app_commands.describe(
    channel="Channel to send message",
    title="Title of the embed",
    description="Main message for Nova (supports multi-line with triple quotes)",
    color="Hex color code (e.g. #FF0000)",
    footer="Optional footer text"
)
async def nova_embed(interaction: discord.Interaction, channel: discord.TextChannel, title: str, description: str, color: str = "#3498DB", footer: str = "Nova"):
    # Only owner may use this command
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message("You are not allowed to use this command.", ephemeral=True)
        return

    # Convert hex color
    try:
        embed_color = discord.Color(int(color.replace("#", ""), 16))
    except ValueError:
        embed_color = discord.Color.blue()

    # Create embed
    embed = discord.Embed(
        title=title,
        description=description,
        color=embed_color,
        timestamp=datetime.now(timezone.utc)
    )
    embed.set_footer(text=footer)

    # Send embed to target channel
    await channel.send(embed=embed)  # type: ignore

    # Log to private channel
    log_channel = bot.get_channel(LOG_CHANNEL_ID)
    if isinstance(log_channel, discord.TextChannel):
        await log_channel.send(
            f"Nova sent an embed to {channel.mention}\n**Title:** {title}\n**Description:** {description[:200]}..."
        )

    # Log to file
    logger.info(f"Embed sent to {channel} by {interaction.user} | Title: {title}")

    # Ephemeral confirmation
    await interaction.response.send_message(f"✅ Embed sent to {channel.mention}", ephemeral=True)

@app_commands.command(name="trigger_navi", description="Manually trigger the daily Na'vi word post (owner only).")
async def trigger_navi(interaction: discord.Interaction):
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message("You are not allowed to use this command.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    await post_daily_navi()
    await interaction.followup.send("✅ Daily Na'vi word posted manually.", ephemeral=True)

bot.tree.add_command(nova_embed)
bot.tree.add_command(trigger_navi)

bot.run(TOKEN)