"""Runs migrations against DATABASE_URL (or the URL a test passes in)."""

from logging.config import fileConfig

from sqlalchemy import create_engine

from alembic import context
from app.access import models as _access_models  # noqa: F401  (registers the tables)
from app.auth import models as _auth_models  # noqa: F401
from app.buildings import models as _building_models  # noqa: F401
from app.cash import models as _cash_models  # noqa: F401
from app.chat import models as _chat_models  # noqa: F401
from app.community import models as _community_models  # noqa: F401
from app.config import get_settings
from app.db import Base
from app.finance import models as _finance_models  # noqa: F401
from app.images import models as _image_models  # noqa: F401
from app.library import models as _library_models  # noqa: F401
from app.meetings import models as _meeting_models  # noqa: F401
from app.notifications import models as _notification_models  # noqa: F401
from app.profile import models as _profile_models  # noqa: F401
from app.providers import models as _providers_models  # noqa: F401
from app.push import models as _push_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_online() -> None:
    url = config.attributes.get("database_url") or get_settings().database_url
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()
