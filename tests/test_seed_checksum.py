import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate import generate
import runtime


class SeedChecksum(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.meta = generate(28, self.path)
        patcher = patch.object(runtime, "DATA", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.queries = []

    def run_seed(self, stored):
        def sql(query, db="capstone"):
            self.queries.append(query)
            return stored if query.startswith("SELECT seed") else ""
        with patch.object(runtime, "sql", sql):
            runtime.seed()

    def legacy_crlf_checksum(self):
        # Reproduce what generate.py before 69eb5f1 wrote on Windows: CRLF documents.json and manifest.json.
        docs = (self.path / "documents.json").read_text(encoding="utf-8").replace("\n", "\r\n")
        meta = dict(self.meta, sha256=dict(self.meta["sha256"], **{"documents.json": hashlib.sha256(docs.encode()).hexdigest()}))
        return hashlib.sha256((json.dumps(meta, indent=2) + "\n").replace("\n", "\r\n").encode()).hexdigest()

    def test_checksum_ignores_documents(self):
        before = runtime.data_checksum(self.meta)
        changed = dict(self.meta, sha256=dict(self.meta["sha256"], **{"documents.json": "0" * 64}))
        self.assertEqual(before, runtime.data_checksum(changed))

    def test_current_checksum_keeps_data(self):
        self.run_seed(f"28|{runtime.data_checksum(self.meta)}")
        self.assertEqual(len(self.queries), 1)

    def test_legacy_lf_and_crlf_checksums_are_upgraded(self):
        lf = hashlib.sha256((self.path / "manifest.json").read_bytes()).hexdigest()
        for legacy in (lf, self.legacy_crlf_checksum()):
            self.queries = []
            self.run_seed(f"28|{legacy}")
            self.assertEqual(len(self.queries), 2)
            self.assertIn(runtime.data_checksum(self.meta), self.queries[1])
            self.assertIn(legacy, self.queries[1])

    def test_different_seed_or_data_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "Seed changed"):
            self.run_seed(f"29|{runtime.data_checksum(self.meta)}")
        with self.assertRaisesRegex(RuntimeError, "Seed data changed"):
            self.run_seed("28|" + "f" * 64)


if __name__ == "__main__":
    unittest.main()
