from typing import Any

from sqlalchemy import Float, Integer, Text, create_engine, select, text
from sqlalchemy.orm import Mapped, Session, declarative_base, mapped_column, sessionmaker

from config import DATABASE_URL

Base = declarative_base()


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    tracking: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    alert_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    alert_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)


_engine = None
_SessionFactory = None


def init_db(database_url: str | None = None) -> None:
    global _engine, _SessionFactory

    db_url = database_url or DATABASE_URL
    if not db_url:
        raise RuntimeError("DATABASE_URL is required to initialize the database.")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)

    connect_args: dict[str, Any] = {}
    if db_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    _engine = create_engine(db_url, pool_pre_ping=True, connect_args=connect_args)
    _SessionFactory = sessionmaker(bind=_engine, expire_on_commit=False)
    Base.metadata.create_all(_engine)


def _session() -> Session:
    if _SessionFactory is None:
        init_db()
    return _SessionFactory()


def get_session() -> Session:
    return _session()


def _next_available_id(session: Session) -> int:
    ids = session.execute(select(Game.id).order_by(Game.id)).scalars().all()
    candidate = 1
    for game_id in ids:
        if game_id == candidate:
            candidate += 1
        elif game_id > candidate:
            break
    return candidate


def _sync_postgres_sequence(session: Session) -> None:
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


def add_game(url: str, title: str) -> int:
    with _session() as session:
        next_id = _next_available_id(session)
        session.add(Game(id=next_id, url=url, title=title, tracking=1))
        session.commit()
        _sync_postgres_sequence(session)
        return next_id


def remove_game(game_id: int) -> tuple[int, str] | None:
    with _session() as session:
        game = session.get(Game, game_id)
        if not game:
            return None
        removed = (game.id, game.title)
        session.delete(game)
        session.commit()
        return removed


def get_game(game_id: int) -> tuple[int, str, str, int, float | None, float | None, float | None] | None:
    with _session() as session:
        row = session.get(Game, game_id)
        if not row:
            return None
        return (
            row.id,
            row.url,
            row.title,
            row.tracking,
            row.alert_price,
            row.alert_percent,
            row.last_price,
        )


def get_games() -> list[tuple[int, str, str, int, float | None, float | None, float | None]]:
    with _session() as session:
        rows = session.execute(select(Game).order_by(Game.id)).scalars().all()
        return [
            (
                row.id,
                row.url,
                row.title,
                row.tracking,
                row.alert_price,
                row.alert_percent,
                row.last_price,
            )
            for row in rows
        ]


def update_game(game_id: int, **kwargs) -> None:
    allowed_fields = {
        "url",
        "title",
        "tracking",
        "alert_price",
        "alert_percent",
        "last_price",
    }

    with _session() as session:
        game = session.get(Game, game_id)
        if not game:
            return

        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(game, key, value)

        session.commit()
