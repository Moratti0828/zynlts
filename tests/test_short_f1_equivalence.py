"""Regression for moving predicted multiset construction outside the alias loop."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch
from backend.benchmark_v2 import short_token_f1
from scripts.baselines.short_f1_v1 import short_token_f1 as original
from scripts.compare_short_f1 import fixtures, known_cases
from scripts import verify_exp001 as audit


class ShortF1Equivalence(unittest.TestCase):
    def test_known_negative_and_boundary_cases(self):
        self.assertTrue(known_cases(short_token_f1))
        for case in fixtures():
            with self.subTest(case=case):
                self.assertEqual(short_token_f1(case['prediction'], case['aliases'], case['language']),
                                 original(case['prediction'], case['aliases'], case['language']))

    def test_fixed_seed_random_multisets_and_alias_counts(self):
        rng = random.Random(20261117)
        tokens = ['red', 'red', 'not', '甲', '乙', 'ＡＩ', 'AI', '!', '−3', "isn't", '']
        for language in ['en', 'zh']:
            for _ in range(200):
                prediction = ' '.join(rng.choices(tokens, k=rng.randrange(30)))
                aliases = [' '.join(rng.choices(tokens, k=rng.randrange(20))) for _ in range(rng.randrange(12))]
                self.assertEqual(short_token_f1(prediction, aliases, language), original(prediction, aliases, language))

    def test_full_archived_schedule_and_cost_arithmetic(self):
        self.assertEqual(audit.check()["checked_values"], 3120)
        for path, value in [(("runs", 5, "output", 19, 25), False),
                            (("runs", 2, "elapsed_s"), 0),
                            (("runs", 1, "variant"), "baseline"),
                            (("median_s", "baseline"), .001),
                            (("decision",), "retain_baseline_or_investigate")]:
            result = json.loads((audit.ROOT / audit.ARCHIVE).read_bytes())
            obj = result
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit.verify(result)


class ReplicationChecks(unittest.TestCase):
    """Artificial costs are in-memory regression fixtures, never timed results."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test-only.json"
        self.archive = json.loads((audit.ROOT / audit.ARCHIVE).read_bytes())
        self.data = copy.deepcopy(self.archive)
        self.data["environment"]["platform"] = "synthetic test"
        self.data["executed_at"] = "2026-12-27T00:00:00+00:00"
        self.data["source_sha256"] = {p: sha256((audit.ROOT / p).read_bytes()).hexdigest()
                                      for p in self.archive["source_sha256"]}
        for record in self.data["runs"]:
            record["elapsed_s"] = record["round"] * (1.0 if record["variant"] == "baseline" else 2.0)
        self.data["median_s"] = {"baseline": 2.0, "candidate": 4.0}
        self.data["decision"] = "retain_baseline_or_investigate"

    def test_slower_timing_is_valid_but_does_not_confirm_adoption_or_identity(self):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        result_hash = sha256(self.path.read_bytes()).hexdigest()
        result = audit.check(replicate=self.path, result_sha256=result_hash)["replication"]
        self.assertFalse(result["independent_peer_verified"])
        self.assertFalse(result["same_decision"])
        self.assertEqual(result["checked_values"], 3120)
        self.assertEqual(result["elapsed_s_by_round"]["candidate"], [2., 4., 6.])
        with self.assertRaisesRegex(ValueError, "file SHA"):
            audit.check(replicate=self.path, result_sha256="0" * 64)

    def test_only_the_requested_commit_is_used_for_replication_hashes(self):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        paths = list(self.archive["source_sha256"])
        with patch.object(audit, "git", side_effect=[b"a" * 40] + [(audit.ROOT / p).read_bytes() for p in paths]) as git:
            result = audit.check(replicate=self.path, source_commit="a"*7)["replication"]
            self.assertEqual(result["source_commit"], "a"*40)
            self.assertEqual(git.call_count, 5)
        with self.assertRaises(ValueError):
            audit.check(replicate=self.path, source_commit="HEAD:other")

    def test_reject_changed_protocol_sources_and_invalid_costs(self):
        for keys, bad in [(("runs", 0, "round"), True), (("runs", 5, "output", 19, 25), False),
                          (("runs", 3, "elapsed_s"), 0), (("runs", 4, "elapsed_s"), float("inf")),
                          (("cost", "model_calls"), False), (("inputs", 0, "prediction"), "different"),
                          (("source_sha256", "backend/benchmark_v2.py"), "0"*64),
                          (("source_sha256", "other.py"), "1"*64), (("environment", "machine"), ""),
                          (("decision",), "limited_adoption"), (("median_s", "candidate"), float("nan"))]:
            result = copy.deepcopy(self.data)
            obj = result
            for k in keys[:-1]:
                obj = obj[k]
            obj[keys[-1]] = bad
            self.path.write_text(json.dumps(result), encoding="utf-8")
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                audit.check(replicate=self.path)

    def test_duplicate_keys_and_reused_evidence_are_not_replicates(self):
        with self.assertRaisesRegex(ValueError, "separate dated run"):
            audit.check(replicate=audit.ROOT / audit.ARCHIVE)
        self.path.write_text('{"status":"FAIL",' + json.dumps(self.data)[1:], encoding="utf-8")
        with self.assertRaises(ValueError):
            audit.check(replicate=self.path)
        self.archive["executed_at"] = self.data["executed_at"]
        self.path.write_text(json.dumps(self.archive), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "six durations"):
            audit.check(replicate=self.path)
