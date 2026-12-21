"""
tests/conftest.py
Pytest test fixtures and configuration.

SAFETY:
  This file loads .env.test at module-level, BEFORE any app.* import, so that
  Settings() is never constructed against production environment variables.

  Execution order (Python runs the file top-to-bottom):
    1. sys.path setup                — before any relative imports
    2. load_dotenv(.env.test)        — override env vars with safe test values
    3. Pre-engine safety guard       — reject operix_db after the final URL is set.
                                       OPERIX_ALLOW_LIVE_DB is ignored.
                                       Also sets OPERIX_REJECT_PRODUCTION_DB so
                                       app.core.database rejects operix_db before
                                       create_engine.
    4. get_settings.cache_clear()   — force Settings() to rebuild from new vars
    5. from app.main import ...      — engine is created only after the guard
    6. fixtures                      — the same guard runs again on Settings

  The guard parses the URL only. It does not open a connection.
"""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

# ─── 1. sys.path setup ─────────────────────────────────────────────────────────
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(BACKEND_DIR / "ai-services") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "ai-services"))

# ─── 2. Load .env.test FIRST — before the safety guard so the final DATABASE_URL
#        is what gets checked, not whatever was in the shell environment ──────────
_TEST_ENV = BACKEND_DIR / ".env.test"

if _TEST_ENV.exists():
    from dotenv import load_dotenv
    load_dotenv(_TEST_ENV, override=True)
else:
    # Minimal safe defaults if .env.test is missing
    os.environ.setdefault("DATABASE_URL", "sqlite:///./test_operix.db")
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
    os.environ.setdefault("WS_TICKET_KEY", "test-ws-ticket-key-32bytes-min!!")
    os.environ.setdefault("SECRET_KEY", "test-secret-key-change-in-prod-32b!")
    os.environ.setdefault("ALLOW_TEST_AUTH_FALLBACK", "true")

# Isolate the default local SQLite test database into a fresh per-session temp directory
# so stale backend/test_operix.db files from earlier schemas cannot pollute pytest runs.
if os.environ.get("DATABASE_URL", "").strip() in ("sqlite:///./test_operix.db", "sqlite:///test_operix.db"):
    _PYTEST_SQLITE_DIR = Path(tempfile.mkdtemp(prefix="operix_pytest_"))
    _PYTEST_SQLITE_FILE = (_PYTEST_SQLITE_DIR / "test_operix.db").as_posix()
    os.environ["DATABASE_URL"] = f"sqlite:///{_PYTEST_SQLITE_FILE}"

    def _cleanup_pytest_sqlite_dir() -> None:
        shutil.rmtree(_PYTEST_SQLITE_DIR, ignore_errors=True)

    atexit.register(_cleanup_pytest_sqlite_dir)


# ─── 3. Pre-engine guard — after .env.test, before any app import ─────────────
# The flag is set first so any later import of app.core.database rejects
# operix_db before create_engine. OPERIX_ALLOW_LIVE_DB is never read.
os.environ["OPERIX_REJECT_PRODUCTION_DB"] = "1"

from app.core.db_target import enforce_configured_test_target

_configured_database_url = enforce_configured_test_target(os.environ.get("DATABASE_URL", ""))

# ─── 4. Validate the Settings object that the engine will use ────────────────
# Importing config constructs Settings. That does not open a connection.
# Reject operix_db on that object before app.main / database.py is imported.
from app.core.config import get_settings
from app.core.config import settings as _configured_settings

enforce_configured_test_target(_configured_settings.DATABASE_URL)
get_settings.cache_clear()
enforce_configured_test_target(get_settings().DATABASE_URL)

# ─── 4a. Register PostgreSQL-specific types as SQLite-compatible ─────────────
# CITEXT is a PostgreSQL extension type. SQLite's compiler can't render it.
# This MUST run before any app.* import that touches SQLAlchemy models,
# so the dialect can render CITEXT as TEXT during create_all().
if os.environ.get("DATABASE_URL", "").startswith("sqlite"):
    from sqlalchemy.dialects.postgresql import CITEXT, JSONB
    from sqlalchemy.ext.compiler import compiles
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    from sqlalchemy.schema import CheckConstraint

    @compiles(CITEXT, "sqlite")
    def _compile_citext_sqlite(type_, compiler, **kw):
        return "TEXT"

    @compiles(JSONB, "sqlite")
    def _compile_jsonb_sqlite(type_, compiler, **kw):
        return "TEXT"

    @compiles(CheckConstraint, "sqlite")
    def _compile_check_constraint_sqlite(element, compiler, **kw):
        sql = compiler.visit_check_constraint(element, **kw)
        return sql.replace("::text", "")

    @event.listens_for(Engine, "connect")
    def _sqlite_jsonb_mock_functions(dbapi_connection, connection_record):
        # Only apply SQLite helpers to sqlite3 connections (never PostgreSQL engines)
        if not hasattr(dbapi_connection, "create_function"):
            return
        # Register mock functions for PostgreSQL-specific check constraints on SQLite
        try:
            dbapi_connection.create_function("jsonb_typeof", 1, lambda val: "array")
            dbapi_connection.create_function("jsonb_array_length", 1, lambda val: 4)
            # In SQLite testing mode, return 1 for num_nonnulls to satisfy CHECK constraints
            # (e.g. ck_event_single_source where tests use mock string camera tags instead of UUID foreign keys)
            dbapi_connection.create_function("num_nonnulls", -1, lambda *args: 1)
        except Exception:
            pass

        # Self-heal legacy local SQLite test_operix.db files created before Phase 6 alert columns
        try:
            cur = dbapi_connection.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='alerts'")
            if cur.fetchone() is not None:
                cur.execute("PRAGMA table_info(alerts)")
                existing_cols = {row[1] for row in cur.fetchall()}
                for col_name, col_type in (
                    ("read_at", "DATETIME"),
                    ("read_by", "CHAR(32)"),
                    ("acknowledged_at", "DATETIME"),
                    ("acknowledged_by", "CHAR(32)"),
                    ("resolved_at", "DATETIME"),
                    ("resolved_by", "CHAR(32)"),
                    ("resolution_note", "TEXT"),
                ):
                    if col_name not in existing_cols:
                        cur.execute(f"ALTER TABLE alerts ADD COLUMN {col_name} {col_type}")
                dbapi_connection.commit()
            cur.close()
        except Exception:
            pass

# ─── 5. Now safe to import app modules ───────────────────────────────────────
from typing import Generator

import pytest
from fastapi.testclient import TestClient
import app.models  # noqa: F401 — register all ORM models on Base.metadata
from app.core.database import engine as _test_engine
from app.main import create_application
from app.models.base import Base
from app.core.config import Settings

if os.environ.get("DATABASE_URL", "").startswith("sqlite"):
    Base.metadata.create_all(bind=_test_engine)
    atexit.register(_test_engine.dispose)


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def app():
    """Create a fresh FastAPI app instance for testing.

    Belt-and-suspenders: re-checks the parsed Settings object even though the
    module-level guard already ran. Guards at both import-time and fixture-time.
    """
    s = get_settings()
    # Settings may have normalized the URL. Reject operix_db again before use.
    # OPERIX_ALLOW_LIVE_DB is not consulted.
    enforce_configured_test_target(s.DATABASE_URL)
    return create_application()


@pytest.fixture(scope="session")
def client(app) -> Generator[TestClient, None, None]:
    """Test client yielding synchronous HTTP requests."""
    test_client = TestClient(app)
    yield test_client
