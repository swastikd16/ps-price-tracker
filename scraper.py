import requests
import re
from bs4 import BeautifulSoup
from config import USER_AGENT

def fetch_price(url):
    headers = {"User-Agent": USER_AGENT}
    r = requests.get(url, headers=headers, timeout=15)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    price_tag = soup.select_one('[data-qa*="finalPrice"]')
    if not price_tag:
        return None

    raw = price_tag.text

    # Clean price: remove currency, spaces, junk
    cleaned = raw.replace("\xa0", " ")
    cleaned = re.sub(r"[^\d.]", "", cleaned)
    if not cleaned:
        return None

    return float(cleaned)

def fetch_title(url):
    headers = {"User-Agent": USER_AGENT}
    r = requests.get(url, headers=headers, timeout=15)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    title = soup.find("title")
    return title.text.strip() if title else "Unknown Game"
