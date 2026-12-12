from alembic import context
from sqlalchemy import create_engine
from stitchai_api.config import Settings
from stitchai_api.db import Base

cfg = Settings()
with create_engine(cfg.database_url.get_secret_value()).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
