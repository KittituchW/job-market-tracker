# 🇦🇺 Australian Job Market Tracker

> Automated pipeline that scrapes job listings from Seek.com.au, stores them in SQLite, runs on a schedule, and displays trends in a dark-themed Streamlit dashboard.

Built as a portfolio project to demonstrate end-to-end data engineering — scraping, storage, scheduling, and visualisation.

---

## 📸 Screenshots

### Dashboard
![Dashboard](Image/Dashboard.png)
*Real-time metrics: total jobs, unique companies, keywords tracked, and last updated time. Includes keyword distribution bars and a jobs-over-time line chart with mock data padding for visual richness.*

### Market Analysis
![Market Analysis](Image/Market%20Analysis.png)
*Compensation breakdown by location and keyword — salary listing rate, top hiring companies (bar chart), and a filterable table of listings that include salary data.*

### Job Explorer
![Job Explorer](Image/Job%20Explorer.png)
*Full searchable and sortable table of every scraped listing with company avatars, location, salary, and a direct link to the original Seek posting.*

### System Status
![System Status](Image/System%20Status.png)
*Pipeline health panel: scraper engine status, database record count, scheduler controls, a live terminal log, and the full scraper config at a glance.*

---

## ✨ Features

- Scrapes Seek.com.au by keyword and location using BeautifulSoup
- Stores results in SQLite with automatic deduplication (no duplicate URLs ever saved)
- Auto-scrapes on a configurable schedule via APScheduler (default every 6 hours)
- 4-page Streamlit dashboard with dark theme:
  - **Dashboard** — KPI cards, keyword distribution, jobs over time
  - **Market Analysis** — salary insights, top hiring companies, compensation table
  - **Job Explorer** — searchable full listing table with direct links
  - **System Status** — scraper health, live logs, scheduler controls, config viewer

---

## 🛠 Tech Stack

| Layer | Tools |
|---|---|
| Scraping | Python, Requests, BeautifulSoup4 |
| Storage | SQLite (built-in, zero config) |
| Scheduling | APScheduler |
| Dashboard | Streamlit, Plotly, Pandas |

---

## 📁 Project Structure

```
job-market-tracker/
├── scraper/
│   └── seek_scraper.py     # scrapes seek, returns list of job dicts
├── database/
│   └── db.py               # sqlite helpers — init, insert, query
├── scheduler/
│   └── runner.py           # apscheduler loop, runs on a set interval
├── dashboard/
│   └── app.py              # streamlit dashboard (4 pages)
├── data/
│   └── jobs.db             # auto-created sqlite db (git-ignored)
├── Image/                  # screenshots for README
├── main.py                 # entry point
└── requirements.txt
```

---

## 🚀 Setup

```bash
git clone https://github.com/YOUR_USERNAME/job-market-tracker.git
cd job-market-tracker

python -m venv venv
source venv/bin/activate        # macOS/Linux
# venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

---

## 💻 Usage

**Scrape once**
```bash
python main.py --mode scrape
python main.py --mode scrape --keyword "data engineer" --location "sydney" --pages 5
```

**Run on a schedule** (auto-scrapes on interval, runs once on startup)
```bash
python main.py --mode schedule
```

**Open the dashboard**
```bash
python main.py --mode dashboard
```

---

## 🔧 Troubleshooting

**Getting 0 results?**

Seek updates their HTML occasionally. Run this to inspect the raw page and find the current `data-automation` attribute names:

```python
from scraper.seek_scraper import debug_page_html
print(debug_page_html("data analyst")[:5000])
```

Then update the selectors in `scraper/seek_scraper.py` to match.

**Getting rate-limited?**

Increase the delay between requests in `seek_scraper.py`:

```python
time.sleep(random.uniform(3, 6))
```

---

## 📄 Resume Bullets

> "Built an automated scraping pipeline collecting job listings from Seek.com.au using Python, BeautifulSoup, and APScheduler, storing structured results in SQLite with deduplication."

> "Developed a 4-page Streamlit dashboard visualising hiring trends, salary distributions, top hiring companies, and a searchable job explorer across multiple keywords and locations."

---

## License

MIT
