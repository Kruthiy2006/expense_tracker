from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import settings

def create_database_engine(url: URL) -> Engine:
    database_engine = create_engine(url)
    if url.get_backend_name() == "sqlite":
        event.listen(database_engine, "connect", _enable_sqlite_foreign_keys)
    return database_engine


def _enable_sqlite_foreign_keys(connection, _connection_record) -> None:
    # Python 3.12+ can open a transaction automatically. The PRAGMA must run outside it.
    autocommit = getattr(connection, "autocommit", None)
    if autocommit is not None:
        connection.autocommit = True
    try:
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()
    finally:
        if autocommit is not None:
            connection.autocommit = autocommit


engine = create_database_engine(settings.sqlalchemy_url)
SessionLocal = sessionmaker(bind=engine)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
