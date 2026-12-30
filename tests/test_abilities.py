"""Reconcile the model comparison with the original October attempts, never live runs."""
from collections import Counter
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from backend import reading_history
from backend.abilities import ability_data


ROOT = Path(__file__).resolve().parents[1]
EXPANDED = "dev-expanded-20261020:160"


class AbilityDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.default = ability_data(ROOT)
        cls.questions = cls.default["questions"]
        cls.models = {m["id"]: m for m in cls.default["models"]}

    def test_default_answer_and_evidence_denominators(self):
        self.assertEqual(self.default["cohort"], "20261025:" + EXPANDED)
        self.assertEqual(Counter(q["lang"] for q in self.questions), {"zh": 80, "en": 80})
        kinds = ("choice", "short", "numeric", "unanswerable")
        self.assertEqual(Counter(q["kind"] for q in self.questions), dict(zip(kinds, (67, 27, 26, 40))))
        for model_id, total, errors, zh, en, by_kind, evidence in (
            ("gemma2-9b", 138, 12, 63, 75, (67, 23, 20, 28), 46),
            ("qwen25-7b", 130, 19, 71, 59, (67, 25, 19, 19), 42),
            ("phi35-mini", 96, 37, 49, 47, (59, 21, 16, 0), 36),
        ):
            with self.subTest(model=model_id):
                answers = self.models[model_id]["answers"]
                correct = [q for q, a in zip(self.questions, answers, strict=True) if a["correct"]]
                self.assertEqual(len(correct), total)
                self.assertEqual(sum(bool(a["error"]) for a in answers), errors)
                self.assertEqual(Counter(q["lang"] for q in correct), {"zh": zh, "en": en})
                hits = Counter(q["kind"] for q in correct)
                self.assertEqual(tuple(hits[k] for k in kinds), by_kind)
                scores = [a["evidence_correct"] for a in answers if a["evidence_correct"] is not None]
                self.assertEqual((len(scores), sum(scores)), (120, evidence))

    def test_partial_pairs_use_the_same_eighty_questions(self):
        for model_id, with_text, without_text in (("gemma2-9b", 72, 33), ("qwen25-7b", 72, 19),
                                                 ("phi35-mini", 65, 28)):
            model = self.models[model_id]
            pairs = [(q, a, b) for q, a, b in zip(self.questions, model["answers"], model["blind"], strict=True)
                     if b is not None]
            self.assertEqual(Counter(q["lang"] for q, a, b in pairs), {"zh": 40, "en": 40})
            self.assertEqual(sum(a["correct"] for q, a, b in pairs), with_text)
            self.assertEqual(sum(b["correct"] for q, a, b in pairs), without_text)

    def test_reference_and_model_evidence_keep_different_number_formats(self):
        # Brackets in the actual response caused a mismatch. Do not normalize the archived score.
        article = "zh-nbs-02a36a9fc6f8-devpilot"
        self.assertEqual(sum(q["id"] == "q01" for q in self.questions), 20)
        entries = {q["id"]: (q, a) for q, a in zip(self.questions, self.models["qwen25-7b"]["answers"])
                   if q["article"] == article}
        question, answer = entries["q01"]
        self.assertIn("327569", question["gold"])
        self.assertEqual(question["evidence"], [[article + ":p001"]])
        self.assertEqual(answer["evidence"], ["[" + article + ":p001]"])
        self.assertEqual((answer["correct"], answer["evidence_correct"]), (1, 0))
        self.assertEqual(len(entries["q02"][0]["options"]), 4)
        conflict = entries["q08"][1]
        self.assertEqual(conflict["error"], "refusal_contains_answer_or_evidence")
        self.assertTrue(conflict["abstain"])
        self.assertEqual(conflict["correct"], 0)
        self.assertIn("无法确定", conflict["answer"])

    def test_all_groups_match_original_attempts_once_by_article_and_question(self):
        index = {r["id"]: (g["id"], r) for g in reading_history.october(ROOT)["rounds"] for r in g["runs"]}
        groups = self.default["groups"]
        self.assertEqual(len(groups), 10)
        self.assertEqual(sum(r["calls"] for _, r in index.values()), 3926)
        for group in groups:
            data = self.default if group["id"] == self.default["cohort"] else ability_data(ROOT, group["id"])
            questions = data["questions"]
            self.assertEqual(len({(q["article"], q["id"]) for q in questions}), group["n"])
            models = {m["id"] for m in data["models"]}
            self.assertEqual(len(models), group["models"])
            if group["id"] == "20261020:" + EXPANDED:
                self.assertTrue({"internlm25-7b", "internlm25-7b-official2024"} <= models)
            for model in data["models"]:
                for blind, run_id, answers in ((False, model["run"], model["answers"]),
                                               (True, model["blind_run"], model["blind"])):
                    with self.subTest(group=group["id"], model=model["id"], blind=blind):
                        self._check_run(index, group, model["id"], questions, blind, run_id, answers)
        self.assertFalse(index)

    def _check_run(self, index, group, model_id, questions, blind, run_id, answers):
        self.assertEqual(len(answers), group["n"])
        if run_id is None:
            self.assertTrue(blind)
            self.assertEqual(answers, [None] * group["n"])
            return
        day, run = index.pop(run_id)
        self.assertEqual((day, run["bank_id"], run["model_id"]),
                         (group["day"], group["bank"], model_id))
        self.assertEqual(run["mode"], "no_context" if blind else "with_context")
        expected = 80 if blind and group["id"].endswith(EXPANDED) else group["n"]
        self.assertEqual(run["calls"], expected)
        original = json.loads((ROOT / run["source"]).read_bytes())
        rows = {(r["article_id"], r["question_id"]): r for r in original["results"]}
        for q, a in zip(questions, answers, strict=True):
            r = rows.pop((q["article"], q["id"]), None)
            if r is None:
                self.assertTrue(blind)
                self.assertIsNone(a)
                continue
            self.assertEqual((q["lang"], q["kind"], q["prompt"], q["title"]),
                             (r["language"], r["kind"], r["prompt"], r["article_title"]))
            evidence = None if blind or r["kind"] == "unanswerable" else r["metrics"]["evidence_exact"]
            self.assertEqual((a["attempt"], a["correct"], a["error"], a["evidence_correct"]),
                             (r["attempt_id"], r["metrics"]["answer_correct"], r["error"], evidence))
            if r["error"] and "未返回有效JSON" in r["error"]:
                self.assertIsNone(a["abstain"])
                self.assertFalse(a["answer"])
        self.assertFalse(rows)

    def test_invalid_cohorts_do_not_select_an_unrelated_run(self):
        for value in ("../output", "20261026:" + EXPANDED, "20261025:dev-expanded-20261020:80"):
            with self.subTest(value=value), self.assertRaises(KeyError):
                ability_data(ROOT, value)

    def test_reordered_rows_align_but_different_conditions_cannot_be_paired(self):
        # Change only freshly loaded copies. All archive files remain read-only.
        cohort = "20261020:dev-pilot-v2:16"
        expected = ability_data(ROOT, cohort)
        control = expected["models"][0]["blind_run"]
        load = reading_history.archived_run
        modified = load(ROOT, control)
        modified["results"].reverse()

        def read(root, run_id):
            return modified if run_id == control else load(root, run_id)

        with patch.object(reading_history, "archived_run", side_effect=read):
            self.assertEqual(ability_data(ROOT, cohort), expected)
            modified["config"]["temperature"] += 1
            with self.assertRaises(ValueError):
                ability_data(ROOT, cohort)
            modified["config"]["temperature"] -= 1
            modified["results"][0] = modified["results"][1]
            with self.assertRaises(ValueError):
                ability_data(ROOT, cohort)
