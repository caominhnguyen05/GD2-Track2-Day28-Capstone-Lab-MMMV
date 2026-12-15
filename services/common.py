import os
import hmac
import math
import re
import httpx
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

env = os.environ.__getitem__


def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def api():
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.get("/health")(lambda: {"status": "ok"})
    app.get("/metrics")(metrics)
    return app


def require(header, key):
    if not hmac.compare_digest(header or "", "Bearer " + env(key)):
        raise HTTPException(401, "Unauthorized")


def embed(inputs):
    res = httpx.post("http://litellm:4000/v1/embeddings", timeout=90,
                     headers={"Authorization": "Bearer " + env("EMBED_KEY")},
                     json={"model": "embed", "input": inputs}).raise_for_status().json()
    data = sorted(res["data"], key=lambda item: item["index"])
    vectors = [item["embedding"] for item in data]
    if [item["index"] for item in data] != list(range(len(inputs))) or any(
            len(v) != 384 or not all(math.isfinite(x) for x in v) for v in vectors):
        raise ValueError("Invalid embedding")
    return vectors


def qdrant(method, path="", data=None, allowed=(200,)):
    r = httpx.request(method, "http://qdrant:6333/collections/docs" + path, json=data,
                      headers={"api-key": env("QDRANT_API_KEY")}, timeout=40)
    if r.status_code not in allowed:
        r.raise_for_status()
    return r.json().get("result")


WORD = re.compile(r"\w+")
LEXICAL_WEIGHT = 0.5   # dense cosine sits around 0.0-0.75 here; a full title match adds up to 0.5


def _terms(text):
    words = WORD.findall((text or "").lower())
    return set(words) | {a + " " + b for a, b in zip(words, words[1:])}


def rerank(query, points, top_k):
    """Hybrid ranking: Qdrant dense score plus word/phrase overlap with title (x2) and content.
    MiniLM embeddings are weak on Vietnamese, so a policy whose title repeats the question can rank below
    unrelated text on dense score alone."""
    wanted = _terms(query)

    def score(point):
        if not wanted:
            return point["score"]
        payload = point["payload"]
        hits = 2 * len(wanted & _terms(payload.get("title"))) + len(wanted & _terms(payload.get("content")))
        return point["score"] + LEXICAL_WEIGHT * hits / (3 * len(wanted))

    return [p["payload"] for p in sorted(points, key=score, reverse=True)[:top_k]]
