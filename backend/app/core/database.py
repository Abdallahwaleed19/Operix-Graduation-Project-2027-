"""
app/core/database.py
SQLAlchemy 2.x engine, session factory, RLS tenant isolation, and health checking.
"""
import os
from typing import Any, Dict, Generator, Optional
from urllib.parse import urlparse
from uuid import UUID
import time

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import settings
from .db_target import reject_operix_db
from .logging import logger

_INSECURE_DEFAULT_LOCAL_DB = "postgresql+psycopg://postgres:postgres@localhost:5432/operix_db"


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL/SQLite URLs to the project's sync drivers (psycopg v3)."""
    normalized = (url or "").strip()
    if normalized.startswith("postgresql+asyncpg://"):
        normalized = normalized.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    elif normalized.startswith("postgresql+psycopg2://"):
        normalized = normalized.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
    elif normalized.startswith("postgresql://"):
        normalized = normalized.replace("postgresql://", "postgresql+psycopg://", 1)
    elif normalized.startswith("postgres://"):
        normalized = normalized.replace("postgres://", "postgresql+psycopg://", 1)
    elif normalized.startswith("sqlite+aiosqlite://"):
        normalized = normalized.replace("sqlite+aiosqlite://", "sqlite://", 1)
    return normalized


def _build_postgres_connect_args(url: str) -> Dict[str, Any]:
    """Configure SSL, timeouts, and pooler compatibility (e.g., Supabase Supavisor/PgBouncer)."""
    args: Dict[str, Any] = {"connect_timeout": 10}
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    query = (parsed.query or "").lower()

    # Ensure SSL is required for Supabase hosts if not explicitly provided in the URI.
    if (host.endswith(".supabase.co") or host.endswith(".supabase.com")) and "sslmode=" not in query:
        args["sslmode"] = "require"

    # Disable psycopg3 server-side prepared statements on transaction pooler port 6543.
    if parsed.port == 6543 or "pgbouncer=true" in query:
        args["prepare_threshold"] = None

    return args


def validate_production_database_url(database_url: str, app_env: str) -> None:
    """Reject local dev/SQLite database URLs when running with APP_ENV=production."""
    if (app_env or "").strip().lower() != "production":
        return

    normalized = normalize_database_url(database_url)
    lowered = normalized.lower()
    parsed = urlparse(normalized)
    host = (parsed.hostname or "").lower()
    if not normalized or lowered.startswith("sqlite"):
        raise RuntimeError(
            "Production startup blocked: DATABASE_URL cannot be empty or SQLite in production."
        )
    if (
        normalized == _INSECURE_DEFAULT_LOCAL_DB
        or host in ("localhost", "127.0.0.1", "::1")
        or "@localhost" in lowered
        or "@127.0.0.1" in lowered
    ):
        raise RuntimeError(
            "Production startup blocked: DATABASE_URL cannot point to localhost/default credentials in production."
        )


# Tests set OPERIX_REJECT_PRODUCTION_DB=1 before this module is imported.
# The production process does not set it, so the running application can use
# its own database. When the flag is set, operix_db is rejected before
# create_engine. OPERIX_ALLOW_LIVE_DB is never consulted and cannot bypass it.
# Both the process environment and the Settings object are checked: a stale
# Settings value must not be the URL that reaches create_engine.
# The string passed to create_engine is the one that was just parsed.
_raw_database_url = settings.DATABASE_URL
_database_url = normalize_database_url(_raw_database_url)
if os.environ.get("OPERIX_REJECT_PRODUCTION_DB") == "1":
    reject_operix_db(os.environ.get("DATABASE_URL", ""))
    reject_operix_db(_raw_database_url)
    reject_operix_db(_database_url)

# Enforce production database URL validation even if OPERIX_REJECT_PRODUCTION_DB is set.
validate_production_database_url(_database_url, settings.APP_ENV)

# ── Engine factory — supports PostgreSQL (production) and SQLite (testing) ────
_is_sqlite = _database_url.startswith("sqlite")

if _is_sqlite:
    # SQLite: single-file, no pooling, no connect_timeout (not supported)
    engine = create_engine(
        _database_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=settings.DB_ECHO,
    )
else:
    # PostgreSQL: pool + timeout + SSL/pooler compatibility (Supabase/Neon/RDS)
    engine = create_engine(
        _database_url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_pre_ping=settings.DB_POOL_PRE_PING,
        pool_recycle=300,
        pool_timeout=15,
        echo=settings.DB_ECHO,
        connect_args=_build_postgres_connect_args(_database_url),
    )

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


@event.listens_for(SessionLocal, "after_transaction_end")
def _clear_cached_rls_context(session: Session, transaction) -> None:
    """Clear cached RLS context whenever a transaction commits or rolls back."""
    session.info.pop("_rls_context", None)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a transactional SQLAlchemy session.
    Automatically commits on success or rolls back on exception.
    """
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def set_tenant_context(
    session: Session,
    factory_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
) -> None:
    """
    Set PostgreSQL Row-Level Security (RLS) runtime session settings.
    Companion to Operix_Core_MVP_schema.sql lines 359-368.

    On SQLite (testing), this is a safe no-op because SQLite has no
    ``set_config()`` function and no RLS support.  RLS enforcement is
    marked NOT VERIFIED in the acceptance report.

    IMPORTANT SECURITY NOTE:
    The connecting database role must not have SUPERUSER or BYPASSRLS privileges,
    otherwise PostgreSQL ignores RLS policies regardless of app.factory_id.
    """
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        # SQLite has no set_config() — skip silently during tests.
        # RLS isolation is NOT verified on SQLite; see acceptance report.
        return

    try:
        session.execute(
            text("""
                SELECT set_config('app.factory_id', :factory_id, true),
                       set_config('app.user_id', :user_id, true);
            """),
            {
                "factory_id": str(factory_id) if factory_id else "",
                "user_id": str(user_id) if user_id else "",
            },
        )
        session_info = getattr(session, "info", None)
        if isinstance(session_info, dict):
            session_info["_rls_context"] = (
                str(factory_id) if factory_id else "",
                str(user_id) if user_id else "",
            )
    except Exception as exc:
        logger.error(f"Security Alert: Failed to establish RLS tenant context for factory {factory_id}: {exc}")
        if not settings.DEBUG:
            from .errors import TenantAccessDeniedException
            raise TenantAccessDeniedException("Failed to establish secure tenant isolation context.") from exc


def check_db_connection() -> Dict[str, Any]:
    """
    Test live database connectivity and measure ping latency in milliseconds.
    """
    start_time = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "status": "connected",
            "latency_ms": latency_ms,
            "database_url": settings.DATABASE_URL.split("@")[-1],  # Sanitized URL
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "status": "disconnected",
            "latency_ms": latency_ms,
            "error": str(exc),
        }
