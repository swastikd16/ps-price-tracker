import argparse
import sqlite3

from sqlalchemy import func, select, text

from db import Game, get_session, init_db


def read_sqlite_rows(sqlite_path):
    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, url, title, tracking, alert_price, alert_percent, last_price
        FROM games
        ORDER BY id
        """
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def migrate(rows):
    with get_session() as session:
        for row in rows:
            game_id, url, title, tracking, alert_price, alert_percent, last_price = row

            existing = session.get(Game, game_id)
            if existing:
                existing.url = url
                existing.title = title
                existing.tracking = tracking
                existing.alert_price = alert_price
                existing.alert_percent = alert_percent
                existing.last_price = last_price
            else:
                session.add(
                    Game(
                        id=game_id,
                        url=url,
                        title=title,
                        tracking=tracking,
                        alert_price=alert_price,
                        alert_percent=alert_percent,
                        last_price=last_price,
                    )
                )

        session.commit()

        if session.bind and session.bind.dialect.name == "postgresql":
            session.execute(
                text(
                    """
                    SELECT setval(
                        pg_get_serial_sequence('games', 'id'),
                        COALESCE((SELECT MAX(id) FROM games), 1),
                        true
                    )
                    """
                )
            )
            session.commit()

        remote_count = session.scalar(select(select_count()))
        sample_rows = session.execute(select(Game).order_by(Game.id).limit(3)).scalars().all()
        remote_sample = [
            (
                row.id,
                row.title,
                row.tracking,
                row.alert_price,
                row.alert_percent,
                row.last_price,
            )
            for row in sample_rows
        ]
    return remote_count, remote_sample


def select_count():
    return func.count(Game.id)


def main():
    parser = argparse.ArgumentParser(
        description="Migrate local SQLite tracker.db rows into Postgres games table."
    )
    parser.add_argument(
        "--sqlite-path",
        default="tracker.db",
        help="Path to local SQLite file (default: tracker.db)",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Postgres DATABASE_URL (defaults to env DATABASE_URL)",
    )
    args = parser.parse_args()

    rows = read_sqlite_rows(args.sqlite_path)
    local_count = len(rows)
    print(f"Found {local_count} row(s) in SQLite source.")

    init_db(args.database_url)
    remote_count, remote_sample = migrate(rows)
    print(f"Remote games table row count after migration: {remote_count}")
    print(f"Local sample (up to 3): {rows[:3]}")
    print(f"Remote sample (up to 3): {remote_sample}")

    if local_count == remote_count:
        print("Migration check passed: row counts match.")
    else:
        print("Migration warning: row counts do not match; inspect records manually.")


if __name__ == "__main__":
    main()
