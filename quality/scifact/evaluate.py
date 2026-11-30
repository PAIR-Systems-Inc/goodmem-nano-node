"""Evaluate dense and lexical retrieval on the BEIR SciFact test archive."""
import argparse
import collections
import csv
import hashlib
import io
import json
import math
import os
import re
import sqlite3
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import psycopg

archive = Path("scifact.zip")
assert hashlib.md5(archive.read_bytes()).hexdigest() == "5f7d1de60b170fc8027bb7898e2efca1"
with zipfile.ZipFile(archive) as z:
    def records(name):
        return [json.loads(line) for line in z.read("scifact/" + name).splitlines()]
    corpus = records("corpus.jsonl")
    queries = {row["_id"]: row["text"] for row in records("queries.jsonl")}
    qrels = collections.defaultdict(dict)
    for row in csv.DictReader(io.StringIO(z.read("scifact/qrels/test.tsv").decode()), delimiter="\t"):
        if int(row["score"]) > 0:
            qrels[row["query-id"]][row["corpus-id"]] = int(row["score"])

ids = [d["_id"] for d in corpus]
texts = [f'{d["title"]} {d["text"]}' for d in corpus]
questions = [queries[q] for q in qrels]
truth = list(qrels.values())
assert (len(ids), len(truth)) == (5183, 300)
discounts = 1 / np.log2(np.arange(2, 12))
def evaluate(rankings):
    ndcg, hits, first = [], 0, 0
    for ranking, labels in zip(rankings, truth, strict=True):
        gains = [labels.get(ids[i], 0) for i in ranking]
        ideal = sorted(labels.values(), reverse=True)[:10]
        ndcg.append(np.dot(gains, discounts[:len(gains)]) / np.dot(ideal, discounts[:len(ideal)]))
        hits += int(any(gains))
        first += int(bool(gains and gains[0]))
    return {"top1_hits": first, "top10_hits": hits, "ndcg10": round(float(np.mean(ndcg)), 5)}

def dense(port):
    vectors = []
    all_texts = texts + questions
    for start in range(0, len(all_texts), 16):
        batch = all_texts[start:start+16]
        req = urllib.request.Request(f"http://127.0.0.1:{port}/embed", data=json.dumps({"inputs": batch}).encode(), headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=120) as response:
            block = json.load(response)
        assert len(block) == len(batch)
        vectors.extend(block)
    v = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(v, axis=1, keepdims=True)
    assert np.isfinite(v).all() and np.all(norms > 0)
    v /= norms
    scores = v[len(ids):] @ v[:len(ids)].T
    return np.argsort(-scores, axis=1, kind="stable")[:, :10]

def lexical():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE docs USING fts5(body, tokenize='porter unicode61')")
    db.executemany("INSERT INTO docs(rowid,body) VALUES (?,?)", enumerate(texts, 1))
    rankings = []
    for q in questions:
        terms = dict.fromkeys(re.findall(r"[^\W_]+", q.lower()))
        expr = " OR ".join(f'"{t}"' for t in terms)
        rows = db.execute("SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY rank, rowid LIMIT 10", (expr,))
        rankings.append([i-1 for i, in rows])
    return rankings

def postgres_lexical():
    rankings = []
    with psycopg.connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE scifact_docs (ordinal integer PRIMARY KEY, body text)")
        with cur.copy("COPY scifact_docs (ordinal, body) FROM STDIN") as writer:
            for ordinal, body in enumerate(texts):
                writer.write_row((ordinal, body))
        cur.execute("""
            ALTER TABLE scifact_docs ADD COLUMN terms tsvector
            GENERATED ALWAYS AS (to_tsvector('english', body)) STORED
        """)
        cur.execute("CREATE INDEX ON scifact_docs USING gin (terms)")
        cur.execute("ANALYZE scifact_docs")
        for question in questions:
            cur.execute("""
                WITH query AS (
                    SELECT string_agg(array_to_tsvector(ARRAY[term])::text, ' | ')::tsquery AS q
                    FROM unnest(tsvector_to_array(to_tsvector('english', %s))) AS t(term)
                )
                SELECT ordinal FROM scifact_docs CROSS JOIN query
                WHERE terms @@ q
                ORDER BY ts_rank(terms, q) DESC, ordinal
                LIMIT 10
            """, (question,))
            rankings.append([ordinal for ordinal, in cur.fetchall()])
    return rankings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--postgres-only", action="store_true", help="Run only the tsvector baseline")
    args = parser.parse_args()
    result = {"PostgreSQL tsvector": evaluate(postgres_lexical())}
    if args.postgres_only:
        print(json.dumps(result, indent=2))
        raise SystemExit(0)
    with ThreadPoolExecutor(max_workers=2) as pool:
        models = {k: pool.submit(dense, port) for k,port in [("Potion",int(os.getenv("POTION_PORT",35981))),("MiniLM",int(os.getenv("MINILM_PORT",35982)))]}
        baseline = lexical()
        result["SQLite FTS5 BM25"] = evaluate(baseline)
        for k,f in models.items():
            ranked = f.result()
            result[k] = evaluate(ranked)
            if k == "Potion":
                counts = collections.Counter()
                for dense_hits, lexical_hits, relevant in zip(ranked, baseline, truth, strict=True):
                    dense_found = any(ids[i] in relevant for i in dense_hits)
                    lexical_found = any(ids[i] in relevant for i in lexical_hits)
                    label = ("both" if lexical_found else "potion_only") if dense_found else ("bm25_only" if lexical_found else "neither")
                    counts[label] += 1
                result["top10_overlap"] = dict(counts)
    # All scores tied: uniform tie-breaking gives the exact expected hit counts.
    result["zero_expected"] = {
        "top1_hits": sum(len(t)/len(ids) for t in truth),
        "top10_hits": sum(1 - math.prod(1-len(t)/(len(ids)-i) for i in range(10)) for t in truth),
        "ndcg10": float(np.mean([sum(t.values()) / len(ids) * sum(discounts) /
                                np.dot(sorted(t.values(),reverse=True)[:10], discounts[:min(10,len(t))]) for t in truth]))
    }
    print(json.dumps(result, indent=2))
