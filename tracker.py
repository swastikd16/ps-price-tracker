from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from config import BOT_TOKEN, CHECK_INTERVAL_HOURS
from db import add_game, get_games, remove_game, update_game
from scraper import fetch_price, fetch_title
from notifier import send_message


# ================= UTIL =================

def usage(syntax, example):
    return (
        "❌ Incorrect usage\n\n"
        f"Usage:\n{syntax}\n\n"
        f"Example:\n{example}"
    )


# ================= COMMANDS =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🎮 PlayStation Price Tracker\n\n"
        "Type /help to see all commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🆘 Help — Commands\n\n"
        "/add <url>\n"
        "Add a PlayStation Store game\n"
        "Example: /add https://store.playstation.com/...\n\n"

        "/list\n"
        "List all tracked games with IDs\n\n"

        "/remove <id>\n"
        "Remove a game\n"
        "Example: /remove 1\n\n"

        "/set_price <id> <price>\n"
        "Alert when price goes below value\n"
        "Example: /set_price 1 4999\n\n"

        "/set_percent <id> <percent>\n"
        "Alert on percentage drop\n"
        "Example: /set_percent 1 20\n\n"

        "/enable <id>\n"
        "Enable tracking for a game\n"
        "Example: /enable 1\n\n"

        "/disable <id>\n"
        "Disable tracking for a game\n"
        "Example: /disable 1\n\n"

        "/status\n"
        "Show number of tracked games"
    )


async def add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        raw = context.args[0]
        url = raw.strip().lstrip("<").rstrip(">")
        title = fetch_title(url)
        add_game(url, title)
        await update.effective_message.reply_text(f"✅ Added:\n{title}")
    except:
        await update.effective_message.reply_text(
            usage(
                "/add <ps_store_url>",
                "/add https://store.playstation.com/en-in/product/XXXX"
            )
        )


async def list_games(update: Update, context: ContextTypes.DEFAULT_TYPE):
    games = get_games()

    if not games:
        await update.effective_message.reply_text("No games tracked.")
        return

    msg = "📋 Tracked Games\n\n"

    for g in games:
        game_id, url, title, tracking, ap, aper, lp = g
        status = "ON" if tracking else "OFF"
        price = f"₹{lp}" if lp else "—"

        msg += (
            f"🆔 Game ID: {game_id}\n"
            f"🎮 {title}\n"
            f"💰 Price: {price}\n"
            f"📡 Tracking: {status}\n\n"
        )

    await update.effective_message.reply_text(msg)


async def remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        remove_game(game_id)
        await update.effective_message.reply_text(f"🗑️ Removed game ID {game_id}")
    except:
        await update.effective_message.reply_text(
            usage("/remove <game_id>", "/remove 1")
        )


async def set_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        price = float(context.args[1])
        update_game(game_id, alert_price=price)
        await update.effective_message.reply_text(
            f"🔔 Price alert set for game ID {game_id} below ₹{price}"
        )
    except:
        await update.effective_message.reply_text(
            usage("/set_price <game_id> <price>", "/set_price 1 4999")
        )


async def set_percent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        percent = float(context.args[1])
        update_game(game_id, alert_percent=percent)
        await update.effective_message.reply_text(
            f"📉 Percent alert set for game ID {game_id} at {percent}%"
        )
    except:
        await update.effective_message.reply_text(
            usage("/set_percent <game_id> <percent>", "/set_percent 1 20")
        )


async def enable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        update_game(game_id, tracking=1)
        await update.effective_message.reply_text(
            f"▶️ Tracking enabled for game ID {game_id}"
        )
    except:
        await update.effective_message.reply_text(
            usage("/enable <game_id>", "/enable 1")
        )


async def disable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        update_game(game_id, tracking=0)
        await update.effective_message.reply_text(
            f"⏸️ Tracking disabled for game ID {game_id}"
        )
    except:
        await update.effective_message.reply_text(
            usage("/disable <game_id>", "/disable 1")
        )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    games = get_games()
    await update.effective_message.reply_text(
        f"Tracking {len(games)} game(s)."
    )


# ================= BACKGROUND WORKER =================
# NOTE: job_queue already handles repetition

import asyncio

async def price_worker(app):
    while True:
        games = get_games()

        for g in games:
            game_id, url, title, tracking, alert_price, alert_percent, last_price = g

            if not tracking:
                continue

            try:
                price = fetch_price(url)
                send_message(f"💰 {title}\n₹{price}")

                if last_price:
                    if alert_price and price <= alert_price:
                        send_message(f"🔥 {title} below ₹{alert_price}")

                    if alert_percent:
                        drop = ((last_price - price) / last_price) * 100
                        if drop >= alert_percent:
                            send_message(f"📉 {title} dropped {drop:.1f}%")

                update_game(game_id, last_price=price)

            except Exception as e:
                send_message(f"❌ {title}: {e}")

        await asyncio.sleep(CHECK_INTERVAL_HOURS * 60 * 60)



# ================= APP SETUP =================

app = ApplicationBuilder().token(BOT_TOKEN).build()

# Start background task AFTER app starts
async def on_startup(app):
    app.create_task(price_worker(app))

app.post_init = on_startup

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("help", help_command))
app.add_handler(CommandHandler("add", add))
app.add_handler(CommandHandler("list", list_games))
app.add_handler(CommandHandler("remove", remove))
app.add_handler(CommandHandler("set_price", set_price))
app.add_handler(CommandHandler("set_percent", set_percent))
app.add_handler(CommandHandler("enable", enable))
app.add_handler(CommandHandler("disable", disable))
app.add_handler(CommandHandler("status", status))

print("🤖 PS Price Tracker Bot running...")
app.run_polling()
