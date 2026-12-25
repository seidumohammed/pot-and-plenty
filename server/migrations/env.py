"""Runs database changes against DATABASE_URL."""

import os

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine

from app.db import driver_url
from app.models import Base

load_dotenv()

engine = create_engine(driver_url(os.environ["DATABASE_URL"]))
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
