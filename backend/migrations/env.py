from alembic import context
from app.database.base import Base
import app.models  # Register mapped tables for Alembic
from app.database.session import get_engine
from app.core.config import get_settings

target_metadata = Base.metadata


def run_migrations_offline():
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    def migrate(connection):
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()

    supplied = context.config.attributes.get("connection")
    if supplied is not None:
        migrate(supplied)
    else:
        with get_engine().connect() as connection:
            migrate(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
