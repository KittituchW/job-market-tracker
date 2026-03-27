import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# url is UNIQUE so i never store the same job twice
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT,
    company     TEXT,
    location    TEXT,
    salary      TEXT,
    date_posted TEXT,
    url         TEXT UNIQUE,
    keyword     TEXT,
    scraped_at  TEXT
);
"""

INSERT_JOB_SQL = """
INSERT OR IGNORE INTO jobs
    (title, company, location, salary, date_posted, url, keyword, scraped_at)
VALUES
    (:title, :company, :location, :salary, :date_posted, :url, :keyword, :scraped_at);
"""


def init_db(db_path: str = "data/jobs.db") -> None:
    """Create the db file and table if they don't exist yet. Safe to call multiple times."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(CREATE_TABLE_SQL)
        conn.commit()
    logger.info(f"DB ready at: {db_path}")


def insert_jobs(jobs: list[dict], db_path: str = "data/jobs.db") -> int:
    """
    Save a list of jobs to the db.
    Duplicates (same URL) are silently ignored — no crashes, no double entries.
    Returns how many new rows were actually added.
    """
    if not jobs:
        return 0

    with sqlite3.connect(db_path) as conn:
        before = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        conn.executemany(INSERT_JOB_SQL, jobs)
        conn.commit()
        after = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    inserted = after - before
    logger.info(f"Inserted {inserted} new jobs (skipped {len(jobs) - inserted} duplicates)")
    return inserted


def get_all_jobs(db_path: str = "data/jobs.db") -> list[dict]:
    """Pull everything from the db, newest first."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM jobs ORDER BY scraped_at DESC").fetchall()
    return [dict(row) for row in rows]


def get_jobs_by_keyword(keyword: str, db_path: str = "data/jobs.db") -> list[dict]:
    """Filter jobs by keyword. Case-insensitive so 'Data Analyst' and 'data analyst' both work."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM jobs WHERE LOWER(keyword) = LOWER(?) ORDER BY scraped_at DESC",
            (keyword,)
        ).fetchall()
    return [dict(row) for row in rows]


def get_job_count(db_path: str = "data/jobs.db") -> int:
    """Quick total count — useful for logging."""
    with sqlite3.connect(db_path) as conn:
        return conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]


def get_keywords(db_path: str = "data/jobs.db") -> list[str]:
    """Return all the unique keywords i've scraped so far."""
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT keyword FROM jobs ORDER BY keyword"
        ).fetchall()
    return [row[0] for row in rows]


def get_last_scraped(db_path: str = "data/jobs.db") -> str | None:
    """When was the last time the scraper ran? Returns None if db is empty."""
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT MAX(scraped_at) FROM jobs").fetchone()
    return row[0] if row else None
