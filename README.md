# PlayStation Price Tracker Bot

A production-oriented Telegram bot that tracks PlayStation Store product pages, persists tracking metadata in PostgreSQL, and sends threshold-based price alerts on a fixed polling interval.

## System Overview

This project implements a long-running asynchronous bot worker using `python-telegram-bot` long polling.  
The runtime performs:

1. Command handling for game tracking lifecycle (`/add`, `/list`, `/set_price`, `/set_percent`, etc.).
2. Scheduled scraping of PlayStation Store product pages.
3. Rule evaluation for alert emission.
4. State persistence in PostgreSQL.

### Alert Semantics

The worker sends alerts only when conditions are met:

- Price threshold alert when:
  - `current_price <= alert_price` and
  - previous known price was above threshold (or absent).
- Percentage drop alert when:
  - previous price exists and is positive, and
  - `((last_price - current_price) / last_price) * 100 >= alert_percent`.

No unconditional "every-cycle snapshot" messages are sent.

## Technical Stack

- Runtime: Python 3.12
- Bot framework: `python-telegram-bot==20.7`
- Persistence: PostgreSQL via SQLAlchemy 2.x ORM
- HTTP + scraping: `requests`, `beautifulsoup4`
- Deployment target: Railway (app service + managed Postgres service)

## Repository Layout

- `tracker.py`: Telegram command handlers, background polling worker, app bootstrap.
- `db.py`: SQLAlchemy model and repository-style CRUD accessors.
- `scraper.py`: PlayStation product page title/price extraction.
- `notifier.py`: Telegram Bot API message dispatch wrapper.
- `config.py`: environment-driven runtime config + fail-fast validation.
- `migrate_sqlite_to_postgres.py`: one-time data migration utility from local SQLite.
- `Procfile`: explicit Railpack process command (`web: python tracker.py`).
- `.python-version`: pins Python runtime (`3.12`) for Railway compatibility.

## Data Model

`games` table:

- `id` (PK, autoincrement)
- `url` (TEXT, not null)
- `title` (TEXT, not null)
- `tracking` (INTEGER, default `1`)
- `alert_price` (FLOAT, nullable)
- `alert_percent` (FLOAT, nullable)
- `last_price` (FLOAT, nullable)

## Runtime Configuration

The service is environment-first. Configure via variables (Railway or local shell):

- `BOT_TOKEN` (required): Telegram bot token from BotFather.
- `CHAT_ID` (required): numeric target chat id for outbound notifications.
- `DATABASE_URL` (required): PostgreSQL connection string.
- `CHECK_INTERVAL_HOURS` (optional, default `12`): polling cadence.
- `USER_AGENT` (optional): HTTP user agent for scraping.
- `RAILPACK_PYTHON_VERSION` (recommended on Railway): `3.12`.

Use `.env.example` as a template only. Do not commit real secrets.

## Local Development

```powershell
cd c:\Users\dd482\Desktop\coding\PsPriceTracker
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Set required variables in your shell:

```powershell
$env:BOT_TOKEN="your_bot_token"
$env:CHAT_ID="your_numeric_chat_id"
$env:DATABASE_URL="postgresql://user:password@host:5432/dbname"
$env:CHECK_INTERVAL_HOURS="12"
```

Run:

```powershell
python tracker.py
```

## Telegram Commands

- `/start`
- `/help`
- `/add <playstation_store_url>`
- `/list`
- `/remove <id>`
- `/set_price <id> <price>`
- `/set_percent <id> <percent>`
- `/enable <id>`
- `/disable <id>`
- `/status`
- `/getPrice <id[,id2,...]>`

## Railway Deployment (Production)

### 1. Prepare source

- Ensure `Procfile` exists with: `web: python tracker.py`
- Ensure `.python-version` is `3.12`
- Push code to GitHub

### 2. Create infrastructure

- Create Railway project
- Add Postgres service
- Connect GitHub repo to app service (`ps-price-tracker`)

### 3. Configure app variables (on app service)

Set:

- `BOT_TOKEN`
- `CHAT_ID`
- `CHECK_INTERVAL_HOURS=12`
- `RAILPACK_PYTHON_VERSION=3.12`

Set `DATABASE_URL` as a **Variable Reference** from Postgres service:

- `${{Postgres.DATABASE_URL}}` (service name may vary; use yours exactly)

### 4. One-time data migration (optional but recommended)

If you have legacy local `tracker.db` data:

```powershell
$env:DATABASE_URL="postgresql://..."
python .\migrate_sqlite_to_postgres.py --sqlite-path .\tracker.db
```

The script validates row-count parity and prints source/destination samples.

### 5. Deploy and validate

- Trigger deploy on Railway
- Check runtime logs for:
  - config validation success
  - DB initialization success
  - worker start message

## Operations and Reliability Notes

- Error handling is log-centric in production; scraping exceptions are not spammed to Telegram.
- `pool_pre_ping=True` is enabled in SQLAlchemy engine for stale connection resilience.
- The bot is designed for always-on execution as a single worker process.

## Security Guidelines

- Never commit actual tokens, chat IDs, or full credentials.
- Keep `.env` untracked (already ignored via `.gitignore`).
- Use Railway variables for production secrets.
- If any credential is exposed accidentally, rotate it immediately.

## Troubleshooting

- `No start command was found` on Railway:
  - Ensure `Procfile` is present and committed.
- `Updater ... _polling_cleanup_cb` crash:
  - Runtime mismatch (Python 3.13 with `python-telegram-bot==20.7`).
  - Enforce Python 3.12 via `.python-version` and `RAILPACK_PYTHON_VERSION=3.12`.
- `Missing required environment variable(s)`:
  - Verify `BOT_TOKEN`, `CHAT_ID`, `DATABASE_URL` on app service.
- Database connection failures:
  - Confirm `DATABASE_URL` is referenced from Postgres service and not a placeholder.

## License

No license file is currently defined in this repository.
