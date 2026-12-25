import os

from sqlmodel import Session, create_engine

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://fortune:fortune@localhost/fortune",
)
# Together these are the most requests one server works on at once (see core/admission.py).
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "10"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "30"))


def engine_options(url: str) -> dict:
    """Connection settings that keep the API responsive when many students arrive at once."""
    options: dict = {"echo": False, "pool_pre_ping": True}
    if not url.startswith("postgresql"):
        return options
    options.update(
        pool_size=DB_POOL_SIZE,
        max_overflow=DB_MAX_OVERFLOW,
        # Fail quickly with a clear "busy" answer instead of hanging for 30 seconds.
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "10")),
        pool_recycle=300,
        pool_use_lifo=True,
    )
    if "+psycopg" in url.split("://", 1)[0] and "psycopg2" not in url.split("://", 1)[0]:
        # Neon's pooled address shares server connections between transactions, where
        # psycopg's automatic prepared statements are not safe.
        options["connect_args"] = {"prepare_threshold": None, "connect_timeout": 10}
    return options


engine = create_engine(DATABASE_URL, **engine_options(DATABASE_URL))


def get_session():
    with Session(engine, expire_on_commit=False) as session:
        yield session
