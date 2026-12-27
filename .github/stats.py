"""Refresh only the five numbers in the two locally styled Stats cards."""
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
import re
import time

ASSETS = Path(__file__).resolve().parents[1] / "assets"
URL = "https://github-profile-summary-cards.vercel.app/api/cards/stats?username=heranliu&theme=github"
LABELS = ["Stats", "Total Stars:", "Total Commits:", "Total PRs:", "Total Issues:", "Contributed to:"]
VALUE = re.compile(r'(<text [^>]*class="value">)[^<]*(</text>)')


def parse_stats(raw):
    root = ET.fromstring(raw)
    fields = [t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text")]
    values = fields[len(LABELS):]
    if fields[:len(LABELS)] != LABELS or len(values) != 5:
        raise ValueError("Unexpected Stats card layout")
    if not all(re.fullmatch(r"[0-9]{1,12}(?:[,.][0-9]{1,3})*[kKmM]?", v) for v in values):
        raise ValueError("Invalid Stats count")
    return values


def fetch_stats():
    req = Request(URL, headers={"User-Agent": "GitHub-profile-chart/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=20) as response:
                return parse_stats(response.read(65536))
        except (OSError, ValueError, ET.ParseError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def update(values):
    cards = {}
    for name in ("stats.svg", "stats-dark.svg"):
        path = ASSETS / name
        template = path.read_text(encoding="utf-8")
        if len(VALUE.findall(template)) != len(values):
            raise ValueError("Unexpected number of Stats fields")
        numbers = iter(values)
        cards[path] = VALUE.sub(lambda m: m[1] + next(numbers) + m[2], template)
    for path, svg in cards.items():
        path.write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    update(fetch_stats())
