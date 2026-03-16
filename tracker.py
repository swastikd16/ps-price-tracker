import asyncio
import logging

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from config import BOT_TOKEN, CHECK_INTERVAL_HOURS, validate_runtime_config
from db import add_game, get_games, init_db, remove_game, update_game
from notifier import send_message
from scraper import fetch_price, fetch_title

logger = logging.getLogger(__name__)


def usage(syntax, example):
    return (
        "Incorrect usage\n\n"
        f"Usage:\n{syntax}\n\n"
        f"Example:\n{example}"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "PlayStation Price Tracker\n\n"
        "Type /help to see all commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Help - Commands\n\n"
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
        await update.effective_message.reply_text(f"Added:\n{title}")
    except IndexError:
        await update.effective_message.reply_text(
            usage(
                "/add <ps_store_url>",
                "/add https://store.playstation.com/en-in/product/XXXX",
            )
        )
    except Exception:
        logger.exception("Failed to add game from URL.")
        await update.effective_message.reply_text(
            "Could not add this game right now. Verify the URL and try again."
        )


async def list_games(update: Update, context: ContextTypes.DEFAULT_TYPE):
    games = get_games()

    if not games:
        await update.effective_message.reply_text("No games tracked.")
        return

    msg = "Tracked Games\n\n"

    for g in games:
        game_id, _url, title, tracking, _ap, _aper, lp = g
        status = "ON" if tracking else "OFF"
        price = f"Rs {lp}" if lp is not None else "-"

        msg += (
            f"Game ID: {game_id}\n"
            f"Title: {title}\n"
            f"Price: {price}\n"
            f"Tracking: {status}\n\n"
        )

    await update.effective_message.reply_text(msg)


async def remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        remove_game(game_id)
        await update.effective_message.reply_text(f"Removed game ID {game_id}")
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/remove <game_id>", "/remove 1")
        )


async def set_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        price = float(context.args[1])
        update_game(game_id, alert_price=price)
        await update.effective_message.reply_text(
            f"Price alert set for game ID {game_id} below Rs {price}"
        )
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/set_price <game_id> <price>", "/set_price 1 4999")
        )


async def set_percent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        percent = float(context.args[1])
        update_game(game_id, alert_percent=percent)
        await update.effective_message.reply_text(
            f"Percent alert set for game ID {game_id} at {percent}%"
        )
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/set_percent <game_id> <percent>", "/set_percent 1 20")
        )


async def enable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        update_game(game_id, tracking=1)
        await update.effective_message.reply_text(
            f"Tracking enabled for game ID {game_id}"
        )
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/enable <game_id>", "/enable 1")
        )


async def disable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        update_game(game_id, tracking=0)
        await update.effective_message.reply_text(
            f"Tracking disabled for game ID {game_id}"
        )
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/disable <game_id>", "/disable 1")
        )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    games = get_games()
    await update.effective_message.reply_text(f"Tracking {len(games)} game(s).")


async def price_worker(_app):
    logger.info(
        "Price worker started. Interval: %.2f hour(s).",
        CHECK_INTERVAL_HOURS,
    )

    while True:
        games = get_games()

        for g in games:
            game_id, url, title, tracking, alert_price, alert_percent, last_price = g

            if not tracking:
                continue

            try:
                price = fetch_price(url)
                if price is None:
                    logger.warning(
                        "Price parse failed for game_id=%s title=%s url=%s",
                        game_id,
                        title,
                        url,
                    )
                    continue

                should_send_price_alert = (
                    alert_price is not None
                    and price <= alert_price
                    and (last_price is None or last_price > alert_price)
                )

                if should_send_price_alert:
                    send_message(
                        f"Price alert: {title}\nCurrent: Rs {price}\nTarget: Rs {alert_price}"
                    )

                should_send_percent_alert = False
                drop_percent = None
                if (
                    alert_percent is not None
                    and last_price is not None
                    and last_price > 0
                ):
                    drop_percent = ((last_price - price) / last_price) * 100
                    should_send_percent_alert = drop_percent >= alert_percent

                if should_send_percent_alert:
                    send_message(
                        f"Percent drop alert: {title}\nCurrent: Rs {price}\nDrop: {drop_percent:.1f}%"
                    )

                update_game(game_id, last_price=price)
            except Exception:
                logger.exception(
                    "Price check failed for game_id=%s title=%s",
                    game_id,
                    title,
                )

        await asyncio.sleep(CHECK_INTERVAL_HOURS * 60 * 60)


async def on_startup(app):
    app.create_task(price_worker(app))


def build_application():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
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

    return app


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    validate_runtime_config()
    init_db()

    logger.info("PS Price Tracker bot starting...")
    app = build_application()
    app.run_polling()


if __name__ == "__main__":
    main()
