"""Cyberattack news crawler - demo.

Collects news articles about cyberattacks from media RSS feeds,
keeps only real attack stories, extracts the attacked organisation,
and stores the results in a database (SQLite here; MySQL schema in schema_mysql.sql).

Standard library only. Run:  py crawler.py
"""
import csv
import os
import html
import re
import sqlite3
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
USER_AGENT = "cyberattack-news-demo/1.0"

# Official outlet feeds + a keyword news search limited to the requested outlets.
DIRECT_FEEDS = {
    "BBC News": [
        "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "https://feeds.bbci.co.uk/news/business/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "ABC News": [
        "https://abcnews.go.com/abcnews/technologyheadlines",
    ],
}
SEARCH_QUERY = (
    '(cyberattack OR "cyber attack" OR ransomware OR hacked OR "data breach") '
    "(site:bbc.co.uk OR site:bbc.com OR site:cnn.com OR site:abcnews.go.com) when:30d"
)
SEARCH_FEED = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
    {"q": SEARCH_QUERY, "hl": "en-GB", "gl": "GB", "ceid": "GB:en"}
)

# --- Filtering -------------------------------------------------------------
ATTACK_TERMS = re.compile(
    r"cyber[- ]?attack|cyber[- ]?incident|cyber[- ]?security incident|ransomware|"
    r"\bhack(?:ed|ers?|ing)?\b|data breach|\bbreach(?:ed)?\b|\bDDoS\b|malware|"
    r"stolen data|data (?:was |were )?stolen|data leak",
    re.I,
)
# Stories that mention cyber topics but are not attack announcements
# (opinion questions, explainers, podcasts, policy pieces).
NOT_AN_ATTACK = re.compile(
    r"\bhow to\b|\btips\b|\bquiz\b|\bjobs?\b|\bcourse\b|\bpodcast\b|life ?hack|"
    r"^(?:could|why|are|is|should|can|will|what in the world)\b.*\?$|"
    r"\bAmericast\b|^What in the World\b|banned from paying|released on licence",
    re.I,
)

# --- Organisation extraction (headline patterns) ---------------------------
NAME = r"[A-Z0-9][\w&'’.\-]*"
ORG = rf"(?P<org>{NAME}(?:\s+(?:{NAME}|of|and|&|for|the))*)"
# Headline subject, e.g. "Greece tax site", "Canadian government", "Airport customers".
SUBJECT = r"(?P<org>[A-Z0-9][\w&'’.\-]*(?:\s+[\w&'’.\-]+){0,4}?)"
VERBS = (r"(?i:hit|struck|targeted|hacked|crippled|disrupted|suffers?|confirms?|reports?|"
         r"discloses?|detects?|investigat\w+|says|warns|admits?|shut\w*|pays?|"
         r"(?:temporarily\s+)?taken|knocked|forced|closed|limits|deploys|is|was|has been)")
ORG_PATTERNS = [
    # "Fifa confirms internal data stolen in cyber attack", "Greece tax site taken offline over cyber-attack"
    re.compile(rf"^{SUBJECT}\s+{VERBS}\b.*?(?i:" + ATTACK_TERMS.pattern + ")"),
    # "... after cyber attack hit DWP", "Cyber attack on X", "hack of its criminal database"
    re.compile(r"(?i:cyber[- ]?attack|ransomware attack|attack|hack|breach|incident)"
               r"\s+(?i:on|at|against|of|hits?|targets?)\s+" + ORG),
    # "Ulster University investigating impact of Turnitin data breach", "TfL breach"
    re.compile(rf"(?i:in|of)\s+{ORG}\s+(?i:cyber[- ]?attack|ransomware|data breach|breach|hack)\b"),
    # "What we know about Department for Work and Pensions cyber attack"
    re.compile(rf"{ORG}\s+(?i:cyber[- ]?attack|ransomware attack|data breach|hack)\b"),
    # "International Ice Hockey Federation website hacked", "Next data accessed in cyber breach"
    re.compile(rf"^{ORG}\s+(?i:website|site|systems?|data|network|app)\s+"
               r"(?i:hacked|breached|accessed|stolen|leaked|attacked)"),
    # "Hackers target X"
    re.compile(r"(?i:hackers?\s+(?:target|hit|breach|attack|steal from)\w*)\s+" + ORG),
]
LEADING_NOISE = re.compile(r"^(?:the|a|an|video|watch|live|what we know about)\s+", re.I)
TRAILING_NOISE = re.compile(r"\s+(?:of|and|&|for|the|its|reportedly|allegedly|still|now)$", re.I)
STOP_ORGS = {"Cyber", "Cyber attack", "Hackers", "Hacker", "Ransomware", "Data", "Police",
             "It", "This", "Watch", "Live", "Breaking", "Video", "AI", "AI-assisted", "UK", "US"}


def clean_title(title: str) -> str:
    return LEADING_NOISE.sub("", title.strip())


def extract_org(text: str) -> str | None:
    text = clean_title(text)
    for pat in ORG_PATTERNS:
        m = pat.search(text)
        if not m or not m.group("org"):
            continue
        org = LEADING_NOISE.sub("", m.group("org").strip(" '’\"-:,"))
        org = TRAILING_NOISE.sub("", org)
        if org.lower().startswith("its "):  # "hack of its criminal database" -> resolved by subject
            continue
        if org and org not in STOP_ORGS and len(org) <= 60 and org[0].isupper():
            return org
    return None


def normalise_source(name: str) -> str:
    for outlet in ("BBC", "CNN", "ABC News"):
        if outlet.lower() in name.lower():
            return "BBC News" if outlet == "BBC" else outlet
    return name


def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean_title(title).lower()).strip()


# --- Fetching and parsing --------------------------------------------------
def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def parse_date(text: str | None) -> str | None:
    if not text:
        return None
    try:
        return parsedate_to_datetime(text).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


def read_feed(url: str, default_source: str | None):
    root = ET.fromstring(fetch(url))
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        source = default_source
        src_el = item.find("source")
        if src_el is not None and src_el.text:
            source = src_el.text.strip()
            # Google News appends " - Outlet" to titles
            title = re.sub(r"\s+-\s+" + re.escape(source) + r"$", "", title)
        summary = re.sub(r"<[^>]+>", " ", html.unescape(item.findtext("description") or ""))
        yield {
            "source": source or "Unknown",
            "title": title,
            "url": link,
            "summary": " ".join(summary.split()),
            "published": parse_date(item.findtext("pubDate")),
        }


# --- Storage ---------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS cyberattack_articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    title_key TEXT NOT NULL UNIQUE,   -- same story syndicated under different URLs
    organisation TEXT,
    published_at TEXT,
    collected_at TEXT NOT NULL
);
"""


def main():
    db = sqlite3.connect(os.path.join(HERE, "cyberattacks.db"))
    db.executescript(SCHEMA)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    feeds = [(u, s) for s, urls in DIRECT_FEEDS.items() for u in urls] + [(SEARCH_FEED, None)]
    seen = scanned = kept = 0
    for url, source in feeds:
        try:
            items = list(read_feed(url, source))
        except Exception as exc:  # one broken feed must not stop the run
            print(f"[warn] {url}: {exc}")
            continue
        scanned += len(items)
        for it in items:
            text = f"{it['title']} {it['summary']}"
            if not ATTACK_TERMS.search(text) or NOT_AN_ATTACK.search(it["title"]):
                continue
            org = extract_org(it["title"]) or extract_org(it["summary"])
            cur = db.execute(
                "INSERT OR IGNORE INTO cyberattack_articles "
                "(source, title, url, title_key, organisation, published_at, collected_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (normalise_source(it["source"]), clean_title(it["title"]), it["url"],
                 title_key(it["title"]), org, it["published"], now),
            )
            kept += 1
            seen += cur.rowcount
    db.commit()

    rows = db.execute(
        "SELECT source, title, url, organisation, published_at FROM cyberattack_articles "
        "ORDER BY published_at DESC"
    ).fetchall()
    with open(os.path.join(HERE, "results.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["source", "title", "url", "organisation", "published_at_utc"])
        w.writerows(rows)

    print(f"Scanned {scanned} articles, {kept} matched, {seen} new rows saved. "
          f"Total in database: {len(rows)}")


if __name__ == "__main__":
    main()
