from alembic import context

from app import models
from app.config import get_settings
from app.db import Base, make_engine

target_metadata = Base.metadata
url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url


def render_item(kind, item, _):
    """Keeps migrations independent of application code."""
    if kind == "type" and isinstance(item, models.UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


if context.is_offline_mode():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with make_engine(url).connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_item=render_item,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()
