import sqlite3

conn = sqlite3.connect("tracker.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT,
    title TEXT,
    tracking INTEGER DEFAULT 1,
    alert_price REAL,
    alert_percent REAL,
    last_price REAL
)
""")
conn.commit()

def add_game(url, title):
    cur.execute(
        "INSERT INTO games (url, title) VALUES (?, ?)",
        (url, title)
    )
    conn.commit()

def remove_game(game_id):
    cur.execute("DELETE FROM games WHERE id=?", (game_id,))
    conn.commit()

def get_games():
    return cur.execute("SELECT * FROM games").fetchall()

def update_game(game_id, **kwargs):
    for k, v in kwargs.items():
        cur.execute(f"UPDATE games SET {k}=? WHERE id=?", (v, game_id))
    conn.commit()
