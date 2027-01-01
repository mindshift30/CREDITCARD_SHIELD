from functools import lru_cache
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.core.config import get_settings


@lru_cache
def get_engine():
    url = get_settings().database_url
    if not url:
        raise ValueError("DATABASE_URL is not configured")
    if make_url(url).drivername != "postgresql+psycopg":
        raise ValueError("Use PostgreSQL with the psycopg driver")
    # Retain connections for the documented ten-client workload. Keep the
    # previous total ceiling of 15, including worker and burst traffic.
    return create_engine(url, pool_size=10, max_overflow=5, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 3})


def get_db():
    with Session(get_engine()) as session:
        yield session


def check_database() -> bool:
    try:
        with get_engine().connect() as conn:
            return conn.execute(text("SELECT 1")).scalar_one() == 1
    except Exception:
        # Never expose credentials or underlying driver errors in a public response.
        return False
