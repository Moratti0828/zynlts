"""Date provenance tests. All extraction is offline and ignores unrelated page dates."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import source_dates as dates


class SourceDateTests(unittest.TestCase):
    def test_full_manifest_and_public_locators(self):
        summary, rows = dates.audit()
        baseline = dates.load(dates.ROOT / "evidence/source-dates/summary.json")
        self.assertEqual(dates.serialize(summary), dates.serialize(baseline))
        self.assertEqual(len(rows), 402)
        self.assertEqual(summary["by_kind"], dict(listing_only=94, publication=269, explicit_first_field=39))
        self.assertEqual(summary["after_overlap_and_length"]["zh"], dict(listing_only=70, publication=63))
        self.assertEqual(summary["updates_separate"], 120)
        self.assertEqual(summary["update_on_other_day"], 33)
        self.assertEqual(len([r for r in rows if not r["primary"] and len(r["listings"]) == 2]), 1)
        for row in rows:
            self.assertFalse({"text", "title", "human_reviewed", "first_published_at"} & row.keys())
            for loc in row["listings"] + row["updates"] + ([row["primary"]] if row["primary"] else []):
                self.assertGreater(loc["line"], 0)
                self.assertFalse(Path(loc["path"]).is_absolute())

    def test_listing_requires_same_entry_single_link_and_visible_date(self):
        page = dict(provider="nbs", url="https://site.example/dir/", raw_path="test", raw_sha256="abc")
        text = """<!--<li><a href="bogus">x</a><span>2025-03-03</span></li>-->
        <li><a href="a">X</a><a href="b">Y</a><span>2026-02-03</span></li>
        <li><a href="2026-08-15">X</a></li><li><span>2026-08-16</span></li>
        <li><a data-href="not-a-link">X</a><span>2026-08-16</span></li>
        <li><a href="./actual">X</a><a href="./actual">X</a>
          <span>2026年08月17日</span></li>"""
        (entry,) = dates.index_rows(page, text)
        self.assertEqual(entry[0], "https://site.example/dir/actual")
        self.assertEqual((entry[1]["line"], entry[1]["day"]), (6, "2026-08-17"))

    def test_usgs_ignores_global_time_and_related_cards(self):
        record = dict(provider="usgs", raw_path="test", raw_sha256="abc")
        text = """<time>January 1, 2024</time>
        <div class="node-intro x"><div class="owner-date">
        <span class="date">July 4, 2026</span></div></div>"""
        evidence, _ = dates.article(record, text)
        self.assertEqual((evidence["line"], evidence["day"]), (3, "2026-07-04"))
        with self.assertRaises(ValueError):
            dates.article(record, text.replace("owner-date", "other"))

    def test_update_cannot_replace_a_missing_publication_date(self):
        record = dict(provider="census", raw_path="test", raw_sha256="abc")
        modified = '<meta property="article:modified_time" content="2026-09-15T01:09:00-04:00"/>'
        with self.assertRaises(ValueError):
            dates.article(record, modified)
        published = '<meta property="article:published_time" content="2026-09-14T23:55:00-04:00"/>'
        result, updates = dates.article(record, modified + published)
        self.assertEqual(result["day"], "2026-09-14")
        self.assertEqual(updates[0]["day"], "2026-09-15")

    def test_missing_article_remains_listing_only_and_conflicts_rejected(self):
        row = dict(provider="cas", id="example", raw_path="example.html",
                   language="zh", published_at="2026-02-10")
        dates_found = [{"day": "2026-02-10"}]
        with patch.object(dates, "snapshot", return_value=None):
            self.assertEqual(dates.recover(row, dates_found, {})["kind"], "listing_only")
            for entries in ([], dates_found + [{"day": "2026-02-11"}]):
                with self.assertRaises(ValueError):
                    dates.recover(row, entries, {})
            with self.assertRaises(ValueError):
                dates.recover(dict(row, first_published_at=row["published_at"]), dates_found, {})

    def test_nasa_requires_matching_raw_http_response(self):
        row = dict(provider="nasa", source_url="https://example.org/a",
                   discovery_raw_path="test", discovery_raw_sha256="abc")
        doc = dict(id=12, date="2026-06-01", link=row["source_url"], modified="2026-08-01")
        for edited in ([dict(doc, date="2026-03-01")], [doc, doc], []):
            with self.assertRaises(ValueError):
                dates.api(row, json.dumps(doc), {("test", "abc"): edited})

    def test_hash_mismatch_or_outside_path_rejected(self):
        path = next(dates.DATA.glob("candidates/*/source-discovery.json"))
        for name in (path.relative_to(dates.ROOT).as_posix(), "../private.html", "data/benchmark-spec-v2.json"):
            with self.assertRaises(ValueError):
                dates.snapshot(dict(raw_path=name, raw_sha256="0" * 64), optional=True)
