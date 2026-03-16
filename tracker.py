import asyncio
import logging

from telegram import BotCommand, Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from config import BOT_TOKEN, CHECK_INTERVAL_HOURS, validate_runtime_config
from db import add_game, get_game, get_games, init_db, remove_game, update_game
from notifier import send_message
from scraper import fetch_price, fetch_title

logger = logging.getLogger(__name__)


def usage(syntax, example):
    return (
        "❌ Incorrect usage\n\n"
        f"Usage:\n{syntax}\n\n"
        f"Example:\n{example}"
    )


def format_rupees(price: float | None) -> str:
    if price is None:
        return "Unavailable"
    if float(price).is_integer():
        return f"Rs {int(price)}"
    return f"Rs {price:.2f}"


def resolve_price_for_display(game_row):
    game_id, url, title, _tracking, _alert_price, _alert_percent, last_price = game_row

    if last_price is not None:
        return last_price

    try:
        current_price = fetch_price(url)
        if current_price is not None:
            update_game(game_id, last_price=current_price)
        return current_price
    except Exception:
        logger.exception(
            "Failed live price resolution for game_id=%s title=%s",
            game_id,
            title,
        )
        return None


def render_list_line(game_row, resolved_price):
    game_id, _url, title, tracking, _alert_price, _alert_percent, _last_price = game_row
    status = "ON" if tracking else "OFF"
    status_emoji = "🟢" if tracking else "⚪"

    return (
        f"🆔 Game ID: {game_id}\n"
        f"🎮 Title: {title}\n"
        f"💰 Price: {format_rupees(resolved_price)}\n"
        f"{status_emoji} Tracking: {status}"
    )


def parse_comma_separated_ids(raw_value: str):
    tokens = [token.strip() for token in raw_value.split(",") if token.strip()]
    ids = []
    invalid_tokens = []
    seen = set()

    for token in tokens:
        try:
            game_id = int(token)
            if game_id <= 0:
                invalid_tokens.append(token)
                continue
            if game_id not in seen:
                seen.add(game_id)
                ids.append(game_id)
        except ValueError:
            invalid_tokens.append(token)

    return ids, invalid_tokens


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🎮 PlayStation Price Tracker\n\n"
        "Use /help to see all commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🆘 Commands\n\n"
        "/add <url>\n"
        "Add a PlayStation Store game\n"
        "Example: /add https://store.playstation.com/...\n\n"
        "/list\n"
        "List all tracked games with IDs and current tracked prices\n\n"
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
        "Show total tracked games and each game's tracked price\n\n"
        "/getPrice <id[,id2,...]>\n"
        "Fetch live price for one or more game IDs\n"
        "Example: /getPrice 1,2,5"
    )


async def add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        raw = context.args[0]
        url = raw.strip().lstrip("<").rstrip(">")
        title = fetch_title(url)
        game_id = add_game(url, title)
        await update.effective_message.reply_text(
            f"✅ Added game\n🆔 Game ID: {game_id}\n🎮 {title}"
        )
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
            "⚠️ Could not add this game right now. Verify the URL and try again."
        )


async def list_games(update: Update, context: ContextTypes.DEFAULT_TYPE):
    games = get_games()

    if not games:
        await update.effective_message.reply_text("📭 No games tracked.")
        return

    blocks = ["📋 Tracked Games"]
    for game_row in games:
        resolved_price = resolve_price_for_display(game_row)
        blocks.append(render_list_line(game_row, resolved_price))

    await update.effective_message.reply_text("\n\n".join(blocks))


async def remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/remove <game_id>", "/remove 1")
        )
        return

    removed = remove_game(game_id)
    if not removed:
        await update.effective_message.reply_text(f"⚠️ Game ID {game_id} not found.")
        return

    removed_id, removed_title = removed
    await update.effective_message.reply_text(
        f"🗑️ Removed game ID {removed_id} - {removed_title}"
    )


async def set_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        price = float(context.args[1])
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/set_price <game_id> <price>", "/set_price 1 4999")
        )
        return

    game = get_game(game_id)
    if not game:
        await update.effective_message.reply_text(f"⚠️ Game ID {game_id} not found.")
        return

    update_game(game_id, alert_price=price)
    await update.effective_message.reply_text(
        f"🔔 Price alert set for game ID {game_id} below {format_rupees(price)}"
    )


async def set_percent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
        percent = float(context.args[1])
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/set_percent <game_id> <percent>", "/set_percent 1 20")
        )
        return

    game = get_game(game_id)
    if not game:
        await update.effective_message.reply_text(f"⚠️ Game ID {game_id} not found.")
        return

    update_game(game_id, alert_percent=percent)
    await update.effective_message.reply_text(
        f"📉 Percent alert set for game ID {game_id} at {percent}%"
    )


async def enable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/enable <game_id>", "/enable 1")
        )
        return

    game = get_game(game_id)
    if not game:
        await update.effective_message.reply_text(f"⚠️ Game ID {game_id} not found.")
        return

    update_game(game_id, tracking=1)
    await update.effective_message.reply_text(
        f"▶️ Tracking enabled for game ID {game_id}"
    )


async def disable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        game_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.effective_message.reply_text(
            usage("/disable <game_id>", "/disable 1")
        )
        return

    game = get_game(game_id)
    if not game:
        await update.effective_message.reply_text(f"⚠️ Game ID {game_id} not found.")
        return

    update_game(game_id, tracking=0)
    await update.effective_message.reply_text(
        f"⏸️ Tracking disabled for game ID {game_id}"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    games = get_games()
    if not games:
        await update.effective_message.reply_text("📊 Tracking 0 game(s).")
        return

    lines = [f"📊 Tracking {len(games)} game(s).", ""]
    for game_row in games:
        game_id, _url, title, _tracking, _ap, _aper, _lp = game_row
        resolved_price = resolve_price_for_display(game_row)
        lines.append(
            f"🎮 {title}\n🆔 ID {game_id}\n💰 Tracked Price: {format_rupees(resolved_price)}"
        )
        lines.append("")

    await update.effective_message.reply_text("\n".join(lines).strip())


async def get_price_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text(
            usage("/getPrice <id[,id2,...]>", "/getPrice 1,2,5")
        )
        return

    raw_ids = " ".join(context.args)
    parsed_ids, invalid_tokens = parse_comma_separated_ids(raw_ids)
    if not parsed_ids and invalid_tokens:
        await update.effective_message.reply_text(
            f"⚠️ Invalid IDs: {', '.join(invalid_tokens)}"
        )
        return

    result_lines = []
    missing_ids = []
    unavailable = []

    for game_id in parsed_ids:
        game_row = get_game(game_id)
        if not game_row:
            missing_ids.append(str(game_id))
            continue

        _, url, title, _tracking, _ap, _aper, _lp = game_row
        try:
            live_price = fetch_price(url)
            if live_price is None:
                unavailable.append(f"{game_id} ({title})")
                continue
            update_game(game_id, last_price=live_price)
            result_lines.append(
                f"🆔 {game_id} - 🎮 {title}\n💰 {format_rupees(live_price)}"
            )
        except Exception:
            logger.exception("Live price fetch failed for game_id=%s title=%s", game_id, title)
            unavailable.append(f"{game_id} ({title})")

    sections = []
    if result_lines:
        sections.append("💵 Live Prices\n\n" + "\n\n".join(result_lines))
    if missing_ids:
        sections.append(f"⚠️ Not found IDs: {', '.join(missing_ids)}")
    if invalid_tokens:
        sections.append(f"⚠️ Invalid IDs: {', '.join(invalid_tokens)}")
    if unavailable:
        sections.append(f"⚠️ Price unavailable: {', '.join(unavailable)}")

    if not sections:
        sections.append("⚠️ No valid game IDs were provided.")

    await update.effective_message.reply_text("\n\n".join(sections))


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
                        f"🔥 Price alert: {title}\n💰 Current: {format_rupees(price)}\n🎯 Target: {format_rupees(alert_price)}"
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
                        f"📉 Percent drop alert: {title}\n💰 Current: {format_rupees(price)}\n📊 Drop: {drop_percent:.1f}%"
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
    try:
        await app.bot.set_my_commands(
            [
                BotCommand("start", "🚀 Start the bot and get instructions"),
                BotCommand("help", "📖 Show help and command usage"),
                BotCommand("add", "➕ Add a PlayStation Store game URL to track"),
                BotCommand("list", "📋 Show all tracked games"),
                BotCommand("remove", "❌ Remove a tracked game by ID"),
                BotCommand("set_price", "💰 Set a target price alert for a game"),
                BotCommand("set_percent", "📉 Set a percentage drop alert"),
                BotCommand("enable", "▶️ Enable tracking for a game"),
                BotCommand("disable", "⏸ Disable tracking for a game"),
                BotCommand("status", "📊 Show bot and tracking status"),
                BotCommand("getprice", "🔍 Get latest price for tracked games"),
            ]
        )
    except Exception:
        logger.exception("Failed to register Telegram bot commands.")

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
    app.add_handler(CommandHandler("getPrice", get_price_command))
    app.add_handler(CommandHandler("getprice", get_price_command))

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
