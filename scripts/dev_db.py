"""Create this project's databases on a PostgreSQL you already run.

    python scripts/dev_db.py

Makes a user called potandplenty and four databases: one for work, two
for tests in two halves, and one for trying backups. Nothing else on
the server is changed, and running it again does no harm.

By default it looks for a development server on port 5441. Set
ADMIN_DATABASE_URL to use another one. The passwords here are for a
server that only this computer can reach.
"""

import os

import psycopg

ADMIN = os.environ.get(
    "ADMIN_DATABASE_URL",
    "postgresql://postgres:dev_super@127.0.0.1:5441/postgres",
)
NAME = "potandplenty"
DATABASES = [f"{NAME}_{x}" for x in ("dev", "test", "two_test", "restore")]


def main():
    """Make the user and the databases, if they are missing."""
    with psycopg.connect(ADMIN, autocommit=True) as db:
        role = "SELECT 1 FROM pg_roles WHERE rolname = %s"
        if not db.execute(role, (NAME,)).fetchone():
            db.execute(f"CREATE ROLE {NAME} LOGIN PASSWORD 'dev_{NAME}'")
        database = "SELECT 1 FROM pg_database WHERE datname = %s"
        for name in DATABASES:
            if not db.execute(database, (name,)).fetchone():
                db.execute(f"CREATE DATABASE {name} OWNER {NAME}")
    print("Ready:", ", ".join(DATABASES))


if __name__ == "__main__":
    main()
