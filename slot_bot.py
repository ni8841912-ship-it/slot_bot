#!/usr/bin/env python3
"""
🎰 Telegram Slot Machine Bot
- Inline buttons for spinning
- Daily bonus coins
- Balance tracking (JSON file — swap for DB in production)
Requires: pip install python-telegram-bot
"""

import json
import logging
import random
from datetime import datetime, date
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ── Config ────────────────────────────────────────────────────────────────────
BOT_TOKEN       = "8684733747:AAEt2cwmFcaai629c1T2uaf0hzDT-YMQ5RY"   # From @BotFather
DATA_FILE       = Path("players.json")    # Persistent storage
DAILY_BONUS     = 500                     # Coins per daily claim
START_BALANCE   = 0                       # New players start with 0 (bonus only)
MIN_BET         = 10
MAX_BET         = 500

# ── Slot symbols & weights ─────────────────────────────────────────────────────
SYMBOLS = ["🍒", "🍋", "🍇", "🔔", "⭐", "💎", "7️⃣"]
WEIGHTS = [30,    25,    20,    12,    8,     4,     1]   # Higher = more common

# ── Payouts (multiplier × bet) ────────────────────────────────────────────────
PAYOUTS = {
    "7️⃣": 50,
    "💎": 20,
    "⭐": 10,
    "🔔": 5,
    "🍇": 3,
    "🍋": 2,
    "🍒": 1.5,
}

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# Data helpers
# ══════════════════════════════════════════════════════════════════════════════
def load_data() -> dict:
    if DATA_FILE.exists():
        with open(DATA_FILE) as f:
            return json.load(f)
    return {}


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)


def get_player(data: dict, user_id: int, username: str) -> dict:
    uid = str(user_id)
    if uid not in data:
        data[uid] = {
            "username": username,
            "balance": START_BALANCE,
            "last_bonus": None,
            "total_spins": 0,
            "total_won": 0,
            "total_lost": 0,
        }
    return data[uid]


# ══════════════════════════════════════════════════════════════════════════════
# Slot logic
# ══════════════════════════════════════════════════════════════════════════════
def spin_reels() -> list[str]:
    return random.choices(SYMBOLS, weights=WEIGHTS, k=3)


def calculate_win(reels: list[str], bet: int) -> tuple[int, str]:
    """Returns (winnings, result_label)."""
    s1, s2, s3 = reels
    if s1 == s2 == s3:
        mult = PAYOUTS.get(s1, 1)
        return int(bet * mult), f"JACKPOT! {s1}{s1}{s1}"
    if s1 == s2 or s2 == s3:
        return int(bet * 0.5), "Half match 🎯"
    return 0, "No match 💨"


# ══════════════════════════════════════════════════════════════════════════════
# Main menu keyboard
# ══════════════════════════════════════════════════════════════════════════════
def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎰 Spin  (10)",  callback_data="spin_10"),
            InlineKeyboardButton("🎰 Spin  (50)",  callback_data="spin_50"),
        ],
        [
            InlineKeyboardButton("🎰 Spin (100)", callback_data="spin_100"),
            InlineKeyboardButton("🎰 Spin (500)", callback_data="spin_500"),
        ],
        [
            InlineKeyboardButton("🎁 Daily Bonus",  callback_data="daily"),
            InlineKeyboardButton("💰 Balance",      callback_data="balance"),
        ],
        [
            InlineKeyboardButton("🏆 Leaderboard",  callback_data="leaderboard"),
            InlineKeyboardButton("📖 How to Play",  callback_data="howto"),
        ],
    ])


# ══════════════════════════════════════════════════════════════════════════════
# Handlers
# ══════════════════════════════════════════════════════════════════════════════
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    data = load_data()
    user = update.effective_user
    player = get_player(data, user.id, user.first_name)
    save_data(data)

    await update.message.reply_text(
        f"🎰 *Welcome to Slot Machine Bot!*\n\n"
        f"Hi {user.first_name}! Your balance: *{player['balance']:,} 🪙*\n\n"
        f"Claim your *free daily bonus* of {DAILY_BONUS:,} coins every day!\n"
        f"Then spin and win big! 🤑",
        parse_mode="Markdown",
        reply_markup=main_menu_kb(),
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    data   = load_data()
    user   = update.effective_user
    player = get_player(data, user.id, user.first_name)
    action = query.data

    # ── Daily Bonus ────────────────────────────────────────────────────────
    if action == "daily":
        today = str(date.today())
        if player["last_bonus"] == today:
            next_day = "midnight"
            text = (
                f"⏰ *Already claimed today!*\n\n"
                f"Come back after {next_day} for your next {DAILY_BONUS:,} 🪙 bonus.\n\n"
                f"Balance: *{player['balance']:,} 🪙*"
            )
        else:
            player["balance"]    += DAILY_BONUS
            player["last_bonus"]  = today
            save_data(data)
            text = (
                f"🎁 *Daily Bonus Claimed!*\n\n"
                f"+{DAILY_BONUS:,} 🪙 added to your account!\n\n"
                f"New balance: *{player['balance']:,} 🪙*"
            )
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_kb())

    # ── Balance ────────────────────────────────────────────────────────────
    elif action == "balance":
        win_rate = (
            round(player["total_won"] / player["total_spins"] * 100)
            if player["total_spins"] > 0 else 0
        )
        text = (
            f"💰 *Your Stats*\n\n"
            f"Balance:     *{player['balance']:,} 🪙*\n"
            f"Total spins: *{player['total_spins']}*\n"
            f"Total won:   *{player['total_won']:,} 🪙*\n"
            f"Total lost:  *{player['total_lost']:,} 🪙*\n"
            f"Win rate:    *{win_rate}%*"
        )
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_kb())

    # ── Leaderboard ────────────────────────────────────────────────────────
    elif action == "leaderboard":
        sorted_players = sorted(
            data.values(),
            key=lambda p: p["balance"],
            reverse=True,
        )[:10]
        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        lines = [f"🏆 *Top 10 Players*\n"]
        for i, p in enumerate(sorted_players):
            lines.append(f"{medals[i]} {p['username']} — {p['balance']:,} 🪙")
        await query.edit_message_text(
            "\n".join(lines), parse_mode="Markdown", reply_markup=main_menu_kb()
        )

    # ── How to Play ────────────────────────────────────────────────────────
    elif action == "howto":
        payout_lines = "\n".join(
            [f"  {sym} {sym} {sym} → ×{mult}" for sym, mult in PAYOUTS.items()]
        )
        text = (
            f"📖 *How to Play*\n\n"
            f"1. Claim your *daily bonus* (500 🪙/day)\n"
            f"2. Choose a bet amount and spin!\n"
            f"3. Match 3 symbols to win big!\n\n"
            f"*Payouts (bet multiplier):*\n{payout_lines}\n\n"
            f"2 matching = ×0.5 your bet back\n"
            f"No match = lose your bet 😢"
        )
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_kb())

    # ── Spin ───────────────────────────────────────────────────────────────
    elif action.startswith("spin_"):
        bet = int(action.split("_")[1])

        if player["balance"] < bet:
            await query.edit_message_text(
                f"❌ *Not enough coins!*\n\n"
                f"You need *{bet:,} 🪙* to spin.\n"
                f"Balance: *{player['balance']:,} 🪙*\n\n"
                f"Claim your 🎁 daily bonus first!",
                parse_mode="Markdown",
                reply_markup=main_menu_kb(),
            )
            return

        # Deduct bet & spin
        player["balance"]     -= bet
        player["total_spins"] += 1
        reels = spin_reels()
        winnings, label = calculate_win(reels, bet)

        if winnings > 0:
            player["balance"]   += winnings
            player["total_won"] += winnings
            result_emoji = "🎉"
        else:
            player["total_lost"] += bet
            result_emoji = "😢"

        save_data(data)

        reel_display = " | ".join(reels)
        net = winnings - bet if winnings > 0 else -bet

        text = (
            f"🎰 *Spinning...*\n\n"
            f"┌─────────────────┐\n"
            f"│  {reel_display}  │\n"
            f"└─────────────────┘\n\n"
            f"{result_emoji} *{label}*\n\n"
            f"Bet:      {bet:,} 🪙\n"
            f"Won:      {winnings:,} 🪙\n"
            f"Net:      {'+'if net>=0 else ''}{net:,} 🪙\n\n"
            f"Balance:  *{player['balance']:,} 🪙*"
        )
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_kb())

    save_data(data)


# ══════════════════════════════════════════════════════════════════════════════
# Entry point
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_callback))
    print("🎰 Slot Machine Bot is running... Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()