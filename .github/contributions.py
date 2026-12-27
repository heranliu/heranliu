"""Render the trailing three calendar months of public GitHub contributions."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from math import ceil
from pathlib import Path
from urllib.request import Request, urlopen
import re
import time

USER = "heranliu"
COLOR = "blue"
DAY = timedelta(days=1)
ASSETS = Path(__file__).resolve().parents[1] / "assets"


def first_day(end):
    """Exclude the day three months ago and include today, even across year boundaries."""
    year, month = divmod(end.year * 12 + end.month - 4, 12)
    month += 1
    return date(year, month, min(end.day, monthrange(year, month)[1])) + DAY


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.dates, self.counts, self.tip = {}, {}, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.dates[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        elif tag == "tool-tip":
            self.tip = attrs.get("for")

    def handle_data(self, data):
        if self.tip:
            match = re.match(r"\s*(No|[0-9,]+) contributions? on ", data)
            if match:
                n = match[1].replace(",", "")
                self.counts[self.tip] = 0 if n == "No" else int(n)

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tip = None

    def values(self):
        return {day: self.counts[key] for key, day in self.dates.items() if key in self.counts}


def public_calendar(year):
    # The public profile and GitHub's authenticated API can use different day boundaries.
    url = f"https://github.com/users/{USER}/contributions?from={year}-01-01&to={year}-12-31"
    req = Request(url, headers={"Accept-Language": "en-US", "User-Agent": "GitHub-profile-chart/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=25) as response:
                parser = Calendar()
                parser.feed(response.read().decode("utf-8"))
                parser.close()
            results = parser.values()
            if not results:
                raise ValueError("Public calendar unavailable")
            return results
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def weeks(end, fetch=public_calendar):
    start = first_day(end)
    daily = {}
    for year in range(start.year, end.year + 1):
        daily.update(fetch(year))
    groups = []
    last = end
    while last >= start:
        first = max(start, last - 6 * DAY)
        # A missing day aborts the update rather than erasing the last good chart.
        total = sum(daily[first + i * DAY] for i in range((last - first).days + 1))
        groups.append((last, total))
        last = first - DAY
    return groups[::-1]


def curve(points):
    # Monotone cubic Hermite segments keep the curve within the neighboring values.
    x, y = zip(*points)
    slopes = [b - a for a, b in zip(y, y[1:])]
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:]):
        tangents.append(2 * a * b / (a + b) if a * b > 0 else 0)
    tangents.append(slopes[-1])
    # Widen bends at steep changes without overshooting either endpoint.
    parts = [f"M{x[0]:.2f} {y[0]:.2f}"]
    for i in range(len(points) - 1):
        dx = x[i + 1] - x[i]
        weight = .47 if abs(slopes[i]) > dx else 1 / 3
        d = dx * weight
        parts.append(f"C{x[i]+d:.2f} {y[i]+tangents[i]*weight:.2f} "
                     f"{x[i+1]-d:.2f} {y[i+1]-tangents[i+1]*weight:.2f} {x[i+1]:.2f} {y[i+1]:.2f}")
    return " ".join(parts)


def draw(data, dark=False, color=COLOR):
    background, border, text, grid = (
        ("#0d1117", "#2e343b", "#9ca7b5", "#30363d") if dark else
        ("#ffffff", "#e4e2e2", "#586069", "#d8dee4"))
    line, fill = {
        "blue": ("#58a6ff", "#388bfd") if dark else ("#2180df", "#54aeff"),
        "green": ("#3fb950", "#238636") if dark else ("#2da44e", "#40c463")
    }[color]
    title = "#0366d6"
    left, right, top, base = 30, 299, 65, 152
    step = max(1, ceil(max(n for _, n in data) / 3))
    if step > 5:
        step = ceil(step / 5) * 5
    coords = [(left + i * (right-left) / (len(data)-1), base - n * (base-top) / (3*step))
              for i, (_, n) in enumerate(data)]
    path = curve(coords)
    through = data[-1][0]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="340" height="200" viewBox="0 0 340 200" role="img" aria-labelledby="title description">',
        '<title id="title">Weekly GitHub contributions over the last three months</title>',
        f'<desc id="description">{first_day(through)} to {through}. Counts by week ending on the dates shown. '
        + ', '.join(f'{d}: {n}' for d, n in data) + '.</desc>',
        f'<rect x="1" y="1" width="338" height="198" rx="5" fill="{background}" stroke="{border}"/>',
        f'<defs><linearGradient id="shade" x2="0%" y2="100%"><stop stop-color="{fill}" stop-opacity=".80"/>'
        f'<stop offset="100%" stop-color="{fill}" stop-opacity=".32"/></linearGradient></defs>',
        f'<g fill="{text}" font-family="Segoe UI,Ubuntu,Helvetica Neue,Arial,sans-serif" font-size="11">',
        f'<text x="30" y="40" font-size="22" fill="{title}">Contributions</text>',
        '<text x="311" y="39" text-anchor="end" font-size="12">Last 3 months</text>',
    ]
    for i in range(4):
        y = base - i * (base-top)/3
        svg.append(f'<path d="M{left} {y} H{right}" stroke="{grid}" stroke-width="0.8"/>')
        svg.append(f'<text x="306" y="{y+4}">{step*i}</text>')
    for i in [round(j*(len(data)-1)/4) for j in range(5)]:
        day = data[i][0]
        svg.append(f'<text x="{coords[i][0]:.1f}" y="174" text-anchor="middle">{day:%b} {day.day}</text>')
    svg.extend([
        f'<path d="{path} V{base} H{left} Z" fill="url(#shade)"/>',
        f'<path d="{path}" fill="none" stroke="{line}" stroke-width="2.2" stroke-linecap="round"/>',
        '</g></svg>'
    ])
    return "\n".join(svg)+"\n"


def update_image_urls(readme, day):
    # Change only the two image versions, so long-lived browser caches do not
    # keep yesterday's chart after the daily refresh.
    base = "https://cdn.jsdelivr.net/gh/heranliu/heranliu@main/assets/"
    for name in ("contributions.svg", "contributions-dark.svg"):
        pattern = re.escape(base + name) + r'(?:\?v=\d{8})?(?=")'
        readme, count = re.subn(pattern, base + name + f"?v={day:%Y%m%d}", readme)
        if count != 1:
            raise ValueError(f"Expected one chart URL for {name}")
    return readme


def main():
    today = datetime.now(timezone.utc).date()
    data = weeks(today)
    readme = ASSETS.parent / "README.md"
    updated = update_image_urls(readme.read_text(encoding="utf-8"), today)
    ASSETS.mkdir(exist_ok=True)
    for dark in [False, True]:
        name = "contributions-dark.svg" if dark else "contributions.svg"
        (ASSETS / name).write_text(draw(data, dark), encoding="utf-8")
    readme.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
