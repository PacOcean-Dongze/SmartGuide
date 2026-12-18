"""Storage for SmartGuide. SQLite by default, optional local MySQL."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

APP = Path(__file__).resolve().parent
HOME = (
    Path(os.environ.get("SMARTGUIDE_HOME", Path.home() / ".smartguide"))
    .expanduser()
    .resolve()
)
HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
MYSQL = os.environ.get("SMARTGUIDE_DB", "sqlite").lower()
if MYSQL not in ("mysql", "sqlite"):
    raise ValueError("SMARTGUIDE_DB must be mysql or sqlite")


class LocalCursor(sqlite3.Cursor):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def execute(self, sql, args=()):
        return super().execute(sql.replace("%s", "?"), args)

    def executemany(self, sql, args):
        return super().executemany(sql.replace("%s", "?"), args)


class LocalConnection(sqlite3.Connection):
    def cursor(self):
        return super().cursor(factory=LocalCursor)


@contextmanager
def connect(user="reader"):
    if MYSQL == "mysql":
        import pymysql

        role = (
            "READER"
            if user == "reader" and os.getenv("SMARTGUIDE_READER_USER")
            else "MYSQL"
        )
        c = pymysql.connect(
            host="127.0.0.1",
            port=int(os.getenv("SMARTGUIDE_MYSQL_PORT", "3306")),
            database=os.getenv("SMARTGUIDE_MYSQL_DATABASE", "smart_guide"),
            user=os.environ[f"SMARTGUIDE_{role}_USER"],
            password=os.environ[f"SMARTGUIDE_{role}_PASSWORD"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5,
        )
    else:
        c = sqlite3.connect(HOME / "guide.sqlite3", timeout=15, factory=LocalConnection)
        c.row_factory = lambda cursor, row: dict(
            zip([d[0] for d in cursor.description], row)
        )
        if user == "reader":
            c.execute("PRAGMA query_only=ON")
    try:
        yield c
    finally:
        c.close()


def ensure():
    index = ", INDEX(doc)" if MYSQL == "mysql" else ""
    with connect("importer") as c, c.cursor() as q:
        q.execute("""CREATE TABLE IF NOT EXISTS kb_document (
          id CHAR(64) PRIMARY KEY,name VARCHAR(255),version VARCHAR(160),category VARCHAR(128),pages INT,
          active BOOL DEFAULT TRUE, created DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        q.execute(f"""CREATE TABLE IF NOT EXISTS kb_operation (
          id VARCHAR(80) PRIMARY KEY,doc CHAR(64), title VARCHAR(255),meta JSON,embedding BLOB {index})""")
        c.commit()


def read(sql, args=()):
    with connect() as c, c.cursor() as q:
        q.execute(sql, args)
        return q.fetchall()
