import requests
from bs4 import BeautifulSoup
from datetime import datetime
import time
import random
import logging

logger = logging.getLogger(__name__)

# pretending to be a real browser so seek doesn't block me straight away
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-AU,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

BASE_URL = "https://www.seek.com.au"


def scrape_seek(keyword: str, location: str = "australia", max_pages: int = 3) -> list[dict]:
    """
    Main scraping function. Give it a keyword and location and it returns a list of jobs.
    max_pages controls how deep to go — I usually keep it at 3 to be safe.
    """
    jobs = []
    keyword_slug = keyword.lower().replace(" ", "-")
    location_slug = location.lower().replace(" ", "-")

    for page in range(1, max_pages + 1):
        url = f"{BASE_URL}/{keyword_slug}-jobs/in-{location_slug}?page={page}"
        logger.info(f"Scraping page {page}: {url}")

        try:
            response = requests.get(url, headers=HEADERS, timeout=15)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            page_jobs = parse_jobs(soup, keyword)

            if not page_jobs:
                # no more results on this page, stop early
                logger.info(f"No jobs on page {page}, stopping.")
                break

            jobs.extend(page_jobs)
            logger.info(f"Page {page}: got {len(page_jobs)} jobs")

            # random delay so i don't hammer their server
            time.sleep(random.uniform(2, 4))

        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP error on page {page}: {e}")
            continue
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Connection error on page {page}: {e}")
            continue
        except requests.exceptions.Timeout:
            logger.error(f"Timed out on page {page}, skipping")
            continue
        except Exception as e:
            logger.error(f"Something went wrong on page {page}: {e}")
            continue

    logger.info(f"Done. Got {len(jobs)} jobs total for '{keyword}'")
    return jobs


def parse_jobs(soup: BeautifulSoup, keyword: str) -> list[dict]:
    """
    Pulls job info out of each card on the page.
    Seek uses data-automation attributes which are more stable than class names.
    If this starts returning 0 results, check the selectors below against the live HTML.
    """
    jobs = []

    # main selector — seek wraps each job in an article tag
    cards = soup.find_all("article", {"data-card-type": "JobCard"})

    # fallback if the above doesn't find anything
    if not cards:
        cards = soup.find_all("div", {"data-automation": "normalJob"})

    # last resort
    if not cards:
        cards = soup.select("[data-job-id]")

    for card in cards:
        try:
            title_el = card.find("a", {"data-automation": "jobTitle"})
            company_el = card.find("a", {"data-automation": "jobCompany"})
            location_el = card.find("a", {"data-automation": "jobLocation"})
            salary_el = card.find("span", {"data-automation": "jobSalary"})
            date_el = card.find("span", {"data-automation": "jobListingDate"})

            # skip cards with no title — not worth storing
            if not title_el:
                continue

            title = title_el.get_text(strip=True)
            company = company_el.get_text(strip=True) if company_el else ""
            location = location_el.get_text(strip=True) if location_el else ""
            salary = salary_el.get_text(strip=True) if salary_el else ""
            date_posted = date_el.get_text(strip=True) if date_el else ""

            href = title_el.get("href", "")
            job_url = href if href.startswith("http") else BASE_URL + href

            jobs.append({
                "title": title,
                "company": company,
                "location": location,
                "salary": salary,
                "date_posted": date_posted,
                "url": job_url,
                "keyword": keyword,
                "scraped_at": datetime.utcnow().isoformat(),
            })

        except Exception as e:
            logger.warning(f"Couldn't parse a card: {e}")
            continue

    return jobs


def debug_page_html(keyword: str, location: str = "australia") -> str:
    """
    Helper I use when the scraper suddenly stops working.
    Call this and print the output to see what seek is actually returning.
    Then update the selectors in parse_jobs() to match.
    """
    keyword_slug = keyword.lower().replace(" ", "-")
    location_slug = location.lower().replace(" ", "-")
    url = f"{BASE_URL}/{keyword_slug}-jobs/in-{location_slug}"
    response = requests.get(url, headers=HEADERS, timeout=15)
    return response.text
