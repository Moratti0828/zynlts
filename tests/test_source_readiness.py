from copy import deepcopy
from datetime import timedelta
import unittest

from scripts import audit_source_readiness as audit


class SourceReadinessTests(unittest.TestCase):
    def setUp(self):
        self.spec = audit.load(audit.DATA / "benchmark-spec-v2.json")
        self.row = dict(language="zh", id="example", provider="test", text="文" * 600,
                        source_url="https://example.org/source/", date_evidence={"field": "first"},
                        first_published_at="2025-01-02", published_at="2025-01-03")
        self.row["sha256"] = audit.digest(self.row["text"].encode())
        self.empty = {k: set() for k in audit.keys(self.row)}

    def inspect(self, **fields):
        return audit.inspect(dict(self.row, **fields), self.empty, self.spec)

    def test_public_overlap_removes_an_item_once_even_when_many_keys_match(self):
        hit = audit.inspect(self.row, audit.keys(self.row), self.spec)
        self.assertEqual(len(hit["public_overlap"]), 3)
        result = audit.summarize([hit], self.spec)["languages"]["zh"]
        self.assertEqual((result["public_overlap"], result["full_length_and_date"]), (1, 0))
        self.assertEqual(result["shortfall_before_quotas"], 50)

    def test_no_substitution_of_update_date_or_future_date_for_first_publication(self):
        for fields in ({"first_published_at": None}, {"first_published_at": "2025-01-01"},
                       {"first_published_at": "2025-01-04"}, {"date_evidence": {}},
                       {"published_at": str(audit.AS_OF + timedelta(days=1))}):
            self.assertFalse(self.inspect(**fields)["date_fields_present"])

    def test_boundary_can_fit_two_bins_but_is_one_capture(self):
        valid = self.inspect()
        self.assertEqual(valid["possible_bins"], ["short", "medium"])
        summary = audit.summarize([valid], self.spec)["languages"]["zh"]
        self.assertEqual(summary["full_length_and_date"], 1)
        self.assertEqual(summary["human_flags_among_all"], 0)
        with self.assertRaises(ValueError):
            audit.summarize([valid, deepcopy(valid)], self.spec)

    def test_tampered_text_and_unknown_language_rejected(self):
        for data in (dict(text="changed"), dict(language="xx")):
            with self.assertRaises(ValueError):
                self.inspect(**data)
