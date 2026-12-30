"""Serve verified views through the existing token-protected API in an isolated process."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from backend import server


class ComparisonHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.addClassCleanup(cls.web.server_close)
        cls.thread = threading.Thread(target=cls.web.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.thread.join, 3)
        cls.addClassCleanup(cls.web.shutdown)

    def request(self, path, *, token=True):
        client = HTTPConnection(*self.web.server_address, timeout=8)
        try:
            with patch.object(server, "TOKEN", "fixture"):
                client.request("GET", path, headers={"Authorization":"Bearer fixture"} if token else {})
                res = client.getresponse()
                return res.status, res.headers, res.read()
        finally:
            client.close()

    def test_history_tracks_live_runs_separately_and_checks_archive_ids(self):
        from backend.history import read_record
        path = "/api/history"
        self.assertEqual(self.request(path, token=False)[0], 401)
        saved = read_record(server.ROOT, "run-3933bc890c13")
        live = dict(saved, id="run-ffffffffffff")
        with patch.object(server, "all_objects", return_value=[saved, live, live]):
            status, headers, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        data = json.loads(body)
        self.assertEqual(data["totals"], {"studies": 4, "matrix_runs": 51, "october": 3926,
                                          "december": 128, "calls": 4054})
        self.assertEqual([r["id"] for r in data["local"]], [live["id"]])
        self.assertEqual(data["local"][0]["recorded"], len(live["results"]))
        self.assertEqual(sum(r["recorded"] for r in data["early"]), 82)
        archived = data["early"] + data["demos"] + [r for g in data["rounds"] for r in g["runs"]]
        self.assertEqual(len(set(r["id"] for r in archived)), 63)
        for row in (archived[0], data["demos"][0], archived[-1]):
            detail = path + "/" + row["id"]
            self.assertEqual(self.request(detail, token=False)[0], 401)
            code, _, payload = self.request(detail)
            self.assertEqual(code, 200)
            run = json.loads(payload)
            self.assertEqual(run["id"], row["id"])
            self.assertEqual(len(run["results"]), row.get("calls", row.get("recorded")))
        for rid in ("../output", "run-000000000000", live["id"]):
            self.assertEqual(self.request(path + "/" + rid)[0], 404)
        with patch("backend.history.october", side_effect=ValueError("PRIVATE_PATH")), \
                patch.object(server, "all_objects", return_value=[]):
            code, _, payload = self.request(path)
            self.assertEqual(code, 409)
            self.assertNotIn(b"PRIVATE_PATH", payload)

    def test_abilities_loads_selected_archives_only_with_credentials(self):
        path = "/api/history/abilities"
        with patch("backend.abilities.ability_data", side_effect=AssertionError) as opened:
            self.assertEqual(self.request(path, token=False)[0], 401)
            opened.assert_not_called()
        first = "20261020:dev-expanded-20261020:160"
        latest = "20261025:dev-expanded-20261020:160"
        for query, cohort, count in (("", latest, 3), ("?" + urlencode({"cohort": first}), first, 8)):
            with self.subTest(cohort=cohort):
                code, headers, body = self.request(path + query)
                self.assertEqual(code, 200)
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertIn("application/json", headers["Content-Type"])
                data = json.loads(body)
                self.assertEqual(data["cohort"], cohort)
                self.assertIn(cohort, [g["id"] for g in data["groups"]])
                self.assertEqual(len(data["questions"]), 160)
                self.assertEqual(len(data["models"]), count)

    def test_abilities_rejects_unknown_groups_and_redacts_archive_errors(self):
        path = "/api/history/abilities"
        for cohort in ("20261025:dev-expanded-20261020:999", "../output"):
            self.assertEqual(self.request(path + "?" + urlencode({"cohort": cohort}))[0], 404)
        with patch("backend.abilities.ability_data", side_effect=ValueError("PRIVATE_PATH")):
            status, _, body = self.request(path)
            self.assertEqual(status, 409)
            self.assertNotIn(b"PRIVATE_PATH", body)

    def test_ability_assets_available_to_the_public_shell(self):
        status, _, html = self.request("/", token=False)
        self.assertEqual(status, 200)
        for name, mime in (("abilities.js", "javascript"), ("abilities.css", "text/css"),
                           ("large-study.js", "javascript"), ("live-charts.js", "javascript"), ("live-charts.css", "text/css")):
            self.assertIn(("/" + name).encode(), html)
            status, headers, content = self.request("/" + name, token=False)
            self.assertEqual(status, 200)
            self.assertIn(mime, headers["Content-Type"])
            self.assertEqual(content, (server.ROOT / "frontend" / name).read_bytes())

    def test_shell_without_token_does_not_contain_results(self):
        status, headers, html = self.request("/comparisons?study=dev-pair-01", token=False)
        self.assertEqual(status, 200)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertIn(b'__PAIR_DATA__', html)
        self.assertNotIn(b'rows_sha256', html)
        for path in ("/paired-loader.js", "/paired-view.js", "/history.js"):
            status, headers, _ = self.request(path, token=False)
            self.assertEqual(status, 200)
            self.assertIn("javascript", headers["Content-Type"])

    def test_denies_untrusted_paths_and_checks_credentials_before_opening_files(self):
        with patch("scripts.render_paired_pilot.build_data", side_effect=AssertionError):
            self.assertEqual(self.request("/api/archive/paired/dev-pair-01", token=False)[0], 401)
            for value in ("private", "dev-pair-01/other", "../../var", "dev-id-02.json"):
                self.assertEqual(self.request("/api/archive/paired/"+value)[0], 404)

    def test_date_evidence_is_bound_to_saved_sources_and_read_only(self):
        path = "/api/corpus-workspace/date-checks"
        self.assertEqual(self.request(path, token=False)[0], 401)
        status, headers, body = self.request(path)
        self.assertEqual(status, 200)
        rows = json.loads(body)
        self.assertEqual(len(rows), 402)
        by_id = {r["candidate"]:r for r in rows}
        self.assertEqual(len(by_id), len(rows))
        self.assertEqual(by_id["zh-mee-6094a5339838"]["kind"], "publication")
        self.assertEqual(by_id["en-govuk-0efb1164b746"]["kind"], "explicit_first_field")
        for r in rows:
            self.assertEqual(len(r["text_sha256"]), 64)
            self.assertFalse({"questions", "text", "reviewer_id", "human_reviewed"} & set(r))
        with patch("scripts.source_dates.audit", return_value=({}, [])):
            self.assertEqual(self.request(path)[0], 409)

    def test_citation_trial_delivers_both_arms_only_after_verification(self):
        path = "/api/archive/paired/dev-id-02"
        self.assertEqual(self.request(path, token=False)[0], 401)
        status, headers, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        data = json.loads(body)
        self.assertEqual(data["design"]["protocol"], "DEV-ID-02")
        self.assertEqual(len(data["pairs"]), 32)
        self.assertFalse(data["report"]["formal"])
        self.assertEqual(data["report"]["calls"], 64)
        with patch("scripts.citation_trial.verify", side_effect=ValueError("Mismatch")):
            self.assertEqual(self.request(path)[0], 409)

    def test_verified_public_arms_and_minimal_errors(self):
        path = "/api/archive/paired/dev-pair-01"
        status, headers, body = self.request(path)
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["design"]["protocol"], "DEV-PAIR-01")
        self.assertEqual(len(data["pairs"]), 32)
        self.assertEqual(headers["Cache-Control"], "no-store")
        with patch("scripts.render_paired_pilot.build_data", side_effect=ValueError("PRIVATE_PATH")):
            status, _, body = self.request(path)
            self.assertEqual(status, 409)
            self.assertNotIn(b"PRIVATE_PATH", body)
