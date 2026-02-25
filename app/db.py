from __future__ import annotations

import time

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def _database_url() -> URL:
    return URL.create(
        drivername="mysql+pymysql",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


engine = create_engine(
    _database_url(),
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def wait_for_database() -> None:
    last_error: Exception | None = None
    for _ in range(settings.db_connect_retries):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except Exception as exc:  # pragma: no cover - startup retry path
            last_error = exc
            time.sleep(settings.db_connect_retry_delay_seconds)
    raise RuntimeError("Database is not reachable after retries") from last_error


def create_tables() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

