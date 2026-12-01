import os
from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool

from alembic import context

load_dotenv()
# POSTGRES_USER is what the transformer service itself is configured with
USER = os.environ.get('POSTGRES_ADMIN') or os.environ.get('POSTGRES_USER')
pg_user = USER if USER else 'postgres'

PW = os.environ.get('POSTGRES_PASSWORD')
pg_pass = PW if PW else 'test'

ADRESS = os.environ.get('POSTGRES_ADDRESS')
pg_adress = ADRESS if ADRESS else '127.0.0.1'

PORT = os.environ.get('POSTGRES_PORT')
pg_port = PORT if PORT else 5432

DATABASE = os.environ.get('POSTGRES_DB')
pg_db = DATABASE if DATABASE else 'testdatasetdb'

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# set the config if the caller hasn't explicitly set it yet (e.g. in tests)
if not config.get_main_option('sqlalchemy.url'):
    config.set_main_option(
        'sqlalchemy.url',
        f'postgresql+psycopg://{pg_user}:{pg_pass}@{pg_adress}:{pg_port}/{pg_db}',
    )


# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = None

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option('sqlalchemy.url')
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={'paramstyle': 'named'},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix='sqlalchemy.',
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
