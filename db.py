from typing import Any

from sqlalchemy import Float, Integer, Text, create_engine, select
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


def add_game(url: str, title: str) -> None:
    with _session() as session:
        session.add(Game(url=url, title=title, tracking=1))
        session.commit()


def remove_game(game_id: int) -> None:
    with _session() as session:
        game = session.get(Game, game_id)
        if game:
            session.delete(game)
            session.commit()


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
