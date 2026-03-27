"""
Entry point for the job market tracker.

Quick start:
  python main.py                                               # scrape "data analyst" once
  python main.py --keyword "data engineer" --location sydney  # custom keyword + location
  python main.py --mode schedule                              # auto-scrape every 6 hours
  python main.py --mode dashboard                             # open the streamlit dashboard
"""

import argparse
import logging
import subprocess
import sys

from scraper.seek_scraper import scrape_seek
from database.db import init_db, insert_jobs, get_job_count

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

DB_PATH = "data/jobs.db"


def cmd_scrape(keyword: str, location: str, pages: int) -> None:
    init_db(DB_PATH)
    logger.info(f"Scraping: keyword='{keyword}', location='{location}', pages={pages}")

    jobs = scrape_seek(keyword, location, max_pages=pages)

    if not jobs:
        logger.warning(
            "Got 0 jobs. A few things to check:\n"
            "  1. Seek may have updated their HTML — use debug_page_html() to inspect it\n"
            "  2. Might be rate-limited — wait a minute and try again\n"
            "  3. The keyword/location combo might just have no results"
        )
        return

    inserted = insert_jobs(jobs, DB_PATH)
    total = get_job_count(DB_PATH)
    print(f"\n✅ Done! Scraped {len(jobs)} jobs, {inserted} new.")
    print(f"   Total in database: {total:,}")
    print(f"\n👉 View the dashboard: python main.py --mode dashboard")


def cmd_schedule() -> None:
    from scheduler.runner import start_scheduler
    start_scheduler()


def cmd_dashboard() -> None:
    # just launches streamlit — easier than remembering the full command
    result = subprocess.run(
        [sys.executable, "-m", "streamlit", "run", "dashboard/app.py"],
        check=False,
    )
    if result.returncode != 0:
        print("\n❌ Streamlit failed to start. Make sure dependencies are installed:")
        print("   pip install -r requirements.txt")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Australian Job Market Tracker",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mode",
        choices=["scrape", "schedule", "dashboard"],
        default="scrape",
    )
    parser.add_argument("--keyword", default="data analyst")
    parser.add_argument("--location", default="australia")
    parser.add_argument("--pages", type=int, default=3)

    args = parser.parse_args()

    if args.mode == "scrape":
        cmd_scrape(args.keyword, args.location, args.pages)
    elif args.mode == "schedule":
        cmd_schedule()
    elif args.mode == "dashboard":
        cmd_dashboard()


if __name__ == "__main__":
    main()
