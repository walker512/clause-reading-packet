from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from clause_packet import compile_packet

HERE = Path(__file__).resolve().parent
DEMO = json.loads((HERE / "demo.json").read_text(encoding="utf-8"))


class PacketTest(unittest.TestCase):
    def setUp(self):
        self.p = deepcopy(DEMO)

    def test_original_and_labels(self):
        result = compile_packet(self.p)
        clause = result["clauses"][0]
        cite = self.p["reviews"][0]
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(clause["original"]["quote"],cite["quote"])
        self.assertEqual(clause["original"]["kind"],"original-clause")
        self.assertEqual(clause["explanation"]["kind"],"reviewed-explanation")
        self.assertEqual(clause["examples"][0]["kind"],"illustrative-example")
        self.assertEqual(clause["original"]["source_sha256"],
                         sha256(self.p["sources"][0]["text"].encode("utf-8")).hexdigest())

    def test_changed_quote_vs_revision(self):
        self.p["sources"][0]["text"] = self.p["sources"][0]["text"].replace("三天","七天")
        self.p["sources"][0]["revision"] = "r2"
        result = compile_packet(self.p)
        self.assertEqual(result["issues"][0]["codes"],["REVISION_CHANGED","SOURCE_BYTES_CHANGED","QUOTE_CHANGED_AT_ANCHOR"])
        self.assertEqual(result["clauses"], [])
        self.assertNotIn(self.p["reviews"][0]["explanation"],json.dumps(result,ensure_ascii=False))
        self.assertNotIn(self.p["reviews"][0]["examples"][0]["text"],json.dumps(result,ensure_ascii=False))

    def test_unchanged_clause_in_changed_document(self):
        original = compile_packet(self.p)
        self.p["sources"][0]["text"] = self.p["sources"][0]["text"].replace("周六","周日")
        # This substring-only baseline accepts the outdated review.
        self.assertIn(original["clauses"][0]["original"]["quote"],self.p["sources"][0]["text"])
        updated = compile_packet(self.p)
        self.assertEqual(updated["status"],"REVIEW")
        self.assertEqual(updated["issues"][0]["codes"],["SOURCE_BYTES_CHANGED"])

    def test_revision_only_and_missing_source(self):
        self.p["sources"][0]["revision"] = "r2"
        self.assertEqual(compile_packet(self.p)["issues"][0]["codes"],["REVISION_CHANGED"])
        self.p["reviews"][0]["source_id"] = "missing-source"
        self.assertEqual(compile_packet(self.p)["issues"][0]["codes"],["MISSING_SOURCE"])

    def test_truncated_source_and_not_searching_nearby(self):
        self.p["sources"][0]["text"] = "short source"
        self.assertEqual(compile_packet(self.p)["issues"][0]["codes"],["SOURCE_BYTES_CHANGED","ANCHOR_OUTSIDE_SOURCE"])
        self.p["sources"][0]["text"] = "☆" + DEMO["sources"][0]["text"]
        self.assertIn("QUOTE_CHANGED_AT_ANCHOR",compile_packet(self.p)["issues"][0]["codes"])

    def test_unicode_exact_offsets_and_normalization(self):
        raw = "🟢a\u0301xx"
        self.p["sources"][0]["text"] = raw
        self.p["reviews"][0].update(start=1,end=3,quote="a\u0301",
                                    expected_source_sha256=sha256(raw.encode()).hexdigest())
        self.assertEqual(compile_packet(self.p)["clauses"][0]["original"]["quote"],"a\u0301")
        self.p["sources"][0]["text"] = "🟢áxx"
        self.assertIn("QUOTE_CHANGED_AT_ANCHOR",compile_packet(self.p)["issues"][0]["codes"])

    def test_duplicate_source_review_example(self):
        for scope in ("sources","reviews","examples"):
            p = deepcopy(self.p)
            target = p[scope] if scope in p else p["reviews"][0][scope]
            target.append(deepcopy(target[0]))
            with self.subTest(scope=scope),self.assertRaisesRegex(ValueError,"duplicate"):
                compile_packet(p)

    def test_mixed_result_retains_only_verified_clauses(self):
        stale = dict(self.p["reviews"][0],id="second",expected_revision="r0")
        self.p["reviews"].append(stale)
        report = compile_packet(self.p)
        self.assertEqual(report["status"],"REVIEW")
        self.assertEqual([r["id"] for r in report["clauses"]],["return-window"])
        self.assertEqual([r["id"] for r in report["issues"]],["second"])

    def test_reject_invalid_span_quote_and_text(self):
        for changes in ({"start":True},{"start":-1},{"end":16},{"end":18},{"explanation":"a\x00b"},
                        {"quote":"longer than the supplied anchor"},{"explanation":" \n"},
                        {"expected_source_sha256":"A"*64},{"explanation":"\ud800"}):
            p = deepcopy(self.p)
            p["reviews"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                compile_packet(p)

    def test_cli_normal_review_and_invalid(self):
        cmd = [sys.executable,str(HERE/"clause_packet.py")]
        p = subprocess.run(cmd+[str(HERE/"demo.json")],capture_output=True,check=True)
        self.assertEqual(json.loads(p.stdout),compile_packet(DEMO))
        self.assertIn("借出".encode("utf-8"),p.stdout)
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp)/"case.json"
            self.p["sources"][0]["revision"] = "r2"
            f.write_text(json.dumps(self.p),encoding="utf-8")
            p = subprocess.run(cmd+[str(f)],capture_output=True)
            self.assertEqual(p.returncode,1)
            self.assertEqual(json.loads(p.stdout)["status"],"REVIEW")
            for raw in ['{"version":1,"version":2}','{"bad":NaN}']:
                f.write_text(raw,encoding="utf-8")
                p = subprocess.run(cmd+[str(f)],capture_output=True)
                self.assertEqual(p.returncode,2)
                self.assertEqual(p.stdout,b"")


if __name__=="__main__":
    unittest.main()
