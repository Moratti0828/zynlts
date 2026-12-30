"""Reconcile the overview's small read set with every verified answer on disk."""
from collections import Counter, defaultdict
from pathlib import Path
import unittest
from unittest.mock import patch

from backend import experiment_v2, reading_history, server
from scripts.render_paired_pilot import build_data

ROOT = Path(__file__).resolve().parents[1]
PILOT = "dev-pilot-v2"
EXPANDED = "dev-expanded-20261020"
ADDITIONS = "dev-recent-additions-20261024"
SYNTHETIC = "dev-counterfactual-20261020"
CMRC = "reference-cmrc2018-20261025"
SQUAD = "reference-squad2-20261025"


class OverviewCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = reading_history.october(ROOT)
        cls.runs = {g["id"]: g["runs"] for g in cls.archive["rounds"]}
        cls.questions = defaultdict(set)
        cls.by_run = {}
        cls.models = defaultdict(set)
        cls.calls = Counter()
        cls.valid = set()
        cls.sources = {}
        for day, entries in cls.runs.items():
            for entry in entries:
                run = reading_history.archived_run(ROOT, entry["id"])
                model = run["snapshots"]["models"][0]
                cls.models[model["id"]].add((model["model"], model["digest"]))
                for article in run["snapshots"]["bank"]["articles"]:
                    cls.sources[article["id"]] = article["source_cluster_id"]
                rows = set()
                for r in run["results"]:
                    item = (r["article_id"], r["question_id"], r["kind"], r["language"])
                    rows.add(item)
                    if not r["error"]:
                        cls.valid.add(item)
                cls.by_run[entry["id"]] = rows
                cls.questions[day].update(rows)
                cls.calls[day] += len(run["results"])
        cls.comparisons = {}
        for study in ("dev-pair-01", "dev-id-02"):
            data = build_data(ROOT / "evidence" / study)
            cls.comparisons[study] = (data["design"]["model"], data["design"]["digest"])
            for p in data["pairs"]:
                item = (p["article"], p["id"], p["kind"], data["articles"][p["article"]]["language"])
                cls.questions[study].add(item)
                for arm in ("A", "B"):
                    cls.calls[study] += 1
                    if not p[arm]["score"]["error"]:
                        cls.valid.add(item)
        cls.all_items = set.union(*cls.questions.values())

    def largest(self, day):
        # Keep the first run on ties, in delivery manifest order.
        best = {}
        for run in self.runs[day]:
            bank = run["bank_id"]
            if bank not in best or run["calls"] > best[bank]["calls"]:
                best[bank] = run
        return {bank: self.by_run[run["id"]] for bank, run in best.items()}

    def test_four_rounds_share_question_ids(self):
        self.assertEqual(len(self.by_run), 51)
        self.assertEqual(self.calls, {"20261020": 2064, "20261025": 1862, "dev-pair-01": 64, "dev-id-02": 64})
        self.assertEqual(sum(self.calls.values()), 4054)
        self.assertEqual({k: len(v) for k, v in self.questions.items()},
                         {"20261020": 170, "20261025": 630, "dev-pair-01": 32, "dev-id-02": 32})
        self.assertEqual(self.questions["20261025"], self.all_items)
        self.assertFalse(self.questions["dev-id-02"] & self.questions["dev-pair-01"])
        self.assertEqual(len({q[:2] for q in self.all_items}), 630)
        self.assertEqual(len(self.all_items), 630)  # Each ID pair has just one kind and language.
        self.assertEqual(Counter(q[2] for q in self.all_items),
                         {"short": 304, "unanswerable": 130, "choice": 128, "numeric": 68})
        self.assertEqual(Counter(q[3] for q in self.all_items), {"zh": 315, "en": 315})
        # All attempts failed for these eight items. They stay in the coverage denominator.
        failed = self.all_items - self.valid
        self.assertEqual(len(failed), 8)
        self.assertTrue(failed <= self.largest("20261025")[SQUAD])

    def test_maximum_run_per_bank(self):
        first = self.largest("20261020")
        self.assertEqual(len(first[PILOT]), 16)
        self.assertTrue(first[PILOT] <= first[EXPANDED])
        self.assertEqual(first[EXPANDED] | first[SYNTHETIC], self.questions["20261020"])
        second = self.largest("20261025")
        self.assertEqual({b: len(qs) for b, qs in second.items()},
                         {EXPANDED: 160, ADDITIONS: 160, SYNTHETIC: 10, CMRC: 150, SQUAD: 150})
        self.assertEqual(set.union(*second.values()), self.all_items)
        for items, articles, per_language in ((second[EXPANDED] | second[ADDITIONS], 40, 160),
                                              (second[CMRC] | second[SQUAD], 100, 150),
                                              (second[SYNTHETIC], 10, 5)):
            self.assertEqual(len({q[0] for q in items}), articles)
            self.assertEqual(Counter(q[3] for q in items), {"zh": per_language, "en": per_language})
        self.assertEqual(len({self.sources[q[0]] for q in self.all_items}), 125)

    def test_four_published_banks_plus_the_synthetic_run(self):
        second = self.largest("20261025")
        synthetic = second.pop(SYNTHETIC)
        # Exclude locally imported banks and avoid any access to SQLite.
        with patch.object(server, "all_objects", return_value=[]):
            banks = experiment_v2.banks(server)
        visible = set()
        for identity, archived in second.items():
            info = experiment_v2.bank_info(identity, banks[identity])
            rows = {(a["id"], q["id"], q["kind"], a["language"])
                    for a in info["articles"] for q in a["questions"]}
            self.assertEqual(rows, archived)
            visible.update(rows)
        self.assertEqual(len(visible), 620)
        self.assertEqual(visible | synthetic, self.all_items)

    def test_model_variants_and_december_reuse(self):
        self.assertEqual(len(self.models), 11)
        self.assertEqual(len(set.union(*self.models.values())), 11)
        self.assertEqual({k for k in self.models if k.startswith("internlm")},
                         {"internlm25-7b", "internlm25-7b-official2024"})
        self.assertEqual(len({k.removesuffix("-official2024") for k in self.models}), 10)
        self.assertEqual((self.archive["base_models"], self.archive["configurations"]), (10, 11))
        self.assertEqual(set(self.comparisons.values()), self.models["qwen25-15b"])
