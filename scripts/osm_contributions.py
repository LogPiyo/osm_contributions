import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape


OSM_USERNAME = os.environ["OSM_USERNAME"]

HEATMAP_URL = (
    "https://www.openstreetmap.org/user/"
    f"{urllib.parse.quote(OSM_USERNAME, safe='')}/heatmap"
)

OUTPUT_PATH = Path("site/osm-contributions.svg")

CELL_SIZE = 12
CELL_GAP = 3
CELL_STEP = CELL_SIZE + CELL_GAP
CELL_RADIUS = 2

EMPTY_COLOR = "#ebedf0"
FILLED_COLOR = "#2e8b57"


def fetch_heatmap_html(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "github-osm-contributions/1.0",
            "Accept": "text/html",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise RuntimeError(
                f"OSM heatmap was not found for user '{OSM_USERNAME}'. "
                "Check the username and make sure the user's heatmap is public."
            ) from error
        raise


def parse_heatmap(html: str) -> tuple[dict[date, int], int]:
    max_match = re.search(r'data-max-per-day="(\d+)"', html)

    if not max_match:
        raise RuntimeError("OSM heatmap data was not found.")

    max_per_day = int(max_match.group(1))

    days: dict[date, int] = {}

    pattern = re.compile(
        r'<(?:a|span)\b[^>]*'
        r'data-date="([^"]+)"'
        r'(?:[^>]*data-count="(\d+)")?'
        r'[^>]*>'
    )

    for match in pattern.finditer(html):
        day = date.fromisoformat(match.group(1))
        count = int(match.group(2) or 0)
        days[day] = count

    if not days:
        raise RuntimeError("No contribution data was found.")

    return days, max_per_day


def calculate_opacity(count: int, max_per_day: int) -> float:
    if count <= 0 or max_per_day <= 0:
        return 0.0

    return min(1.0, (count / max_per_day) ** 0.5)


def build_tooltip(day: date, count: int) -> str:
    if count == 0:
        return f"{day.isoformat()}: No contributions"

    if count == 1:
        return f"{day.isoformat()}: 1 contribution"

    return f"{day.isoformat()}: {count} contributions"


def build_svg(days: dict[date, int], max_per_day: int) -> str:
    first_day = min(days)
    last_day = max(days)

    start_day = first_day - timedelta(days=first_day.weekday())
    end_day = last_day + timedelta(days=6 - last_day.weekday())

    total_days = (end_day - start_day).days + 1
    total_weeks = total_days // 7

    width = total_weeks * CELL_STEP + 10
    height = 7 * CELL_STEP + 10

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
        ),
        "<title>OpenStreetMap contributions</title>",
    ]

    current_day = start_day

    while current_day <= end_day:
        week_index = (current_day - start_day).days // 7
        weekday_index = current_day.weekday()

        count = days.get(current_day, 0)

        x = 5 + week_index * CELL_STEP
        y = 5 + weekday_index * CELL_STEP

        tooltip = escape(build_tooltip(current_day, count))

        if count > 0:
            opacity = calculate_opacity(count, max_per_day)

            lines.append(
                f'<rect x="{x}" y="{y}" '
                f'width="{CELL_SIZE}" height="{CELL_SIZE}" '
                f'rx="{CELL_RADIUS}" '
                f'fill="{FILLED_COLOR}" '
                f'opacity="{opacity:.3f}">'
            )
            lines.append(f"<title>{tooltip}</title>")
            lines.append("</rect>")
        else:
            lines.append(
                f'<rect x="{x}" y="{y}" '
                f'width="{CELL_SIZE}" height="{CELL_SIZE}" '
                f'rx="{CELL_RADIUS}" '
                f'fill="{EMPTY_COLOR}">'
            )
            lines.append(f"<title>{tooltip}</title>")
            lines.append("</rect>")

        current_day += timedelta(days=1)

    lines.append("</svg>")

    return "\n".join(lines)


def main() -> None:
    html = fetch_heatmap_html(HEATMAP_URL)
    days, max_per_day = parse_heatmap(html)

    svg = build_svg(days, max_per_day)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(svg, encoding="utf-8")

    print(f"Generated: {OUTPUT_PATH}")
    print(f"OSM user: {OSM_USERNAME}")
    print(f"Maximum daily changes: {max_per_day}")
    print(f"Days with activity: {sum(count > 0 for count in days.values())}")


if __name__ == "__main__":
    main()