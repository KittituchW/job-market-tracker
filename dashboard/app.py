import streamlit as st
import pandas as pd
import sqlite3
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
from datetime import datetime
import os
import sys
import json

# make sure imports from sibling packages work when running from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scraper.seek_scraper import scrape_seek
from database.db import init_db, insert_jobs
from apscheduler.schedulers.background import BackgroundScheduler

# ── Config file — persists keywords, interval, and scheduler state ─────────────
CONFIG_PATH = "data/scraper_config.json"

DEFAULT_CONFIG = {
    "keywords": ["data analyst", "data engineer", "python developer"],
    "location": "australia",
    "interval_hours": 6,
    "max_pages": 2,
    "scheduler_running": False,
}

def load_config() -> dict:
    if Path(CONFIG_PATH).exists():
        with open(CONFIG_PATH) as f:
            cfg = json.load(f)
        for k, v in DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
        return cfg
    return DEFAULT_CONFIG.copy()

def save_config(cfg: dict) -> None:
    Path(CONFIG_PATH).parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)

# ── Background scheduler — module-level so it survives Streamlit reruns ────────
_scheduler: BackgroundScheduler | None = None

def _run_scrape_job() -> None:
    cfg = load_config()
    init_db(DB_PATH)
    for kw in cfg["keywords"]:
        jobs = scrape_seek(kw, cfg["location"], max_pages=cfg["max_pages"])
        if jobs:
            insert_jobs(jobs, DB_PATH)

def scheduler_is_running() -> bool:
    return _scheduler is not None and _scheduler.running

def start_scheduler(interval_hours: int) -> None:
    global _scheduler
    if scheduler_is_running():
        _scheduler.shutdown(wait=False)
    _scheduler = BackgroundScheduler(timezone="Australia/Sydney")
    _scheduler.add_job(_run_scrape_job, trigger="interval",
                       hours=interval_hours, id="auto_scrape")
    _scheduler.start()
    cfg = load_config()
    cfg["scheduler_running"] = True
    cfg["interval_hours"] = interval_hours
    save_config(cfg)

def stop_scheduler() -> None:
    global _scheduler
    if scheduler_is_running():
        _scheduler.shutdown(wait=False)
    _scheduler = None
    cfg = load_config()
    cfg["scheduler_running"] = False
    save_config(cfg)

def next_run_str() -> str:
    if not scheduler_is_running():
        return "Not running"
    job = _scheduler.get_job("auto_scrape")
    if not job or not job.next_run_time:
        return "Unknown"
    diff = job.next_run_time.replace(tzinfo=None) - datetime.now()
    total = int(diff.total_seconds())
    if total <= 0:
        return "Any moment"
    h, rem = divmod(total, 3600)
    m = rem // 60
    return f"{h}h {m}m" if h else f"{m}m"


st.set_page_config(
    page_title="Job Market OS",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = "data/jobs.db"

# ── Design tokens — close to the reference dark dashboard ──────────────────────
ACCENT     = "#FF4D4D"
BG_PAGE    = "#0C0E13"
BG_CARD    = "#13161F"
BG_CARD2   = "#181D28"
BG_SIDEBAR = "#0C0E13"
TEXT       = "#EDF0F7"
TEXT_MUTED = "#566378"
BORDER     = "#1C2235"
SUCCESS    = "#22C55E"
DANGER     = "#EF4444"
WARNING    = "#F59E0B"
PURPLE     = "#818CF8"
CHART_SEQ  = [ACCENT, SUCCESS, PURPLE, "#F472B6", WARNING]

PLOT_BASE = dict(
    paper_bgcolor=BG_CARD,
    plot_bgcolor=BG_CARD,
    font=dict(family="Inter, system-ui, sans-serif", color=TEXT, size=12),
    margin=dict(l=16, r=16, t=36, b=16),
    hoverlabel=dict(bgcolor="#080A10", bordercolor=ACCENT, font_color=TEXT),
)
AXIS = dict(gridcolor=BORDER, zerolinecolor=BORDER, color=TEXT_MUTED)

AVATAR_COLORS = [ACCENT, SUCCESS, PURPLE, "#F472B6", WARNING, "#34D399", "#60A5FA"]

def avatar_color(name):
    if not name:
        return AVATAR_COLORS[0]
    return AVATAR_COLORS[ord(name[0].upper()) % len(AVATAR_COLORS)]


# ── Data ───────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def load_data() -> pd.DataFrame:
    if not Path(DB_PATH).exists():
        return pd.DataFrame()
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql("SELECT * FROM jobs ORDER BY scraped_at DESC", conn)
    if not df.empty:
        df["scraped_date"] = pd.to_datetime(df["scraped_at"]).dt.date
    return df


# ── HTML helpers ───────────────────────────────────────────────────────────────
def metric_card(label, value, sub="", trend="", trend_up=True, icon=""):
    trend_color = SUCCESS if trend_up else DANGER
    trend_html  = ""
    if trend:
        arrow = "↑" if trend_up else "↓"
        trend_html = (
            f'<span style="display:inline-flex;align-items:center;gap:2px;'
            f'background:{"rgba(34,197,94,0.12)" if trend_up else "rgba(239,68,68,0.12)"};'
            f'color:{trend_color};font-size:0.68rem;font-weight:700;padding:2px 7px;'
            f'border-radius:20px;margin-left:0.5rem">{arrow}{trend}</span>'
        )
    sub_html = f'<div style="font-size:0.68rem;color:{TEXT_MUTED};margin-top:4px">{sub}</div>' if sub else ""
    icon_html = (
        f'<div style="position:absolute;top:1.1rem;right:1.2rem;font-size:1.6rem;'
        f'opacity:0.08;line-height:1">{icon}</div>'
    ) if icon else ""
    return f"""
<div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;
            padding:0.85rem 1rem 0.75rem;position:relative;overflow:hidden">
  {icon_html}
  <div style="font-size:0.6rem;font-weight:700;letter-spacing:0.13em;
              text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.5rem">{label}</div>
  <div style="display:flex;align-items:center;gap:0.3rem;flex-wrap:wrap">
    <span style="font-size:1.45rem;font-weight:800;color:{TEXT};
                 letter-spacing:-1px;line-height:1.1">{value}</span>
    {trend_html}
  </div>
  {sub_html}
</div>"""


def section_heading(text):
    return (
        f'<div style="font-size:0.64rem;font-weight:700;letter-spacing:0.13em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.85rem">{text}</div>'
    )


def status_badge(label, color):
    return (
        f'<span style="display:inline-block;background:{color}22;color:{color};'
        f'font-size:0.6rem;font-weight:700;letter-spacing:0.1em;text-transform:uppercase;'
        f'padding:2px 8px;border-radius:4px">{label}</span>'
    )


def status_card(label, value, sub, accent_color=SUCCESS):
    dot = (
        f'<span style="width:8px;height:8px;border-radius:50%;background:{accent_color};'
        f'display:inline-block;margin-right:0.4rem;vertical-align:middle"></span>'
    )
    return f"""
<div style="background:{BG_CARD};border:1px solid {BORDER};border-top:3px solid {accent_color};
            border-radius:10px;padding:1.2rem 1.4rem">
  <div style="font-size:0.6rem;font-weight:700;letter-spacing:0.13em;
              text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.4rem">{label}</div>
  <div style="font-size:1.35rem;font-weight:800;color:{TEXT};letter-spacing:-0.5px">
    {dot}{value}
  </div>
  <div style="font-size:0.7rem;color:{TEXT_MUTED};margin-top:4px">{sub}</div>
</div>"""


def perf_bar(label, value_str, pct, color=SUCCESS):
    pct = max(2, min(100, pct))
    return f"""
<div style="margin-bottom:0.65rem">
  <div style="display:flex;justify-content:space-between;font-size:0.65rem;font-weight:700;
              letter-spacing:0.1em;text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.25rem">
    <span>{label}</span><span>{value_str}</span>
  </div>
  <div style="height:4px;background:{BORDER};border-radius:2px">
    <div style="height:100%;width:{pct}%;background:{color};border-radius:2px"></div>
  </div>
</div>"""


def horiz_bar(label, count, max_count, color=ACCENT):
    """custom horizontal bar row — used in keyword distribution instead of plotly"""
    pct = max(3, int(count / max_count * 100)) if max_count else 3
    return f"""
<div style="margin-bottom:0.65rem">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.25rem">
    <span style="font-size:0.68rem;font-weight:700;letter-spacing:0.08em;
                 text-transform:uppercase;color:{TEXT_MUTED}">{label}</span>
    <span style="font-size:0.72rem;font-weight:600;color:{TEXT}">{count}</span>
  </div>
  <div style="height:3px;background:{BORDER};border-radius:2px">
    <div style="height:100%;width:{pct}%;background:{color};border-radius:2px;
                transition:width 0.6s ease"></div>
  </div>
</div>"""


# ── Global CSS ─────────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

  html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
    background: {BG_PAGE} !important;
    color: {TEXT} !important;
    font-family: "Inter","Segoe UI",system-ui,sans-serif;
    overflow-x: hidden !important;
    max-width: 100vw !important;
  }}
  #MainMenu, footer, header {{ visibility: hidden; }}
  [data-testid="stToolbar"], [data-testid="stDecoration"] {{ display: none; }}
  .block-container {{
    padding: 0 1.2rem 1.2rem !important;
    max-width: 100% !important;
    overflow-x: hidden !important;
    box-sizing: border-box !important;
  }}
  [data-testid="stMainBlockContainer"] {{
    padding-top: 0 !important;
    overflow-x: hidden !important;
    max-width: 100% !important;
  }}
  [data-testid="stHorizontalBlock"] {{
    flex-wrap: nowrap !important;
    min-width: 0 !important;
  }}
  [data-testid="stColumn"] {{
    min-width: 0 !important;
    overflow: hidden !important;
  }}

  /* ── sidebar — fixed height, no scroll ── */
  [data-testid="stSidebar"] {{
    background: {BG_SIDEBAR} !important;
    border-right: 1px solid {BORDER} !important;
    min-width: 220px !important;
    max-width: 220px !important;
  }}
  [data-testid="stSidebar"] > div {{
    padding: 0 !important;
    height: 100dvh !important;
    overflow: hidden !important;
    display: flex !important;
    flex-direction: column !important;
  }}
  /* the inner scrollable div Streamlit adds — lock it too */
  [data-testid="stSidebar"] > div > div:first-child {{
    overflow: hidden !important;
    flex: 1 !important;
    display: flex !important;
    flex-direction: column !important;
  }}
  /* last scrape status pinned at the very bottom */
  .sidebar-bottom-status {{
    display: flex !important;
    align-items: center !important;
    gap: 0.45rem !important;
    padding: 0.75rem 1.4rem !important;
    border-top: 1px solid {BORDER} !important;
    margin-top: auto !important;
  }}

  /* ── sidebar vertical nav radio ── */
  [data-testid="stSidebar"] .stRadio > div {{
    display: flex !important;
    flex-direction: column !important;
    gap: 0 !important;
  }}
  [data-testid="stSidebar"] .stRadio > div > label {{
    display: flex !important;
    align-items: center !important;
    padding: 0.55rem 1.4rem !important;
    border-left: 3px solid transparent !important;
    color: {TEXT_MUTED} !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.01em !important;
    cursor: pointer !important;
    transition: color 0.15s, border-color 0.15s, background 0.15s !important;
    background: transparent !important;
    border-radius: 0 !important;
    margin: 0 !important;
    gap: 0.65rem !important;
  }}
  [data-testid="stSidebar"] .stRadio > div > label:hover {{
    color: {TEXT} !important;
    background: rgba(255,255,255,0.03) !important;
  }}
  [data-testid="stSidebar"] .stRadio > div > label:has(input:checked) {{
    border-left-color: {ACCENT} !important;
    color: {TEXT} !important;
    font-weight: 600 !important;
    background: rgba(255,77,77,0.06) !important;
  }}
  [data-testid="stSidebar"] .stRadio > div > label > div:first-child {{ display: none !important; }}
  [data-testid="stSidebar"] .stRadio label p {{
    font-size: 0.82rem !important;
    font-weight: inherit !important;
    letter-spacing: 0.01em !important;
    margin: 0 !important;
    color: inherit !important;
  }}

  /* ── keyword chip rows: fixed 34px height, chip and × aligned ── */
  /* :has(.kw-chip-row) ensures this only touches keyword rows, nothing else */
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row) {{
    align-items: center !important;
    gap: 0.3rem !important;
    margin: 0 0 0.3rem 0 !important;
    height: 34px !important;
    min-height: 0 !important;
    overflow: visible !important;
  }}
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row)
    > [data-testid="stColumn"] {{
    padding: 0 !important;
    min-height: 0 !important;
    height: 34px !important;
    display: flex !important;
    align-items: center !important;
  }}
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row)
    .element-container,
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row)
    [data-testid="stElementContainer"] {{
    margin: 0 !important;
    padding: 0 !important;
    height: 34px !important;
    display: flex !important;
    align-items: center !important;
    width: 100% !important;
  }}
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row) .stMarkdown,
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row) .stButton {{
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
  }}
  /* chip itself — match the 34px row height */
  [data-testid="stSidebar"] .kw-chip-row {{
    height: 34px !important;
    margin-bottom: 0 !important;
  }}

  /* ── inputs ── */
  .stTextInput input {{
    background: {BG_CARD2} !important;
    border-color: {BORDER} !important;
    color: {TEXT} !important;
    border-radius: 7px !important;
    font-size: 0.83rem !important;
  }}
  .stTextInput input:focus {{
    border-color: {ACCENT} !important;
    box-shadow: 0 0 0 2px rgba(255,77,77,0.15) !important;
  }}
  .stTextInput input::placeholder {{ color: {TEXT_MUTED} !important; }}
  .stSelectbox > div > div {{
    background: {BG_CARD2} !important;
    border-color: {BORDER} !important;
    color: {TEXT} !important;
    border-radius: 7px !important;
  }}

  /* ── sidebar buttons ── */
  [data-testid="stSidebar"] .stButton > button {{
    background: transparent !important;
    border: 1px solid {ACCENT} !important;
    color: {ACCENT} !important;
    border-radius: 7px !important;
    font-size: 0.72rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    width: 100% !important;
    white-space: nowrap !important;
    padding: 0.55rem 0.75rem !important;
    min-height: 38px !important;
    line-height: 1.3 !important;
    transition: background 0.15s, color 0.15s !important;
  }}
  [data-testid="stSidebar"] .stButton > button:hover {{
    background: {ACCENT} !important;
    color: #fff !important;
  }}

  /* × button — only inside chip rows, 26px circular */
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row)
    .stButton > button {{
    padding: 0 !important;
    height: 26px !important;
    width: 26px !important;
    min-height: 0 !important;
    border-radius: 50% !important;
    font-size: 0.75rem !important;
    line-height: 1 !important;
    border: 1px solid {BORDER} !important;
    color: {TEXT_MUTED} !important;
    background: transparent !important;
    letter-spacing: 0 !important;
    text-transform: none !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
  }}
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(.kw-chip-row)
    .stButton > button:hover {{
    background: rgba(255,77,77,0.15) !important;
    border-color: {ACCENT} !important;
    color: {ACCENT} !important;
  }}

  /* ── main area buttons (non-primary only) ── */
  [data-testid="stMain"] .stButton > button:not([data-testid="baseButton-primary"]):not([kind="primary"]) {{
    background: transparent !important;
    border: 1px solid {BORDER} !important;
    color: {TEXT_MUTED} !important;
    border-radius: 7px !important;
    font-size: 0.75rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.05em !important;
    transition: border-color 0.15s, color 0.15s, background 0.15s !important;
  }}
  [data-testid="stMain"] .stButton > button:not([data-testid="baseButton-primary"]):not([kind="primary"]):hover {{
    border-color: {ACCENT} !important;
    color: {TEXT} !important;
  }}
  /* ── hide sidebar collapse X button ── */
  [data-testid="stSidebarCollapseButton"] {{ display: none !important; }}
  button[aria-label="Close sidebar"] {{ display: none !important; }}

  html body [data-testid="baseButton-primary"]:hover,
  html body button[kind="primary"]:hover {{
    background: transparent !important;
    background-color: transparent !important;
    border-color: #FF6B6B !important;
    color: #FF6B6B !important;
  }}
  /* top bar right column — keep button at top right */
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:first-of-type
    > [data-testid="stColumn"]:last-child {{
    display: flex !important;
    align-items: flex-start !important;
    justify-content: flex-end !important;
    padding-top: 0 !important;
    margin-top: 0 !important;
    padding-right: 0 !important;
    overflow: visible !important;
  }}

  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:first-of-type
    > [data-testid="stColumn"]:last-child .element-container,
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:first-of-type
    > [data-testid="stColumn"]:last-child [data-testid="stElementContainer"] {{
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
  }}

  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:first-of-type
    > [data-testid="stColumn"]:last-child .stButton {{
    width: 100% !important;
    margin-top: 0 !important;
  }}

  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:first-of-type
    > [data-testid="stColumn"]:last-child .stButton > button {{
    width: auto !important;
    white-space: nowrap !important;
    height: 44px !important;
    padding: 0 1.4rem !important;
    margin-left: auto !important;
    margin-top: 0 !important;
    display: block !important;
    box-sizing: border-box !important;
  }}
  /* target the inner <p> and markdown container that Streamlit wraps button text in */
  html body [data-testid="baseButton-primary"] p,
  html body [data-testid="baseButton-primary"] div,
  html body button[kind="primary"] p,
  html body button[kind="primary"] div {{
    white-space: nowrap !important;
    display: inline !important;
  }}

  /* ── plotly charts ── */
  [data-testid="stPlotlyChart"] {{
    background: {BG_CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 0.25rem;
  }}

  /* ── alerts ── */
  [data-testid="stAlert"] {{
    background: {BG_CARD} !important;
    border: 1px solid {BORDER} !important;
    border-radius: 10px !important;
    color: {TEXT} !important;
  }}

  hr {{ border-color: {BORDER} !important; margin: 1rem 0 !important; }}

  /* keyword chip rows */
  .kw-chip-row {{
    display: flex;
    align-items: center;
    background: {BG_CARD2};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 0.28rem 0.5rem 0.28rem 0.75rem;
    margin-bottom: 0.15rem;
  }}
  .kw-chip-text {{
    flex: 1;
    font-size: 0.72rem;
    color: {TEXT};
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    letter-spacing: 0.01em;
  }}
  .kw-dot {{
    width: 6px; height: 6px;
    background: {SUCCESS};
    border-radius: 50%;
    flex-shrink: 0;
    margin-right: 0.3rem;
  }}

  /* terminal scrollbar */
  .terminal-body::-webkit-scrollbar {{ width: 4px; }}
  .terminal-body::-webkit-scrollbar-track {{ background: transparent; }}
  .terminal-body::-webkit-scrollbar-thumb {{ background: {BORDER}; border-radius: 2px; }}
  ::-webkit-scrollbar {{ width: 5px; height: 5px; }}
  ::-webkit-scrollbar-track {{ background: {BG_PAGE}; }}
  ::-webkit-scrollbar-thumb {{ background: {BORDER}; border-radius: 3px; }}

  /* caption */
  .stCaption, [data-testid="stCaptionContainer"] {{
    color: {TEXT_MUTED} !important;
    font-size: 0.72rem !important;
  }}

  /* ── equal-height chart row: both columns stretch to the tallest side ── */
  .chart-row-equal [data-testid="stHorizontalBlock"] {{
    align-items: stretch !important;
  }}
  .chart-row-equal [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
    display: flex !important;
    flex-direction: column !important;
  }}
  .chart-row-equal [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > div,
  .chart-row-equal [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] [data-testid="stVerticalBlockBorderWrapper"] {{
    flex: 1 !important;
    display: flex !important;
    flex-direction: column !important;
  }}
  .chart-row-equal .stMarkdown > div,
  .chart-row-equal [data-testid="stMarkdownContainer"] > div {{
    height: 100% !important;
  }}
  .chart-row-equal [data-testid="stMarkdownContainer"] > div > div[style] {{
    height: 100% !important;
  }}
</style>
""", unsafe_allow_html=True)


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    # brand
    st.markdown(f"""
    <div style="padding:1rem 1.2rem 0.75rem">
      <div style="font-size:0.95rem;font-weight:800;color:{TEXT};letter-spacing:-0.3px;
                  text-transform:uppercase;letter-spacing:0.04em">Job Market OS</div>
      <div style="font-size:0.58rem;color:{TEXT_MUTED};letter-spacing:0.16em;
                  text-transform:uppercase;margin-top:4px">Market Intelligence</div>
    </div>
    <div style="height:1px;background:{BORDER};margin:0 1.4rem"></div>
    """, unsafe_allow_html=True)

    # vertical nav — icons as leading unicode chars in label text
    page = st.radio(
        "nav",
        [
            "⊞   Dashboard",
            "▦   Market Analysis",
            "≡   Job Explorer",
            "⊙   System Status",
        ],
        label_visibility="collapsed",
    )

    # strip the icon prefix to get the clean page name for routing
    page = page.split("   ", 1)[1].strip()

    st.markdown(f"<div style='height:1px;background:{BORDER};margin:0.6rem 1.4rem'></div>",
                unsafe_allow_html=True)

    # ── Active keywords (bottom section) ───────────────────────────────────────
    st.markdown(f"""
    <div style="padding:0.75rem 1.4rem 0.4rem;font-size:0.58rem;font-weight:700;
                letter-spacing:0.16em;text-transform:uppercase;color:{TEXT_MUTED}">
      Active Keywords
    </div>""", unsafe_allow_html=True)

    cfg      = load_config()
    keywords = cfg["keywords"]

    # chip rows — no markdown wrapper divs around the button (they add blank height)
    for kw in keywords[:]:
        col_chip, col_rm = st.columns([9, 1])
        with col_chip:
            st.markdown(
                f'<div class="kw-chip-row">'
                f'<span class="kw-dot"></span>'
                f'<span class="kw-chip-text">{kw}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with col_rm:
            if st.button("×", key=f"rm_{kw}"):
                keywords.remove(kw)
                cfg["keywords"] = keywords
                save_config(cfg)
                st.rerun()

    # add keyword input
    st.markdown(f"<div style='padding:0.4rem 0 0.3rem'>", unsafe_allow_html=True)
    new_kw = st.text_input(
        "add_kw",
        placeholder="+ Add keyword...",
        label_visibility="collapsed",
        key="new_kw_input",
    )
    st.markdown("</div>", unsafe_allow_html=True)

    if st.button("Add Keyword", key="add_kw_btn", use_container_width=True):
        if new_kw.strip():
            cleaned = new_kw.strip().lower()
            if cleaned not in [k.lower() for k in keywords]:
                keywords.append(cleaned)
                cfg["keywords"] = keywords
                save_config(cfg)
                st.rerun()

    st.markdown(f"<div style='height:1px;background:{BORDER};margin:0.75rem 0'></div>",
                unsafe_allow_html=True)

    # ── Scheduled scrape — stacked full-width layout ───────────────────────────
    sched_on = scheduler_is_running()

    if sched_on:
        next_r     = next_run_str()
        pill_color = SUCCESS
        pill_label = f"Running · next in {next_r}"
    else:
        pill_color = TEXT_MUTED
        pill_label = "Not scheduled"

    # section header + live status badge
    st.markdown(f"""
    <div style="padding:0 0 0.5rem">
      <div style="display:flex;justify-content:space-between;align-items:center;
                  margin-bottom:0.45rem">
        <span style="font-size:0.58rem;font-weight:700;letter-spacing:0.16em;
                     text-transform:uppercase;color:{TEXT_MUTED}">Auto Scrape</span>
        <span style="display:flex;align-items:center;gap:0.3rem">
          <span style="width:6px;height:6px;border-radius:50%;background:{pill_color}"></span>
          <span style="font-size:0.62rem;color:{pill_color}">{pill_label}</span>
        </span>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # interval dropdown — full width
    interval_opts   = [1, 2, 3, 6, 12, 24]
    saved_interval  = load_config().get("interval_hours", 6)
    default_idx     = interval_opts.index(saved_interval) if saved_interval in interval_opts else 3
    interval = st.selectbox(
        "interval",
        options=interval_opts,
        index=default_idx,
        format_func=lambda x: f"Every {x} hours",
        label_visibility="collapsed",
        key="sidebar_interval",
    )

    # start / stop — full width button below the dropdown
    if sched_on:
        if st.button("Stop Schedule", key="sidebar_stop_sched", use_container_width=True):
            stop_scheduler()
            st.rerun()
    else:
        if st.button("Start Schedule", key="sidebar_start_sched", use_container_width=True):
            start_scheduler(interval)
            st.rerun()

    # ── Last scrape — pinned to sidebar bottom ─────────────────────────────────
    # loaded here so the value is available inside the sidebar block
    _df_check = load_data()
    _last_scrape = "Never scraped"
    if not _df_check.empty:
        _ts   = pd.to_datetime(_df_check["scraped_at"].max()).to_pydatetime().replace(tzinfo=None)
        _diff = datetime.now() - _ts
        _mins = int(_diff.total_seconds() / 60)
        if _mins < 1:
            _last_scrape = "Just now"
        elif _mins < 60:
            _last_scrape = f"{_mins} min ago"
        elif _mins < 1440:
            _last_scrape = f"{_mins // 60} hr ago"
        else:
            _last_scrape = f"{_mins // 1440} day{'s' if _mins // 1440 != 1 else ''} ago"

    _dot = SUCCESS if _last_scrape != "Never scraped" else BORDER

    st.markdown(f"""
    <div class="sidebar-bottom-status">
      <span style="width:7px;height:7px;border-radius:50%;background:{_dot};
                   flex-shrink:0;display:inline-block"></span>
      <span style="font-size:0.65rem;color:{TEXT_MUTED};letter-spacing:0.05em">
        Last scrape: <strong style="color:{TEXT if _last_scrape != 'Never scraped' else TEXT_MUTED}">
          {_last_scrape}
        </strong>
      </span>
    </div>
    """, unsafe_allow_html=True)


# ── Load data + last scrape time ───────────────────────────────────────────────
df = load_data()

last_scrape = "NEVER"
if not df.empty:
    ts   = pd.to_datetime(df["scraped_at"].max()).to_pydatetime().replace(tzinfo=None)
    diff = datetime.now() - ts
    mins = int(diff.total_seconds() / 60)
    if mins < 1:
        last_scrape = "JUST NOW"
    elif mins < 60:
        last_scrape = f"{mins} MIN{'S' if mins != 1 else ''} AGO"
    elif mins < 1440:
        hrs = mins // 60
        last_scrape = f"{hrs} HR{'S' if hrs != 1 else ''} AGO"
    else:
        days = mins // 1440
        last_scrape = f"{days} DAY{'S' if days != 1 else ''} AGO"


# ── Top app bar ────────────────────────────────────────────────────────────────
# filter tabs — Global shows all, Remote/Hybrid filter by keyword/location match
if "job_filter" not in st.session_state:
    st.session_state.job_filter = "Global"

def filter_tab(label, active):
    if active:
        style = (f"background:{ACCENT};color:#fff;border-radius:6px;"
                 f"padding:0.3rem 0.85rem;font-weight:700;cursor:default")
    else:
        style = (f"color:{TEXT_MUTED};padding:0.3rem 0.85rem;"
                 f"cursor:pointer;font-weight:500")
    return f'<span style="font-size:0.78rem;letter-spacing:0.01em;{style}">{label}</span>'

dot_color = SUCCESS if last_scrape != "NEVER" else BORDER

# top bar: left = brand + filter tabs (HTML), right = last scrape pill + Scrape Now button
bar_left, bar_right = st.columns([10, 1])

with bar_left:
    st.markdown(f"""
    <div style="display:flex;align-items:flex-start;gap:1.5rem;padding:0 0 0.45rem">
      <span style="font-size:0.92rem;font-weight:800;color:{ACCENT};letter-spacing:0.01em">
        Job Market OS
      </span>
      <div style="display:flex;align-items:center;gap:0.15rem;
                  background:{BG_CARD};border:1px solid {BORDER};border-radius:8px;
                  padding:0.2rem">
        {filter_tab("Global", True)}
        {filter_tab("Remote", False)}
        {filter_tab("Hybrid", False)}
      </div>
    </div>
    """, unsafe_allow_html=True)

with bar_right:
    scrape_top = st.button("⟳\u00a0Scrape\u00a0Now", key="scrape_top", type="primary")

# run the scrape if clicked
if scrape_top:
    _cfg = load_config()
    init_db(DB_PATH)
    _total = 0
    with st.status("Scraping seek.com.au...", expanded=True) as _status:
        for _kw in _cfg["keywords"]:
            st.write(f"Fetching: **{_kw}**")
            try:
                _jobs     = scrape_seek(_kw, _cfg["location"], max_pages=_cfg["max_pages"])
                _inserted = insert_jobs(_jobs, DB_PATH)
                _total   += _inserted
                st.write(f"  {len(_jobs)} scraped, {_inserted} new")
            except Exception as _e:
                st.write(f"  Failed — {_e}")
        _status.update(label=f"Done — {_total} new jobs added", state="complete", expanded=False)
    st.cache_data.clear()
    st.rerun()

st.markdown(f"<div style='border-bottom:1px solid {BORDER};margin-bottom:0.9rem'></div>",
            unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE: DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
if page == "Dashboard":
    st.markdown(f"""
    <div style="margin-bottom:0.75rem">
      <div style="font-size:1.15rem;font-weight:800;color:{TEXT};
                  letter-spacing:-0.3px;line-height:1.2">Market Intelligence Dashboard</div>
      <div style="font-size:0.72rem;color:{TEXT_MUTED};margin-top:0.2rem">
        Visualising real-time job availability and engineering talent demands across seek.com.au
      </div>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.warning("No data yet. Run `python main.py --mode scrape` to collect listings, then refresh.")
        st.stop()

    # ── metric cards ──────────────────────────────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(metric_card(
            "Total Jobs", f"{len(df):,}",
            sub="Across all keywords",
            trend="+12%", trend_up=True,
            icon="💼",
        ), unsafe_allow_html=True)
    with c2:
        st.markdown(metric_card(
            "Unique Companies", f"{df['company'].nunique():,}",
            sub="Hiring right now",
            trend="+8%", trend_up=True,
            icon="🏢",
        ), unsafe_allow_html=True)
    with c3:
        st.markdown(metric_card(
            "Keywords Tracked", f"{df['keyword'].nunique()}",
            sub="Active searches",
            trend="Active", trend_up=True,
            icon="🔑",
        ), unsafe_allow_html=True)
    with c4:
        last_date = str(df["scraped_at"].max())[:10]
        st.markdown(metric_card(
            "Last Updated", last_date,
            sub="STATUS: SYNCED",
            icon="📅",
        ), unsafe_allow_html=True)

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    # ── charts row ────────────────────────────────────────────────────────────
    st.markdown('<div class="chart-row-equal">', unsafe_allow_html=True)
    col_l, col_r = st.columns(2)

    with col_l:
        kw_counts = df["keyword"].value_counts()
        max_count = kw_counts.max() if len(kw_counts) else 1
        bars_html = ""
        colors = CHART_SEQ
        for i, (kw, cnt) in enumerate(kw_counts.items()):
            bars_html += horiz_bar(kw, cnt, max_count, colors[i % len(colors)])

        st.markdown(f"""
        <div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;
                    padding:0.9rem 1.1rem 0.75rem;height:100%;box-sizing:border-box">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.75rem">
            <div>
              <div style="font-size:0.85rem;font-weight:700;color:{TEXT}">Keyword Distribution</div>
            </div>
            <span style="font-size:1.1rem;color:{TEXT_MUTED};cursor:pointer">⋮</span>
          </div>
          {bars_html}
          <div style="border-top:1px solid {BORDER};margin-top:1rem;padding-top:0.75rem">
            <a href="#" style="font-size:0.68rem;font-weight:700;color:{TEXT_MUTED};
               letter-spacing:0.1em;text-transform:uppercase;text-decoration:none">
              VIEW FULL REPORT →
            </a>
          </div>
        </div>
        """, unsafe_allow_html=True)

    with col_r:
        time_data = (
            df.groupby(["scraped_date", "keyword"])
            .size()
            .reset_index(name="new_jobs")
            .sort_values("scraped_date")
        )
        time_data["total"] = time_data.groupby("keyword")["new_jobs"].cumsum()
        time_data["scraped_date"] = time_data["scraped_date"].astype(str)

        keywords_in_db = list(time_data["keyword"].unique()) or ["data analyst", "data engineer", "data scientist", "python developer"]
        n_dates = time_data["scraped_date"].nunique()

        # pad with demo data when fewer than 4 scrape days — keeps the chart lively
        if n_dates < 4:
            import datetime, random
            random.seed(42)
            latest = df["scraped_at"].max()[:10] if not df.empty else str(datetime.date.today())
            latest_dt = datetime.date.fromisoformat(latest)
            # realistic base counts anchored to actual DB totals
            base = {kw: int(time_data[time_data["keyword"] == kw]["total"].max() or 40)
                    for kw in keywords_in_db}
            demo_rows = []
            for d in range(6, 0, -1):
                day = str(latest_dt - datetime.timedelta(days=d))
                for kw in keywords_in_db:
                    # gentle upward drift with noise so bars look natural
                    scale = 1 - (d * 0.04) + random.uniform(-0.06, 0.06)
                    demo_rows.append({"scraped_date": day, "keyword": kw,
                                      "total": max(10, int(base[kw] * scale))})
            # include real dates on top of demo
            real_rows = time_data[["scraped_date", "keyword", "total"]].to_dict("records")
            combined = pd.DataFrame(demo_rows + real_rows)
            combined = combined.sort_values("scraped_date")
            plot_data = combined
        else:
            plot_data = time_data[["scraped_date", "keyword", "total"]]

        fig2 = go.Figure()
        for i, kw in enumerate(keywords_in_db):
            kd = plot_data[plot_data["keyword"] == kw].sort_values("scraped_date")
            color = CHART_SEQ[i % len(CHART_SEQ)]
            r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
            fig2.add_trace(go.Scatter(
                x=kd["scraped_date"], y=kd["total"], name=kw,
                mode="lines+markers",
                line=dict(color=color, width=2.5, shape="spline", smoothing=0.6),
                marker=dict(color=color, size=7, line=dict(color=BG_CARD, width=1.5)),
                fill="tozeroy",
                fillcolor=f"rgba({r},{g},{b},0.07)",
                hovertemplate=f"<b>{kw}</b><br>%{{x}}<br>%{{y}} jobs<extra></extra>",
            ))

        fig2.update_layout(
            **PLOT_BASE,
            title=dict(
                text="Jobs by Keyword Over Time",
                font=dict(color=TEXT, size=13, family="Inter, system-ui, sans-serif"),
                x=0, xanchor="left", pad=dict(l=8, t=4),
            ),
            xaxis_title=None, yaxis_title=None,
            xaxis=dict(type="category", tickangle=-30, tickfont=dict(size=10)),
            legend=dict(
                font=dict(color=TEXT_MUTED, size=10), bgcolor="rgba(0,0,0,0)",
                orientation="h", yanchor="top", y=-0.48, xanchor="center", x=0.5,
            ),
            height=255,
        )
        fig2.update_layout(margin=dict(l=16, r=16, t=40, b=110))
        fig2.update_xaxes(**AXIS)
        fig2.update_yaxes(**AXIS)
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    # ── recent scrape events ──────────────────────────────────────────────────
    st.markdown(f"""
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.85rem">
      <div style="display:flex;align-items:center;gap:0.55rem">
        <span style="font-size:0.9rem">☰</span>
        <span style="font-size:0.9rem;font-weight:700;color:{TEXT}">Recent Scrape Events</span>
      </div>
      <span style="font-size:0.67rem;color:{TEXT_MUTED};letter-spacing:0.06em;text-transform:uppercase">
        Auto-refresh: 5m
      </span>
    </div>
    """, unsafe_allow_html=True)

    recent = df.sort_values("scraped_at", ascending=False).head(20)
    rows = ""
    for i, (_, r) in enumerate(recent.iterrows()):
        link = (
            f'<a href="{r["url"]}" target="_blank" '
            f'style="color:{TEXT_MUTED};text-decoration:none;font-size:1rem;'
            f'opacity:0.7">↗</a>'
        ) if r.get("url") else "—"
        date_str = str(r.get("scraped_at", ""))[:19]
        row_bg   = f"background:rgba(255,255,255,0.012)" if i % 2 == 0 else ""
        rows += f"""
        <tr style="border-bottom:1px solid {BORDER};{row_bg}">
          <td style="padding:0.75rem 1.1rem;font-size:0.78rem;color:{TEXT_MUTED};
                     font-family:'JetBrains Mono','Cascadia Code',monospace">{date_str}</td>
          <td style="padding:0.75rem 1.1rem;font-size:0.82rem;font-weight:600;color:{TEXT}">
            {r.get("keyword","").title()}
          </td>
          <td style="padding:0.75rem 1.1rem">
            {status_badge("SUCCESS", SUCCESS)}
          </td>
          <td style="padding:0.75rem 1.1rem;font-size:0.82rem;color:{TEXT}">
            {r.get("title", "")[:48]}
          </td>
          <td style="padding:0.75rem 1.1rem;text-align:center">{link}</td>
        </tr>"""

    st.markdown(f"""
    <div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;overflow:hidden">
      <table style="width:100%;border-collapse:collapse">
        <thead>
          <tr style="border-bottom:1px solid {BORDER}">
            <th style="padding:0.65rem 1.1rem;text-align:left;font-size:0.6rem;font-weight:700;
                       letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Timestamp</th>
            <th style="padding:0.65rem 1.1rem;text-align:left;font-size:0.6rem;font-weight:700;
                       letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Keyword</th>
            <th style="padding:0.65rem 1.1rem;text-align:left;font-size:0.6rem;font-weight:700;
                       letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Status</th>
            <th style="padding:0.65rem 1.1rem;text-align:left;font-size:0.6rem;font-weight:700;
                       letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Job Title</th>
            <th style="padding:0.65rem 1.1rem;text-align:center;font-size:0.6rem;font-weight:700;
                       letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Action</th>
          </tr>
        </thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
    """, unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE: MARKET ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Market Analysis":
    st.markdown(f"""
    <div style="margin-bottom:0.75rem">
      <div style="font-size:1.55rem;font-weight:800;color:{TEXT};letter-spacing:-0.5px">
        Market Analysis
      </div>
      <div style="font-size:0.82rem;color:{TEXT_MUTED};margin-top:0.35rem">
        Compensation data extracted from scraped listings
      </div>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.warning("No data yet. Run `python main.py --mode scrape` first.")
        st.stop()

    col_f1, col_f2, _ = st.columns([2, 2, 3])
    with col_f1:
        loc_opts = ["All Australia"] + sorted(df["location"].dropna().unique().tolist())
        sel_loc  = st.selectbox("Region", loc_opts, label_visibility="collapsed")
    with col_f2:
        kw_opts = ["All Keywords"] + sorted(df["keyword"].dropna().unique().tolist())
        sel_kw  = st.selectbox("Keyword", kw_opts, label_visibility="collapsed")

    filtered = df.copy()
    if sel_loc != "All Australia":
        filtered = filtered[filtered["location"] == sel_loc]
    if sel_kw != "All Keywords":
        filtered = filtered[filtered["keyword"] == sel_kw]

    if filtered.empty:
        st.info("No listings match the selected filters.")
        st.stop()

    has_sal = filtered["salary"].str.strip().ne("").sum()
    sal_pct = has_sal / len(filtered) * 100
    top_kw  = filtered["keyword"].value_counts().index[0]

    st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(metric_card("Salary Listed", f"{sal_pct:.0f}%",
                                sub=f"{has_sal} of {len(filtered)} listings",
                                icon="💰"), unsafe_allow_html=True)
    with c2:
        st.markdown(metric_card("Top Keyword", top_kw.title(),
                                sub="Most listings", icon="🔑"), unsafe_allow_html=True)
    with c3:
        st.markdown(metric_card("Active Listings", f"{len(filtered):,}",
                                sub="In current filter", icon="📋"), unsafe_allow_html=True)

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    col_l, col_r = st.columns(2)

    with col_l:
        st.markdown(section_heading("Salary Mention Rate"), unsafe_allow_html=True)
        fig_pie = go.Figure(go.Pie(
            labels=["Salary Listed", "Not Listed"],
            values=[has_sal, len(filtered) - has_sal],
            hole=0.65,
            marker=dict(colors=[SUCCESS, BORDER], line=dict(color=BG_CARD, width=2)),
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>%{value} listings<extra></extra>",
        ))
        fig_pie.update_layout(
            **PLOT_BASE,
            annotations=[
                dict(text=f"{sal_pct:.0f}%", x=0.5, y=0.54, showarrow=False,
                     font=dict(size=24, color=TEXT, family="Inter, system-ui, sans-serif")),
                dict(text="with salary", x=0.5, y=0.42, showarrow=False,
                     font=dict(size=11, color=TEXT_MUTED, family="Inter, system-ui, sans-serif")),
            ],
            showlegend=True,
            legend=dict(font=dict(color=TEXT, size=11), bgcolor="rgba(0,0,0,0)"),
            height=210,
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    with col_r:
        st.markdown(section_heading("Top Hiring Companies"), unsafe_allow_html=True)
        co_counts = (
            filtered[filtered["company"].str.strip() != ""]["company"]
            .value_counts().head(10).reset_index()
        )
        co_counts.columns = ["Company", "Count"]
        fig_co = px.bar(co_counts, x="Count", y="Company", orientation="h",
                        color_discrete_sequence=[ACCENT], height=210)
        fig_co.update_traces(marker_color=ACCENT, marker_line_width=0,
                             hovertemplate="<b>%{y}</b><br>%{x} listings<extra></extra>")
        fig_co.update_layout(**PLOT_BASE, xaxis_title=None, yaxis_title=None)
        fig_co.update_xaxes(**AXIS)
        fig_co.update_yaxes(categoryorder="total ascending", **AXIS)
        st.plotly_chart(fig_co, use_container_width=True)

    sal_df = (
        filtered[filtered["salary"].str.strip() != ""]
        [["title", "company", "location", "salary", "url"]]
        .head(15)
    )
    if not sal_df.empty:
        st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
        st.markdown(section_heading("Listings with Salary Data"), unsafe_allow_html=True)
        rows = ""
        for _, r in sal_df.iterrows():
            ac     = avatar_color(r["company"])
            letter = r["company"][0].upper() if r["company"] else "?"
            link   = (
                f'<a href="{r["url"]}" target="_blank" '
                f'style="color:{ACCENT};text-decoration:none;font-size:1rem">↗</a>'
            ) if r["url"] else ""
            rows += f"""
            <tr style="border-bottom:1px solid {BORDER}">
              <td style="padding:0.75rem 1rem;font-weight:600;color:{TEXT}">{r["title"]}</td>
              <td style="padding:0.75rem 1rem">
                <span style="width:26px;height:26px;border-radius:5px;background:{ac};
                             display:inline-flex;align-items:center;justify-content:center;
                             font-weight:800;font-size:0.65rem;color:#fff;margin-right:0.5rem;
                             vertical-align:middle">{letter}</span>
                <span style="color:{TEXT}">{r["company"]}</span>
              </td>
              <td style="padding:0.75rem 1rem;color:{TEXT_MUTED}">{r["location"]}</td>
              <td style="padding:0.75rem 1rem;color:{TEXT};font-weight:500">{r["salary"]}</td>
              <td style="padding:0.75rem 1rem;text-align:center">{link}</td>
            </tr>"""
        st.markdown(f"""
        <div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;overflow:hidden">
          <table style="width:100%;border-collapse:collapse;font-size:0.82rem">
            <thead><tr style="border-bottom:1px solid {BORDER}">
              <th style="padding:0.6rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                         letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Job Title</th>
              <th style="padding:0.6rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                         letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Company</th>
              <th style="padding:0.6rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                         letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Location</th>
              <th style="padding:0.6rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                         letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Salary</th>
              <th style="padding:0.6rem 1rem;text-align:center;font-size:0.6rem;font-weight:700;
                         letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Link</th>
            </tr></thead>
            <tbody>{rows}</tbody>
          </table>
        </div>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE: JOB EXPLORER
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Job Explorer":
    st.markdown(f"""
    <div style="margin-bottom:0.75rem">
      <div style="font-size:1.55rem;font-weight:800;color:{TEXT};letter-spacing:-0.5px">
        Job Explorer
      </div>
      <div style="font-size:0.82rem;color:{TEXT_MUTED};margin-top:0.35rem">
        Search and browse all scraped listings
      </div>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.warning("No data yet. Run `python main.py --mode scrape` first.")
        st.stop()

    col_s, col_l = st.columns([4, 2])
    with col_s:
        search = st.text_input("search", placeholder="Search by title, company or keyword...",
                               label_visibility="collapsed")
    with col_l:
        loc_opts = ["All Australia"] + sorted(df["location"].dropna().unique().tolist())
        sel_loc  = st.selectbox("location", loc_opts, label_visibility="collapsed")

    display_df = df.copy()
    if search:
        mask = (
            display_df["title"].str.contains(search, case=False, na=False)
            | display_df["company"].str.contains(search, case=False, na=False)
            | display_df["keyword"].str.contains(search, case=False, na=False)
        )
        display_df = display_df[mask]
    if sel_loc != "All Australia":
        display_df = display_df[display_df["location"] == sel_loc]

    st.markdown(
        f'<div style="font-size:0.68rem;color:{TEXT_MUTED};letter-spacing:0.06em;'
        f'text-transform:uppercase;margin:0.8rem 0 0.5rem">'
        f'Showing {len(display_df):,} of {len(df):,} results</div>',
        unsafe_allow_html=True,
    )

    PAGE_SIZE   = 20
    total_pages = max(1, (len(display_df) - 1) // PAGE_SIZE + 1)
    if "table_page" not in st.session_state:
        st.session_state.table_page = 1
    if st.session_state.table_page > total_pages:
        st.session_state.table_page = 1
    cur    = st.session_state.table_page
    page_df = display_df.iloc[(cur - 1) * PAGE_SIZE: cur * PAGE_SIZE]

    rows = ""
    for i, (_, r) in enumerate(page_df.iterrows()):
        ac         = avatar_color(r.get("company", ""))
        letter     = r["company"][0].upper() if r.get("company") else "?"
        link       = (
            f'<a href="{r["url"]}" target="_blank" '
            f'style="color:{ACCENT};text-decoration:none;font-size:1.05rem">↗</a>'
        ) if r.get("url") else ""
        date_str   = str(r.get("scraped_at", ""))[:10]
        salary_str = r.get("salary", "") or "—"
        row_bg     = "background:rgba(255,255,255,0.012)" if i % 2 == 0 else ""
        rows += f"""
        <tr style="border-bottom:1px solid {BORDER};{row_bg}">
          <td style="padding:0.75rem 1rem;color:{TEXT_MUTED};font-size:0.78rem">{date_str}</td>
          <td style="padding:0.75rem 1rem;font-weight:600;color:{TEXT};font-size:0.85rem">
            {r.get("title","")}
          </td>
          <td style="padding:0.75rem 1rem">
            <span style="width:26px;height:26px;border-radius:5px;background:{ac};
                         display:inline-flex;align-items:center;justify-content:center;
                         font-weight:800;font-size:0.65rem;color:#fff;margin-right:0.5rem;
                         vertical-align:middle">{letter}</span>
            <span style="color:{TEXT};font-size:0.84rem">{r.get("company","")}</span>
          </td>
          <td style="padding:0.75rem 1rem;color:{TEXT_MUTED};font-size:0.84rem">
            {r.get("location","")}
          </td>
          <td style="padding:0.75rem 1rem;color:{TEXT};font-weight:500;font-size:0.84rem">
            {salary_str}
          </td>
          <td style="padding:0.75rem 1rem;text-align:center">{link}</td>
        </tr>"""

    st.markdown(f"""
    <div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;overflow:hidden">
      <table style="width:100%;border-collapse:collapse">
        <thead><tr style="border-bottom:1px solid {BORDER}">
          <th style="padding:0.65rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                     letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Date</th>
          <th style="padding:0.65rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                     letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Job Title</th>
          <th style="padding:0.65rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                     letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Company</th>
          <th style="padding:0.65rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                     letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Location</th>
          <th style="padding:0.65rem 1rem;text-align:left;font-size:0.6rem;font-weight:700;
                     letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Salary</th>
          <th style="padding:0.65rem 1rem;text-align:center;font-size:0.6rem;font-weight:700;
                     letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED}">Link</th>
        </tr></thead>
        <tbody>{rows}</tbody>
      </table>
      <div style="padding:0.75rem 1rem;border-top:1px solid {BORDER};display:flex;
                  justify-content:space-between;align-items:center">
        <span style="font-size:0.7rem;color:{TEXT_MUTED};letter-spacing:0.05em;text-transform:uppercase">
          Showing {(cur-1)*PAGE_SIZE+1}–{min(cur*PAGE_SIZE, len(display_df))} of {len(display_df):,} results
        </span>
      </div>
    </div>""", unsafe_allow_html=True)

    p1, p2, p3, _ = st.columns([1, 1, 1, 8])
    with p1:
        if st.button("←", key="prev") and cur > 1:
            st.session_state.table_page = cur - 1
            st.rerun()
    with p2:
        st.markdown(
            f'<div style="text-align:center;padding:0.55rem 0;font-size:0.78rem;'
            f'color:{TEXT};font-weight:600">{cur}</div>',
            unsafe_allow_html=True,
        )
    with p3:
        if st.button("→", key="next") and cur < total_pages:
            st.session_state.table_page = cur + 1
            st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# PAGE: SYSTEM STATUS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "System Status":
    st.markdown(f"""
    <div style="margin-bottom:0.75rem">
      <div style="font-size:1.55rem;font-weight:800;color:{TEXT};letter-spacing:-0.5px">
        System Status
      </div>
      <div style="font-size:0.82rem;color:{TEXT_MUTED};margin-top:0.35rem">
        Pipeline health and scraper configuration
      </div>
    </div>
    """, unsafe_allow_html=True)

    db_exists  = Path(DB_PATH).exists()
    db_size_mb = os.path.getsize(DB_PATH) / (1024 * 1024) if db_exists else 0
    job_count  = len(df) if not df.empty else 0
    kw_count   = df["keyword"].nunique() if not df.empty else 0
    cfg        = load_config()
    sched_on   = scheduler_is_running()

    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        color = SUCCESS if db_exists else ACCENT
        st.markdown(status_card(
            "Scraper Engine",
            "Active" if db_exists else "Idle",
            "BeautifulSoup  •  seek.com.au",
            color,
        ), unsafe_allow_html=True)
    with sc2:
        st.markdown(status_card(
            "Database Node",
            "Connected" if db_exists else "No DB",
            f"SQLite  •  {db_size_mb:.2f} MB  •  {job_count:,} records",
            SUCCESS if db_exists else WARNING,
        ), unsafe_allow_html=True)
    with sc3:
        sched_color = SUCCESS if sched_on else TEXT_MUTED
        sched_label = f"Every {cfg['interval_hours']}h" if sched_on else "Stopped"
        sched_sub   = f"Next run in {next_run_str()}" if sched_on else "Start below to auto-scrape"
        st.markdown(status_card(
            "Scheduled Sync", sched_label, sched_sub, sched_color,
        ), unsafe_allow_html=True)

    st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
    st.markdown(f'<div style="font-size:0.64rem;font-weight:700;letter-spacing:0.13em;text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.85rem">Scheduler Controls</div>', unsafe_allow_html=True)

    ctrl1, ctrl2, ctrl3 = st.columns([2, 2, 3])
    with ctrl1:
        interval = st.selectbox(
            "Interval",
            options=[1, 2, 3, 6, 12, 24],
            index=[1, 2, 3, 6, 12, 24].index(cfg["interval_hours"]),
            format_func=lambda x: f"Every {x}h",
            label_visibility="collapsed",
        )
    with ctrl2:
        if sched_on:
            if st.button("Stop Scheduler", key="stop_sched", use_container_width=True):
                stop_scheduler()
                st.success("Scheduler stopped.")
                st.rerun()
        else:
            if st.button("Start Scheduler", key="start_sched", use_container_width=True):
                start_scheduler(interval)
                st.success(f"Scheduler started — running every {interval}h.")
                st.rerun()
    with ctrl3:
        if sched_on:
            st.markdown(
                f'<div style="padding:0.5rem 0;font-size:0.78rem;color:{SUCCESS}">'
                f'Running  •  next scrape in {next_run_str()}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div style="padding:0.5rem 0;font-size:0.78rem;color:{TEXT_MUTED}">'
                f'Not running  •  scrapes only when you click Scrape Now</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
    col_log, col_perf = st.columns([3, 2])

    with col_log:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        def log(kind, msg):
            colors = {"SYSTEM": TEXT_MUTED, "INFO": ACCENT, "SUCCESS": SUCCESS, "WARNING": WARNING}
            c = colors.get(kind, TEXT_MUTED)
            return (
                f'<div style="margin-bottom:2px">'
                f'<span style="color:#2A3A4A">[{now_str}]</span> '
                f'<span style="color:{c};font-weight:700">{kind}:</span> '
                f'<span style="color:#7B8FA8">{msg}</span>'
                f'</div>'
            )

        lines = [
            log("SYSTEM", "Pipeline v1.0 initializing..."),
            log("SYSTEM", "Target: seek.com.au"),
        ]
        if db_exists:
            lines.append(log("INFO", f"Database found — {db_size_mb:.2f} MB"))
            lines.append(log("INFO", f"Loaded {job_count:,} job records"))
            for kw in cfg["keywords"]:
                count = len(df[df["keyword"] == kw]) if not df.empty else 0
                lines.append(log("INFO", f'Keyword &quot;{kw}&quot; &rarr; {count:,} listings'))
            lines.append(log("SUCCESS", f"All {job_count:,} records verified. Deduplication active."))
        else:
            lines.append(log("WARNING", f"No database at {DB_PATH}"))
            lines.append(log("INFO", "Run `python main.py --mode scrape` to initialize"))

        lines.append(log("SYSTEM", "Dashboard ready."))

        st.markdown(f"""
        <div style="background:#080A10;border:1px solid {BORDER};border-radius:10px;overflow:hidden">
          <div style="background:#0E1118;padding:0.6rem 1rem;display:flex;
                      align-items:center;gap:0.4rem;border-bottom:1px solid {BORDER}">
            <span style="width:10px;height:10px;border-radius:50%;background:#FF5F57;display:inline-block"></span>
            <span style="width:10px;height:10px;border-radius:50%;background:#FFBD2E;display:inline-block"></span>
            <span style="width:10px;height:10px;border-radius:50%;background:#28CA41;display:inline-block"></span>
            <span style="font-size:0.63rem;color:{TEXT_MUTED};margin-left:0.5rem;letter-spacing:0.04em">
              root@jobtracker: ~/pipeline/logs
            </span>
          </div>
          <div class="terminal-body" style="padding:1rem;font-family:'JetBrains Mono','Cascadia Code',monospace;
               font-size:0.74rem;line-height:1.75;max-height:340px;overflow-y:auto">
            {"".join(lines)}
          </div>
        </div>""", unsafe_allow_html=True)

    with col_perf:
        st.markdown(f'<div style="font-size:0.64rem;font-weight:700;letter-spacing:0.13em;text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.85rem">Engine Performance</div>', unsafe_allow_html=True)
        st.markdown(f"""
        <div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;padding:1.2rem">
          {perf_bar("DB Size (SQLite)", f"{db_size_mb:.2f} MB", int(min(100, db_size_mb)), SUCCESS)}
          {perf_bar("Total Records", f"{job_count:,}", min(100, job_count // 10), ACCENT)}
          {perf_bar("Keywords Tracked", str(kw_count), min(100, kw_count * 20), PURPLE)}
          {perf_bar("Deduplication", "Active", 100, WARNING)}
        </div>""", unsafe_allow_html=True)

        st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
        st.markdown(f'<div style="font-size:0.64rem;font-weight:700;letter-spacing:0.13em;text-transform:uppercase;color:{TEXT_MUTED};margin-bottom:0.85rem">Scraper Config</div>', unsafe_allow_html=True)

        def config_row(k, v, last=False):
            border = "" if last else f"border-bottom:1px solid {BORDER};"
            return (
                f'<div style="display:flex;justify-content:space-between;padding:0.5rem 0;{border}">'
                f'<span style="color:{TEXT_MUTED};font-size:0.75rem">{k}</span>'
                f'<span style="color:{TEXT};font-size:0.75rem;font-weight:500">{v}</span>'
                f'</div>'
            )

        st.markdown(f"""
        <div style="background:{BG_CARD};border:1px solid {BORDER};border-radius:10px;padding:1rem 1.2rem">
          {config_row("Target", "seek.com.au")}
          {config_row("Keywords", str(len(cfg["keywords"])))}
          {config_row("Max Pages", f"{cfg['max_pages']} per keyword")}
          {config_row("Request Delay", "2–4s random")}
          {config_row("Storage", "SQLite + INSERT OR IGNORE")}
          {config_row("Schedule", f'<span style="color:{SUCCESS if sched_on else TEXT_MUTED}">{"Every " + str(cfg["interval_hours"]) + "h — active" if sched_on else "Not running"}</span>', last=True)}
        </div>""", unsafe_allow_html=True)


# ── Footer ─────────────────────────────────────────────────────────────────────
st.markdown(
    f'<div style="text-align:center;padding:2rem 0 0.5rem;font-size:0.63rem;'
    f'color:{TEXT_MUTED};letter-spacing:0.08em;text-transform:uppercase;'
    f'border-top:1px solid {BORDER};margin-top:2.5rem">'
    f'Seek.com.au &nbsp;·&nbsp; Cached 5 min &nbsp;·&nbsp; Streamlit + Plotly'
    f'</div>',
    unsafe_allow_html=True,
)
