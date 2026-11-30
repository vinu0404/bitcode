import psycopg
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import Base
from app.models import *  # noqa: F401,F403; registers every model on Base.metadata

TEST_DB = "bitcode_test"

# The migration seeds these; the test database is built from the models, so the
# same four built-in filters are inserted here.
BUILTIN_FILTERS = [
    ("difficulty", "Difficulty", "gauge", "single", True, "difficulty",
     [("easy", "Easy", "signal-low"), ("medium", "Medium", "signal-medium"), ("hard", "Hard", "signal-high")]),
    ("kind", "Type", "cpu", "single", True, "kind", [("combinational", "Combinational", "workflow"), ("sequential", "Sequential", "repeat")]),
    ("language", "Language", "code-xml", "single", True, "language", [("sv", "SystemVerilog", "braces"), ("v", "Verilog", "file-code")]),
    ("topic", "Topics", "tags", "multiple", False, "topic", []),
]


def seed_builtin_filters(conn) -> None:
    for position, (slug, name, icon, selection, required, binds, options) in enumerate(BUILTIN_FILTERS):
        fid = conn.execute(
            text(
                "INSERT INTO filters (id, slug, name, icon, selection, required, position, active, builtin, binds_to) "
                "VALUES (gen_random_uuid(), :slug, :name, :icon, :selection, :required, :position, true, true, :binds) RETURNING id"
            ),
            {"slug": slug, "name": name, "icon": icon, "selection": selection, "required": required, "position": position, "binds": binds},
        ).scalar()
        for opos, (oslug, label, oicon) in enumerate(options):
            conn.execute(
                text("INSERT INTO filter_options (id, filter_id, slug, label, icon, position) VALUES (gen_random_uuid(), :f, :s, :l, :i, :p)"),
                {"f": fid, "s": oslug, "l": label, "i": oicon, "p": opos},
            )


@pytest.fixture(scope="session")
def _engine():
    """A throwaway database on the local Postgres, never the dev data."""
    url = make_url(settings.database_url)
    admin = psycopg.connect(url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False), autocommit=True)
    admin.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
    admin.execute(f'CREATE DATABASE "{TEST_DB}"')
    engine = create_engine(url.set(database=TEST_DB), connect_args={"prepare_threshold": None})
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        # Stand-in for the main site's table in the shared Supabase database.
        conn.execute(text('CREATE TABLE public.profile (id text PRIMARY KEY, "isAdmin" boolean NOT NULL DEFAULT false)'))
        seed_builtin_filters(conn)
    yield engine
    engine.dispose()
    admin.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
    admin.close()


@pytest.fixture()
def db(_engine):
    session = sessionmaker(bind=_engine, autoflush=False)()
    yield session
    session.close()
    with _engine.begin() as conn:
        conn.execute(text("TRUNCATE users, refresh_tokens, public.profile CASCADE"))
        # Back to just the four built-in filters, as the migration leaves them.
        conn.execute(text("TRUNCATE filters CASCADE"))
        seed_builtin_filters(conn)
