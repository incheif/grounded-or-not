import json
import subprocess
import sys
import unittest
from http import HTTPStatus
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

from checker import ROOT, check, read_examples
from semantic import semantic_available
from server import Handler, MAX_REQUEST_BYTES


EXAMPLES = read_examples()
POLICY = EXAMPLES["reference"]
ANSWERS = {case["id"]: case["answer"] for case in EXAMPLES["cases"]}
RETURN_RULE = "Unopened items can be returned within 30 days of delivery."
PROOF_RULE = "Proof of purchase is required for all returns."
REFUND_RULE = "Refunds are issued to the original payment method."


class CheckerTests(unittest.TestCase):
    def test_all_examples(self):
        expected_evidence = {
            "supported": [RETURN_RULE, PROOF_RULE],
            "unsupported": [None, None],
            "mixed": [RETURN_RULE, None, REFUND_RULE],
            "contradiction": [None],
            "off-topic": [None],
            "paraphrase": [None],
        }
        self.assertEqual(ANSWERS.keys(), expected_evidence.keys())
        modes = (False, True) if semantic_available() else (False,)
        for use_semantic in modes:
            for case, evidence in expected_evidence.items():
                with self.subTest(case=case, use_semantic=use_semantic):
                    if use_semantic and case == "paraphrase":
                        evidence = [REFUND_RULE]
                    results = check(POLICY, ANSWERS[case], use_semantic=use_semantic)
                    self.assertEqual(
                        [(result["verdict"], result["evidence"]) for result in results],
                        [("supported" if quote else "unsupported", quote) for quote in evidence],
                    )

    def test_conditions_numbers_and_negation_are_significant(self):
        claims = [
            "Items can be returned within 30 days of delivery.",
            "Unopened items can be returned within 30.5 days of delivery.",
            "Unopened items can be returned within 30 days of purchase.",
            "Unopened items can't be returned within 30 days of delivery.",
            "Unopened items can be returned within 30 days of delivery with free shipping.",
        ]
        for claim in claims:
            with self.subTest(claim=claim):
                self.assertEqual(check(POLICY, claim), [{
                    "claim": claim, "verdict": "unsupported", "evidence": None,
                }])

    def test_formatting_and_first_evidence(self):
        policy = f"- {RETURN_RULE}\r\n- {RETURN_RULE.upper()}\r\n- {REFUND_RULE}"
        claim = "UNOPENED items   can be returned within 30 days of\ndelivery"
        results = check(policy, f"1. {claim}\n2) {REFUND_RULE}")
        self.assertEqual(results, [
            {"claim": claim, "verdict": "supported", "evidence": RETURN_RULE},
            {"claim": REFUND_RULE, "verdict": "supported", "evidence": REFUND_RULE},
        ])

    def test_empty_and_question_inputs(self):
        self.assertEqual(check(POLICY, "  \n\n "), [])
        self.assertEqual(check("", RETURN_RULE)[0]["verdict"], "unsupported")
        question = "Unopened items can be returned within 30 days of delivery?"
        self.assertEqual(check(POLICY, question)[0]["verdict"], "unsupported")
        self.assertEqual(check(question, question)[0]["verdict"], "unsupported")

    def test_expanded_policy_distinguishes_refund_and_return_deadlines(self):
        refund_rule = "Refunds are processed within five business days after the returned item is received."
        results = check(POLICY, f"Refunds.\n\n{refund_rule}\n"
                        "Refunds are processed within five business days of delivery.")
        self.assertEqual([result["evidence"] for result in results], [None, refund_rule, None])

    def test_reference_headings_do_not_require_blank_lines(self):
        reference = f"## Eligibility\r\n{RETURN_RULE}"
        self.assertEqual(check(reference, RETURN_RULE)[0]["evidence"], RETURN_RULE)

    def test_cli_example(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "checker.py"), "--example", "mixed"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        results = json.loads(completed.stdout)
        self.assertEqual([item["verdict"] for item in results], [
            "supported", "unsupported", "supported",
        ])


@unittest.skipUnless(semantic_available(), "local paraphrase model is not installed")
class SemanticTests(unittest.TestCase):
    def test_paraphrases_keep_original_evidence(self):
        examples = [
            ("not opened items can be returned within 30 days of delivery.", RETURN_RULE),
            (ANSWERS["paraphrase"], REFUND_RULE),
            ("You need proof of purchase for every return.", PROOF_RULE),
        ]
        for claim, evidence in examples:
            with self.subTest(claim=claim):
                self.assertEqual(check(POLICY, claim), [{
                    "claim": claim, "verdict": "supported", "evidence": evidence,
                }])

    def test_near_matches_and_invented_claims(self):
        claims = [
            "Items can be returned within 30 days of delivery.",
            "Unopened items can be returned within 30 days of purchase.",
            "Unopened items can't be returned within 30 days of delivery.",
            "Unopened items can be returned within 60 days of delivery.",
            "Final-sale items can be returned.",
            "Refunds may be paid out as store credit.",
        ]
        for claim in claims:
            with self.subTest(claim=claim):
                self.assertEqual(check(POLICY, claim)[0]["verdict"], "unsupported")


class QuietHandler(Handler):
    def log_message(self, format, *args):
        pass


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.port = server.server_port
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(method, path, body, headers or {})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_examples_and_check_use_shared_fixtures(self):
        status, examples = self.request("GET", "/api/examples")
        self.assertEqual(status, HTTPStatus.OK)
        self.assertIsInstance(examples.pop("semanticEnabled"), bool)
        self.assertEqual(examples, EXAMPLES)
        status, response = self.request("POST", "/api/check", json.dumps({
            "reference": examples["reference"], "answer": ANSWERS["mixed"],
        }), {"Content-Type": "application/json"})
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(response["results"], check(POLICY, ANSWERS["mixed"]))

    def test_invalid_requests(self):
        bad_bodies = ["{", "[]", '{"reference":"  ","answer":"x"}', '{"reference":"x","answer":4}']
        for body in bad_bodies:
            with self.subTest(body=body):
                status, response = self.request("POST", "/api/check", body)
                self.assertEqual(status, HTTPStatus.BAD_REQUEST)
                self.assertTrue(response["error"])

    def test_size_limit(self):
        status, _ = self.request("POST", "/api/check", headers={
            "Content-Length": str(MAX_REQUEST_BYTES + 1),
        })
        self.assertEqual(status, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)


if __name__ == "__main__":
    unittest.main()
