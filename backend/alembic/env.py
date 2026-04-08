"""Alembic environment configuration.

Reads the sync database URL from ``app.config.Settings`` and imports all
SQLAlchemy models so that ``--autogenerate`` can diff them against the
live schema.
"""
import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# ── Configuration ────────────────────────────────────────────────────
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override sqlalchemy.url from the environment / Settings if available.
# This lets docker-compose and CI inject the URL without editing alembic.ini.
db_url = os.environ.get("DATABASE_URL_SYNC")
if not db_url:
    from app.config import get_settings
    db_url = get_settings().database_url_sync
# Escape percent signs for ConfigParser interpolation safety.
config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

# ── Target metadata ─────────────────────────────────────────────────
# Import all models so they register with Base.metadata.
import app.models  # noqa: F401
from app.database import Base

target_metadata = Base.metadata


# ── Offline mode (SQL script output) ────────────────────────────────
def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


# ── Online mode (direct DB connection) ──────────────────────────────
def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
