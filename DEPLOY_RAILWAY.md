# Railway Deployment Runbook

## 1. Local prep

```powershell
cd c:\Users\dd482\Desktop\coding\PsPriceTracker
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Python runtime note:
- This project pins Python `3.12` via `.python-version` for Railway compatibility with `python-telegram-bot==20.7`.
- If Railway still uses a different runtime, set `RAILPACK_PYTHON_VERSION=3.12` in service variables and redeploy.

## 2. Required environment variables

- `BOT_TOKEN` (Telegram bot token)
- `CHAT_ID` (Telegram chat id to notify)
- `DATABASE_URL` (provided by Railway Postgres)
- `CHECK_INTERVAL_HOURS` (optional, default is `12`)
- `USER_AGENT` (optional)

## 3. Railway setup

```powershell
railway login
railway init
railway add postgresql
```

Set the service env vars in Railway (Dashboard or CLI):
- `BOT_TOKEN`
- `CHAT_ID`
- `CHECK_INTERVAL_HOURS=12`

`DATABASE_URL` should come from the attached Railway Postgres service.

## 4. Migrate local SQLite data to Railway Postgres (one time)

```powershell
$env:DATABASE_URL="your-railway-postgres-url"
python .\migrate_sqlite_to_postgres.py --sqlite-path .\tracker.db
```

The script prints source/destination row counts and sample records for parity checking.

## 5. Deploy bot service

```powershell
railway up
```

This repo includes a `Procfile` with:

```text
web: python tracker.py
```

If needed, you can still override the start command in Railway service settings.

## 6. Verify

```powershell
railway logs
```

Confirm:
- app starts successfully
- background worker starts
- 12-hour checks run on schedule
- Telegram alerts are sent on real threshold/drop events
