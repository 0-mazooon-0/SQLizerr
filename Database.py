import os
from dotenv import load_dotenv
load_dotenv()  # reads GROQ_API_KEY from .env

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL as sa_url


def create_db(db_config: dict, host_type: str = ""):
    host_kind = (host_type or "").lower()

    if host_kind == "local":
        filepath = db_config.get("filepath", "")
        if not filepath or not os.path.isfile(filepath):
            raise FileNotFoundError(f"Database file not found: {filepath}")

        dialect = db_config.get("dialect", "sqlite")
        driver = db_config.get("driver", "")
        prefix = f"{dialect}+{driver}" if driver else dialect
        db_url = f"{prefix}:///{filepath}"

        engine = create_engine(db_url, echo=False)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return engine

    elif host_kind == "remote":
        dialect = db_config["dialect"]
        base_dialect = dialect.split("+", 1)[0]

        if base_dialect == "sqlite":
            db_path = db_config.get("database", "").strip()
            if db_path != ":memory:" and not os.path.isfile(db_path):
                raise FileNotFoundError(f"SQLite file not found: {db_path}")
            db_url = f"{dialect}:///{db_path}" if db_path != ":memory:" else f"{dialect}://"
        else:
            port_raw = str(db_config.get("port", "")).strip()
            db_url = sa_url.create(
                drivername=dialect,
                username=db_config.get("username") or None,
                password=db_config.get("password") or None,
                host=db_config.get("host") or None,
                port=int(port_raw) if port_raw else None,
                database=db_config.get("database") or None,
            )

        connect_args = {"ssl_disabled": True} if "mysql" in dialect else {}
        engine = create_engine(db_url, connect_args=connect_args, echo=False)

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return engine

    else:
        raise TypeError("host_type is wrong. It should be: 'local' or 'remote'")