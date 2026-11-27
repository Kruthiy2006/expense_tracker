from alembic import context

from app.config.database import engine
from app.models import Base

target_metadata = Base.metadata


def run_online_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        url=engine.url,
        target_metadata=target_metadata,
        literal_binds=True,
    )

    if engine.dialect.name == "sqlite":
        context.execute("PRAGMA foreign_keys=ON")

    with context.begin_transaction():
        context.run_migrations()
else:
    supplied_connection = context.config.attributes.get("connection")
    if supplied_connection is None:
        with engine.connect() as connection:
            run_online_migrations(connection)
    else:
        run_online_migrations(supplied_connection)
