import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree as ET

import observatory as obs


def calendar(*rows):
    weeks = [{"contributionDays": [
        {"date": day, "contributionCount": count} for day, count in row
    ]} for row in rows]
    return {"data": {"user": {"contributionsCollection": {
        "contributionCalendar": {"weeks": weeks}
    }}}}


class ObservatoryTests(TestCase):
    def test_repository_snapshot(self):
        days = obs.history("47fd597")
        self.assertEqual(sum(days.values()), 35)
        self.assertEqual(len(days), 7)
        self.assertEqual(max(days), date(2026, 12, 10))
        self.assertEqual(days[date(2026, 2, 16)], 14)
        svg = obs.render(days, profile=False)
        self.assertIn("35 commits", svg)
        self.assertIn("2026-02-16", svg)
        self.assertIn("REPOSITORY", svg)
        self.assertEqual(svg.count('class="node"'), 7)
        self.assertEqual(svg, obs.render(dict(reversed(days.items())), profile=False))

    def test_partial_weeks_with_tied_peaks(self):
        data = calendar([("2026-02-14", 3)], [("2026-02-15", 3), ("2026-02-16", 0)])
        days = obs.contributions(data, "2026-02-14", "2026-02-16")
        svg = obs.render(days, profile=True)
        self.assertIn("PROFILE", svg)
        self.assertIn("6 contributions", svg)
        self.assertIn("2 active days", svg)
        self.assertIn("Peak: 3 on 2026-02-14", svg)
        self.assertIn("2026-02-16", svg)
        self.assertEqual(svg.count('class="node"'), 2)

    def test_single_and_inactive_days(self):
        for count in (0, 1):
            data = calendar([("2026-02-14", count)])
            days = obs.contributions(data, "2026-02-14", "2026-02-14")
            svg = obs.render(days, profile=True)
            self.assertEqual(svg.count('class="node"'), count)
            self.assertEqual("No active days" in svg, count == 0)
            self.assertNotIn("@keyframes flight", svg)
            ET.fromstring(svg)

    def test_missing_or_invalid_calendar(self):
        first, last = "2026-02-14", "2026-02-15"
        valid = calendar([(first, 1), (last, 2)])
        wrong_total = calendar([(first, 1), (last, 2)])
        wrong_total["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"] = 9
        for data in (
            {}, {"data": {"user": None}}, {**valid, "errors": [{"message": "partial"}]},
            calendar(), calendar([]), calendar([(first, 1)]), calendar([(last, 1)]),
            calendar([(first, 1), (first, 2)]), calendar([(last, 1), (first, 2)]),
            calendar([(first, 1), ("2026-02-16", 2)]), wrong_total,
            calendar([("2026-02-30", 1), (last, 2)]),
            *(calendar([(first, bad), (last, 2)]) for bad in (-1, True, 1.5, None, "1")),
        ):
            with self.subTest(payload=data), self.assertRaises(ValueError):
                obs.contributions(data, first, last)

    def test_rejected_input_preserves_last_good_art(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "calendar.json"
            target = Path(directory) / "chart.svg"
            target.write_bytes(b"previous snapshot")
            for payload in ("{", json.dumps(calendar([("2026-02-14", 3)]))):
                source.write_text(payload, encoding="utf-8")
                with self.assertRaises(ValueError):
                    obs.main(["--calendar", str(source), "--start", "2026-02-14",
                              "--end", "2026-02-15", "--output", str(target)])
                self.assertEqual(target.read_bytes(), b"previous snapshot")

    def test_xml_is_standalone_and_motion_optional(self):
        days = {date(2026, 1, day): day for day in range(1, 29)}
        svg = obs.render(days, profile=True)
        root = ET.fromstring(svg)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertIn("406 contributions", svg)
        self.assertIn("28 active days", svg)
        self.assertIn("Peak: 28 on 2026-01-28", svg)
        self.assertLessEqual(svg.count('class="node"'), 12)
        self.assertIn("prefers-reduced-motion: no-preference", svg)
        self.assertIn("@keyframes flight", svg)
        self.assertNotIn("<script", svg)
        ids = [node.attrib["id"] for node in root.iter() if "id" in node.attrib]
        self.assertEqual(len(ids), len(set(ids)))
        for node in root.iter():
            if "href" in node.attrib:
                self.assertIn(node.attrib["href"], {"#" + name for name in ids})
