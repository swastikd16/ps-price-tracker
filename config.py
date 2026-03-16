import os

BOT_TOKEN = os.environ.get("BOT_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
DATABASE_URL = os.environ.get("DATABASE_URL")

CHECK_INTERVAL_HOURS = float(os.environ.get("CHECK_INTERVAL_HOURS", "12"))
USER_AGENT = os.environ.get(
    "USER_AGENT", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
)


def validate_runtime_config():
    missing = []

    if not BOT_TOKEN:
        missing.append("BOT_TOKEN")
    if not CHAT_ID:
        missing.append("CHAT_ID")
    if not DATABASE_URL:
        missing.append("DATABASE_URL")

    if missing:
        keys = ", ".join(missing)
        raise RuntimeError(f"Missing required environment variable(s): {keys}")

    try:
        int(CHAT_ID)
    except (TypeError, ValueError):
        raise RuntimeError("CHAT_ID must be a numeric Telegram chat id.")

    if CHECK_INTERVAL_HOURS <= 0:
        raise RuntimeError("CHECK_INTERVAL_HOURS must be greater than 0.")
