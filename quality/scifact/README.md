# Retrieval quality on SciFact

This test measures how well the nano-node's production encoder ranks evidence for a scientific claim. It scores all 300 test queries against all 5,183 titles and abstracts in the public BEIR SciFact corpus. Relevance comes from the dataset's test judgments. [Dataset and checksum](https://github.com/beir-cellar/beir/wiki/Datasets-available)

The Potion endpoint uses the nano-node encoder and its pinned weights. MiniLM uses all-MiniLM-L6-v2 revision c9745ed1d9f207416be6d2e6f8de32d1f16199bf with CPU Text Embeddings Inference 1.9 and its default truncation. Each document is its title followed by its abstract, encoded as one item. The dense methods rank the whole corpus by exact cosine similarity. The SQLite lexical baseline uses SQLite FTS5 BM25 with the Porter tokenizer, one full-text column, and OR queries built from the distinct terms in each claim. The zero control assigns every document the same score and reports the exact expectation over uniform random tie-breaking. The test uses host-side encoding and scoring. The separate 256 MiB benchmark covers the GoodMem service, indexing and retrieval on two short notes.

The PostgreSQL 17.10 baseline indexes the same title and abstract in a single English `tsvector` with a GIN index. Each claim uses the same English text configuration, which stems words and removes stop words. The query combines its distinct lexemes with OR. PostgreSQL ranks matches with `ts_rank` using its default weights and normalization, breaking ties by corpus order. Both title and abstract receive equal weight.

Top-1 and top-10 counts give the number of queries with at least one judged-relevant result. nDCG@10 also gives more credit when relevant documents rank near the top. The overlap counts show how many queries each method answers within ten results.

| Method | Top-1 hits / 300 | Top-10 hits / 300 | nDCG@10 |
|---|---:|---:|---:|
| All-zero control, expected | 0.07 | 0.65 | 0.001 |
| Potion-base-2M | 77 | 149 | 0.359 |
| all-MiniLM-L6-v2 | 151 | 238 | 0.646 |
| PostgreSQL tsvector (ts_rank) | 137 | 222 | 0.582 |
| SQLite FTS5 BM25 | 167 | 254 | 0.687 |

Potion found a relevant document in the top ten on five queries where BM25 missed. BM25 succeeded on 110 queries where Potion missed. Both succeeded on 144 and both missed on 41.

## Reproduce

Use Python 3 with NumPy, SQLite FTS5, and Psycopg 3 (`pip install numpy psycopg`). The script connects to PostgreSQL using standard libpq settings such as `PGHOST`, `PGPORT`, `PGDATABASE` and `PGUSER`. Use an account with permission to create temporary tables. Place the official scifact.zip in the working directory. Start the nano-node encoder on loopback port 35981 and the MiniLM TEI endpoint on port 35982 (or set POTION_PORT and MINILM_PORT). Both endpoints must accept POST /embed with a JSON inputs array. Use the benchmark's model configuration for both.

```bash
curl -fLO https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip
python3 evaluate.py
```

To run just PostgreSQL, use `python3 evaluate.py --postgres-only` in the directory containing the archive. On a Debian or Ubuntu host with PostgreSQL 17 and postgresql-common installed, `pg_virtualenv -v 17 python3 evaluate.py --postgres-only` creates a disposable cluster for the run. This mode runs independently of the encoder endpoints.

The script verifies the archive before evaluating. Corpus files and generated vectors are unnecessary for storing the results.
