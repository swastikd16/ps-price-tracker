import logging

import requests

from config import BOT_TOKEN, CHAT_ID

logger = logging.getLogger(__name__)


def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text}

    try:
        response = requests.post(url, json=payload, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        logger.exception("Failed to send Telegram message.")
