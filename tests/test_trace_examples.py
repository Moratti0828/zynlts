"""No inference or historical builder writes."""
import unittest

from scripts import trace_examples as examples


class ExampleTrace(unittest.TestCase):
    def test_source_trace_reaches_both_orderings_and_decisions(self):
        report = examples.trace()
        self.assertEqual((report["raw_files_verified"], report["pairs"], report["responses"],
                          report["evidence_chains"]), (4, 32, 64, 27))
        self.assertFalse(report["formal"])
        rice, nasa, *_ = report["details"].values()
        self.assertEqual(rice["table_check"], "740.4 - 688.6 = 51.8 万吨")
        q = rice["questions"]["q02"]
        self.assertEqual(q["source_sets"], [[list(range(6, 41))]])
        self.assertEqual([q["rows"][arm]["line"] for arm in "AB"], [4, 3])
        q = nasa["questions"]["q01"]
        self.assertEqual(q["source_sets"], [[[2]]])
        self.assertEqual([q["rows"][arm]["line"] for arm in "AB"], [17, 18])
        self.assertEqual([q["rows"][arm]["score"]["joint"] for arm in "AB"], [0, 1])
        self.assertEqual(nasa["questions"]["q02"]["source_sets"], [[[1]], [[2]]])
        self.assertEqual(nasa["questions"]["q08"]["source_sets"], [])

    def test_same_text_cannot_hide_a_swapped_index_or_a_missing_end(self):
        paragraph = {"id": "x:p001", "text": "same", "source_paragraph_indexes_1_based": [2]}
        article = {"id": "x", "paragraphs": [paragraph]}
        with self.assertRaisesRegex(ValueError, "paragraph mismatch"):
            examples.segments(article, "same\n\nsame", {"end": 1})
        paragraph["source_paragraph_indexes_1_based"] = [1]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            examples.segments(article, "same\n\nsame", {})

    def test_text_order_matters_and_script_body_cannot_supply_evidence(self):
        sample = {"source_cluster_id": "test", "paragraphs": [{"text": "one"}, {"text": "two"}]}
        examples.match_nodes("<p> o<b>ne</b></p><p>two</p>", sample)
        for html in ("<p>two</p><p>one</p>", "<p>one</p><script>two</script>"):
            with self.assertRaisesRegex(ValueError, "out of order"):
                examples.match_nodes(html, sample)

    def test_checked_answer_requires_source_operands_even_when_difference_matches(self):
        table = [""] * 6 + [" |产量（万吨）", "湖 南 | | | 5", "江 西 | | | 2"]
        question = {"unit": "万吨", "value": "3", "operation": {"operands": ["8", "5"]}}
        with self.assertRaisesRegex(ValueError, "calculation mismatch"):
            examples.verify_rice(table, question)
