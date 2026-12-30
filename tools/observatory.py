"""Render the Watcher from local Git history or an exported GitHub calendar."""

import argparse
import json
import os
import subprocess
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from string import Template
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree

TOOLS = Path(__file__).resolve().parent
MAX_NODES = 12


def history(revision):
    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=TOOLS.parent, text=True,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        ).strip()

    if git("rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("A complete repository history is required")
    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
    dates = git("log", "--format=%cs", commit, "--").splitlines()
    if not dates or max(dates) != dates[0]:
        raise ValueError("Invalid history or a commit dated after the selected revision")
    return Counter(map(date.fromisoformat, dates))


def contributions(payload, start, end):
    """Require the exact requested interval, including every inactive day."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last or not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("Invalid interval or GraphQL errors")
    days = {}
    try:
        calendar = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        weeks = calendar["weeks"]
        if not isinstance(weeks, list) or not weeks:
            raise ValueError("Missing calendar weeks")
        for week in weeks:
            entries = week["contributionDays"]
            if not isinstance(entries, list) or not 1 <= len(entries) <= 7:
                raise ValueError("Expected 1–7 days per week")
            for entry in entries:
                day = date.fromisoformat(entry["date"])
                count = entry["contributionCount"]
                if day != first + timedelta(days=len(days)) or day > last:
                    raise ValueError("Calendar has stale, missing or unordered dates")
                if type(count) is not int or not 0 <= count <= 2_147_483_647:
                    raise ValueError("Invalid daily count")
                days[day] = count
        total = calendar.get("totalContributions", sum(days.values()))
    except (TypeError, KeyError, OverflowError) as error:
        raise ValueError("Malformed contribution calendar") from error
    if last not in days or type(total) is not int or total != sum(days.values()):
        raise ValueError("Incomplete dates or inconsistent contribution total")
    return days


def constellation(active):
    """Group consecutive active dates only when a day per node would crowd the chart."""
    if not active:
        return '<text x="295" y="128" fill="#a99ac3">No active days</text>', "", ""
    size = (len(active) + MAX_NODES - 1) // MAX_NODES
    groups = [active[i:i + size] for i in range(0, len(active), size)]
    counts = [sum(count for _, count in group) for group in groups]
    tallest = max(counts)
    points, nodes, frames = [], [], []
    for i, (group, count) in enumerate(zip(groups, counts)):
        fraction = i / (len(groups) - 1) if len(groups) > 1 else .5
        x = round(145 + 300 * fraction)
        y = 146 - round(42 * count / tallest)
        points.append(f"{x},{y}")
        # Hold at the final node while the scout fades, then reset off-screen.
        at = "85%, 100%" if fraction == 1 else f"{85 * fraction:.3f}%"
        frames.append(f"      {at} {{ transform: translate({x}px, {y}px) }}")
        span = str(group[0][0])
        if len(group) > 1:
            span += f" – {group[-1][0]}"
        jewel = "#peak" if count == tallest else "#gem"
        nodes.append(
            f'    <g class="node" transform="translate({x} {y})">'
            f'<title>{span}: {count}</title><use href="{jewel}"/></g>'
        )

    path = " ".join(points)
    chart = f'    <polyline points="{path}" fill="none" stroke="#08bcd7" stroke-width="2"/>\n'
    chart += "\n".join(nodes)
    chart += f'\n    <g class="scout" transform="translate({points[0]})"><use href="#scarab"/></g>'
    if len(points) == 1:
        return chart, "", ""
    motion = "    @keyframes flight {\n" + "\n".join(frames) + "\n    }"
    return chart, motion, ".scout { animation: flight 10s linear infinite, fade 10s linear infinite }"


def render(days, *, profile):
    if not days:
        raise ValueError("No dates supplied")
    active = sorted((day, count) for day, count in days.items() if count)
    total = sum(days.values())
    unit = "contributions" if profile else "commits"
    scope = "PROFILE" if profile else "REPOSITORY"
    peak, high = max(active, key=lambda pair: pair[1], default=(None, 0))
    month = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
    peak_label = f"PEAK {peak.day} {month[peak.month - 1]}" if peak else "PEAK"
    caption = f"{total} {unit.rstrip('s') if total == 1 else unit}, "
    caption += f"{len(active)} active {'day' if len(active) == 1 else 'days'}. "
    if peak:
        caption += f"Peak: {high} on {peak}. The scarab follows active dates in order. "
        caption += "Higher stars represent larger counts."
    else:
        caption += "No active days."
    chart, motion, animation = constellation(active)
    template = Template((TOOLS / "observatory.svg.template").read_text(encoding="utf-8"))
    svg = template.substitute(
        scope=scope, start=min(days), end=max(days), caption=caption,
        total=total, unit=unit.upper(), active=len(active), high=high, peak_label=peak_label,
        number_size=min(31, 150 // len(str(total))),
        chart=chart, motion=motion, animation=animation,
    )
    ElementTree.fromstring(svg)
    return svg


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--revision", help="Commit or ref in this repository")
    source.add_argument("--calendar", type=Path, help="Saved GraphQL JSON response")
    parser.add_argument("--start", help="First expected calendar date (YYYY-MM-DD)")
    parser.add_argument("--end", help="Last expected calendar date (YYYY-MM-DD)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.suffix.lower() != ".svg":
        parser.error("--output must be an SVG file")
    if args.calendar:
        if not args.start or not args.end:
            parser.error("--calendar requires --start and --end")
        if args.calendar.resolve() == args.output.resolve():
            parser.error("Input and output must be different files")
        payload = json.loads(args.calendar.read_text(encoding="utf-8"))
        days = contributions(payload, args.start, args.end)
    else:
        if args.start or args.end:
            parser.error("Date bounds apply only to --calendar")
        days = history(args.revision)

    # Validate first, then replace atomically on the same filesystem.
    svg = render(days, profile=bool(args.calendar))
    temp = NamedTemporaryFile(dir=args.output.parent, delete=False)
    path = Path(temp.name)
    try:
        with temp:
            temp.write(svg.encode("utf-8"))
        path.replace(args.output)
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, ElementTree.ParseError) as error:
        raise SystemExit(f"Cannot render the Watcher: {error}") from error
