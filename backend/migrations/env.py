from logging.config import fileConfig

from alembic import context

from reading_list.database import application_engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

with application_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()
