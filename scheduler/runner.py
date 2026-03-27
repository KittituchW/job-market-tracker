import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from scraper.seek_scraper import scrape_seek
from database.db import init_db, insert_jobs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

DB_PATH = "data/jobs.db"

# keywords i'm personally tracking — change these to whatever roles you're after
KEYWORDS = [
    "data analyst",
    "data engineer",
    "python developer",
]

LOCATION = "australia"
MAX_PAGES = 2      # 2 pages per keyword keeps it fast and polite
INTERVAL_HOURS = 6  # runs every 6 hours automatically


def run_scrape_job() -> None:
    """
    Goes through each keyword, scrapes seek, and saves to the db.
    This runs once on startup and then again every INTERVAL_HOURS.
    """
    logger.info("=== Starting scrape run ===")
    total_new = 0

    for keyword in KEYWORDS:
        logger.info(f"Keyword: '{keyword}'")
        jobs = scrape_seek(keyword, LOCATION, max_pages=MAX_PAGES)

        if jobs:
            inserted = insert_jobs(jobs, DB_PATH)
            total_new += inserted
            logger.info(f"  '{keyword}': scraped {len(jobs)}, added {inserted} new")
        else:
            # if this keeps happening, the selectors probably need updating
            logger.warning(f"  '{keyword}': got 0 results — check seek_scraper.py selectors")

    logger.info(f"=== Done. {total_new} new jobs added this run. ===")


def start_scheduler(interval_hours: int = INTERVAL_HOURS) -> None:
    """
    Sets up the db, does one scrape immediately, then runs on a schedule forever.
    Stop it with Ctrl+C.
    """
    init_db(DB_PATH)

    logger.info(f"Scheduler starting — will run every {interval_hours} hour(s)")
    logger.info(f"Tracking keywords: {KEYWORDS}")

    # run straight away so i don't have to wait for the first interval to pass
    run_scrape_job()

    scheduler = BlockingScheduler(timezone="Australia/Sydney")
    scheduler.add_job(
        run_scrape_job,
        trigger="interval",
        hours=interval_hours,
        id="seek_scrape",
        name="Seek.com.au scraper",
    )

    logger.info("Running. Press Ctrl+C to stop.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")
