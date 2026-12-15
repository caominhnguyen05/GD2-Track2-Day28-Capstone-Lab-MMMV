"""Hybrid re-ranking for search_documents: dense score plus phrase overlap with title and content."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services"))

try:
    import fastapi, httpx, prometheus_client  # noqa: F401  (third-party deps of common)
except ImportError as error:  # pragma: no cover
    raise unittest.SkipTest(f"services requirements missing: {error}")
import common


def point(doc_id, score, title, content=""):
    return {"score": score, "payload": {"doc_id": doc_id, "title": title, "content": content}}


class Rerank(unittest.TestCase):
    def test_title_phrase_beats_slightly_higher_dense_score(self):
        points = [point("DOC-OPS-03", 0.26, "Ca trực", "Bàn giao ca phải ghi tình trạng kết nối."),
                  point("DOC-CREDIT-02", 0.15, "Trần hạn mức theo phân khúc", "Trần tín dụng SME là 400.000.000 VND.")]
        ranked = common.rerank("trần hạn mức theo phân khúc", points, top_k=2)
        self.assertEqual([p["doc_id"] for p in ranked], ["DOC-CREDIT-02", "DOC-OPS-03"])

    def test_dense_order_kept_without_word_overlap(self):
        points = [point("DOC-A", 0.6, "Alpha"), point("DOC-B", 0.5, "Beta"), point("DOC-C", 0.4, "Gamma")]
        self.assertEqual([p["doc_id"] for p in common.rerank("xyz", points, top_k=2)], ["DOC-A", "DOC-B"])

    def test_returns_payloads_and_handles_empty_query(self):
        points = [point("DOC-A", 0.6, "Alpha")]
        self.assertEqual(common.rerank("", points, top_k=5), [points[0]["payload"]])
        self.assertEqual(common.rerank("alpha", [], top_k=5), [])


if __name__ == "__main__":
    unittest.main()
