"""A replacement run must preserve receipts and cannot hide missing spends."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import conformance


class InstanceReplacementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.context = patch.object(conformance, "ROOT", str(self.root))
        self.context.start()
        self.addCleanup(self.context.stop)
        self.old = conformance.INSTANCE_RUNS + "/dated/gen/chunk-00000.manifest.json"
        self.new = "corpus/instances/teranode/gen/chunk-00000.manifest.json"
        self.receipt = {
            "corpus": {"path": "corpus/gen/gen.jsonl", "manifest_count": 2, "run_from": 0, "run_count": 2},
            "counts": {p: {"entries": 2, "agreeing": 2, "disagreeing": 0, "undecided": 0, "unfundable": 0, "no_reference": 0} for p in ("block", "mempool")},
            "instance": {"tag": "v0.16.0", "commit": "fixture", "binary_sha256": "binary", "native_client_sha256": "client", "host": "box", "settings_hash": "settings", "settings": {}},
            "paths": {"block": "validator call", "mempool": "RPC submission"},
            "mapping": {"regtest": {"genesis": 100, "chronicle": 200, "coinbase_maturity": 100}, "basis": "fixture"},
            "initial_tip": {"blocks": 200}, "final_tip": {"blocks": 201},
            "undecided": [], "unfundable": [],
        }
        self.write(self.old, self.receipt)
        self.original = (self.root / self.old).read_bytes()
        self.replacement = copy.deepcopy(self.receipt)
        self.replacement["corpus"].update(manifest_count=3, run_count=3)
        for counts in self.replacement["counts"].values():
            counts.update(entries=3, agreeing=3)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) + "\n")

    def index(self):
        self.write(self.new, self.replacement)
        self.write(conformance.INSTANCE_REPLACEMENTS, {
            "record": "docs/records/dated-measurement.md",
            "replacements": {self.old: {
                "file": self.new,
                "superseded_sha256": hashlib.sha256(self.original).hexdigest(),
                "sha256": hashlib.sha256((self.root / self.new).read_bytes()).hexdigest(),
            }},
        })

    def test_existing_runs_need_no_index(self):
        refusals = []
        files, record = conformance.instance_manifest_files(refusals)
        self.assertEqual(files, [str(self.root / self.old)])
        self.assertIsNone(record)
        self.assertEqual(refusals, [])

    def test_report_uses_complete_replacement_and_preserves_other_runs(self):
        flow = copy.deepcopy(self.receipt)
        flow["corpus"]["path"] = "corpus/flow/cases.jsonl"
        self.write(conformance.INSTANCE_RUNS + "/dated/flow/chunk-00000.manifest.json", flow)
        self.index()
        refusals = []
        report = "\n".join(conformance.instance_section(refusals))
        self.assertEqual(refusals, [])
        self.assertIn("| `corpus/gen` | 3 |", report)
        self.assertIn("| `block` | 3 | 0 | 0 | 0 |", report)
        self.assertIn("| `corpus/flow` | 2 |", report)
        self.assertIn("dated-measurement.md", report)
        self.assertEqual((self.root / self.old).read_bytes(), self.original)

    def test_changed_replacement_receipt_is_refused(self):
        self.index()
        self.replacement["counts"]["block"]["agreeing"] = 0
        self.write(self.new, self.replacement)
        refusals = []
        self.assertEqual(conformance.instance_section(refusals), [])
        self.assertIn("sha256", " ".join(refusals))

    def test_changed_superseded_receipt_is_refused(self):
        self.index()
        self.receipt["counts"]["block"]["agreeing"] = 0
        self.write(self.old, self.receipt)
        refusals = []
        self.assertEqual(conformance.instance_section(refusals), [])
        self.assertIn("sha256", " ".join(refusals))

    def test_another_corpus_is_refused(self):
        self.replacement["corpus"]["path"] = "corpus/flow/cases.jsonl"
        self.index()
        refusals = []
        self.assertEqual(conformance.instance_section(refusals), [])
        self.assertIn("another corpus", " ".join(refusals))

    def test_a_run_missing_an_entry_is_refused(self):
        self.replacement["corpus"].update(run_from=1, run_count=2)
        self.index()
        refusals = []
        conformance.instance_section(refusals)
        self.assertIn("gap or overlap", " ".join(refusals))


class SpliceTests(unittest.TestCase):
    PAGE = ("intro a at old\n\n### a\n\n| c |\n|---|\n| old |\n\n### b\n\n| c |\n|---|\n| kept |\n\n"
            "### a (2 class rows)\n\n| class |\n|---|\n| gone |\n| stays |\n\n## 3\n\n| a | 0 | 0 | 0 | 2 |\n| b | 1 | 0 | 0 | 0 |\n")
    REPORT = ("intro\n\n### a\n\n| c |\n|---|\n| new |\n\n### b\n\n| c |\n|---|\n| other |\n\n"
              "### a (1 class rows)\n\n| class |\n|---|\n| stays |\n\n## 3\n\n| a | 0 | 0 | 0 | 1 |\n| b | 9 | 0 | 0 | 0 |\n")

    def test_one_implementation_rewritten_the_rest_kept(self):
        once = conformance.splice(self.PAGE, self.REPORT, "a", "abc", "2026-12-28")
        self.assertIn("### a (1 class rows)", once)
        self.assertIn("| new |", once)
        self.assertIn("| kept |", once)
        self.assertIn("| a | 0 | 0 | 0 | 1 |\n| b | 1 | 0 | 0 | 0 |", once)
        for gone in ("| old |", "| gone |", "| other |"):
            self.assertNotIn(gone, once)
        self.assertEqual(conformance.splice(once, self.REPORT, "a", "abc", "2026-12-28"), once)

    CPP = ("| file | entries | bsv-rs: agree | sv-node: agree |\n|---|---|---|---|\n| `x` | 9 | {} | {} |\n| the family | 9 | {} | {} |\n\n"
           "(Counts. {} `x` ends it.)\n")
    OLD_SCOPE = "bsv-rs refuses a word without SIGHASH_FORKID, GENESIS or UTXO_AFTER_GENESIS, whose word the crate judges."

    def test_the_cpp_table_changes_in_one_implementation_s_cells_alone(self):
        page = self.CPP.format("1 · 2", "3 · 4", "1 · 2", "3 · 4", self.OLD_SCOPE)
        report = self.CPP.format("5 · 6", "7 · 8", "5 · 6", "7 · 8", conformance.CPP_SCOPE)
        once = conformance.splice_cpp(page, report, "bsv-rs", "abc", "2026-12-28")
        self.assertEqual(once, "(bsv-rs's cells of this table were written again on 2026-12-28 at the commit `abc`.)\n\n"
                         + self.CPP.format("5 · 6", "3 · 4", "5 · 6", "3 · 4", conformance.CPP_SCOPE))
        self.assertEqual(conformance.splice_cpp(once, report, "bsv-rs", "abc", "2026-12-28"), once)
        self.assertEqual(conformance.splice_cpp(page, report, "go-sdk", "abc", "2026-12-28"), page)
        with self.assertRaises(SystemExit):
            conformance.splice_cpp(page.replace("| `x` |", "| `y` |"), report, "bsv-rs", "abc", "2026-12-28")

    def test_the_withheld_entries_are_named_and_the_line_is_replaced(self):
        line = conformance.not_run({"gen": {"entries": 1157, "withheld_entries": 150}, "seed": {"entries": 9}})[0]
        self.assertIn("150 of the 1157 entries of `corpus/gen`, so its rows add up to 1007", line)
        report = self.REPORT.replace("### a\n\n", f"### a\n\n{line}\n\n", 1)
        once = conformance.splice(self.PAGE, report, "a", "abc", "2026-12-28")
        self.assertEqual(once.count(line), 1)
        self.assertEqual(conformance.splice(once, report, "a", "abc", "2026-12-28"), once)


if __name__ == "__main__":
    unittest.main()
