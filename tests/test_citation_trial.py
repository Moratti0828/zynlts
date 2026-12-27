import copy
import json
import unittest
from unittest.mock import Mock

from scripts import citation_trial as ct
from scripts import paired_pilot as pilot


class CitationTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header, cls.jobs = ct.plan()

    def test_payloads_differ_only_in_visible_ids_and_do_not_mutate_default(self):
        self.assertFalse(set(ct.ARTICLES) & set(pilot.ARTICLES))
        self.assertEqual(len(self.jobs), 64)
        original = copy.deepcopy(ct.runner.SCHEMA)
        for i in range(0, 64, 2):
            sent = {}
            for identity, article, q, prompt in self.jobs[i:i+2]:
                api = Mock()
                api.request_json.return_value = {"response": "{}"}
                ct.generate(dict(provider="ollama", base_url="local", model=pilot.MODEL), prompt,
                            {"rendered_prompt": json.dumps(prompt)}, api, identity, article)
                sent[identity["arm"]] = api.request_json.call_args.args[1]
            self.assertEqual(sent["A"]["format"], original)
            enum = sent["B"]["format"]["properties"]["evidence_ids"]["items"].pop("enum")
            self.assertEqual(enum, [p["id"] for p in article["paragraphs"]])
            self.assertEqual(sent["A"], sent["B"])
        self.assertEqual(ct.runner.SCHEMA, original)

    def test_reject_invalid_or_unsupported_constraints(self):
        for value in ([], ["p", "p"], [1], [" p"], [""], "p"):
            with self.assertRaises(ValueError):
                ct.runner.citation_schema(value)
        with self.assertRaises(ValueError):
            ct.runner.call_model({"provider":"ollama"}, [], {}, {}, None, allowed_evidence_ids=["p"])

    def test_unknown_and_wrong_but_allowed_citations_remain_failures(self):
        _, a, q, _ = self.jobs[0]
        right = q["evidence_sets"][0]
        def grade(evidence):
            raw = json.dumps(dict(answer="1", unit="", evidence_ids=evidence, abstain=False, confidence=.5))
            return ct.score(a, q, raw)
        self.assertEqual(grade(right)["evidence_exact"], 1)
        self.assertEqual(grade(["other:p999"])["unknown_id"], 1)
        self.assertEqual(grade(["other:p999"])["evidence_exact"], 0)
        self.assertEqual(grade([])["evidence_exact"], 0)
        self.assertEqual(ct.score(a, q, "{}")["error"], True)

    def test_no_adoption_on_missing_joint_improvement_or_any_regression(self):
        rows = [dict(i, score=ct.score(a, q, "{}"), elapsed_s=1) for i,a,q,_ in self.jobs]
        self.assertEqual(ct.summarize(rows)["decision"], "keep_baseline")
        rows[1]["score"].update(evidence_exact=1, error=False)
        self.assertEqual(ct.summarize(rows)["decision"], "keep_baseline")
        rows[1]["score"].update(joint=1, correct=1)
        self.assertEqual(ct.summarize(rows)["decision"], "continue_dev")
        for r in rows:
            if r["arm"] == "A" and r["kind"] == "unanswerable":
                r["score"].update(correct=1, refused_correctly=1, error=False)
                break
        self.assertEqual(ct.summarize(rows)["decision"], "keep_baseline")
