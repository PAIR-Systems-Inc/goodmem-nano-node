# Retrieval quality on SciFact

This test measures how well the nano-node's production encoder ranks evidence for a scientific claim. It scores all 300 test queries against all 5,183 titles and abstracts in the public BEIR SciFact corpus. Relevance comes from the dataset's test judgments. [Dataset and checksum](https://github.com/beir-cellar/beir/wiki/Datasets-available)

The Potion endpoint uses the nano-node encoder and its pinned weights. MiniLM uses all-MiniLM-L6-v2 revision c9745ed1d9f207416be6d2e6f8de32d1f16199bf with CPU Text Embeddings Inference 1.9 and its default truncation. Each document is its title followed by its abstract, encoded as one item. The dense methods rank the whole corpus by exact cosine similarity. The SQLite lexical baseline uses SQLite FTS5 BM25 with the Porter tokenizer, one full-text column, and OR queries built from the distinct terms in each claim. The zero control assigns every document the same score and reports the exact expectation over uniform random tie-breaking. The test uses host-side encoding and scoring. The separate 256 MiB benchmark covers the GoodMem service, indexing and retrieval on two short notes.

The PostgreSQL 17.10 baseline indexes the same title and abstract in a single English `tsvector` with a GIN index. Each claim uses the same English text configuration, which stems words and removes stop words. The query combines its distinct lexemes with OR. PostgreSQL ranks matches with `ts_rank` using its default weights and normalization, breaking ties by corpus order. Both title and abstract receive equal weight.

Top-1 and top-10 counts give the number of queries with at least one judged-relevant result. nDCG@10 also gives more credit when relevant documents rank near the top. The overlap counts show how many queries each method answers within ten results.

![SciFact top-1 hits, top-10 hits and nDCG@10 for all evaluated methods](scifact-quality.png)

| Method | Top-1 hits / 300 | Top-10 hits / 300 | nDCG@10 |
|---|---:|---:|---:|
| All-zero control, expected | 0.07 | 0.65 | 0.001 |
| Potion-base-2M | 77 | 149 | 0.359 |
| all-MiniLM-L6-v2 | 151 | 238 | 0.646 |
| PostgreSQL tsvector (ts_rank) | 137 | 222 | 0.582 |
| SQLite FTS5 BM25 | 167 | 254 | 0.687 |
| pg_textsearch BM25 (English) | 161 | 254 | 0.688 |
| ParadeDB BM25 (default) | 160 | 241 | 0.661 |
| ParadeDB BM25 (English stemmer) | 166 | 247 | 0.685 |
| PGroonga (default term-frequency score) | 10 | 54 | 0.096 |
| PGroonga (default score, English query stop words removed) | 63 | 153 | 0.343 |
| PGroonga (opt-in TF-IDF) | 85 | 200 | 0.463 |
| PGroonga (opt-in TF-IDF, English query stop words removed) | 91 | 203 | 0.473 |
| VectorChord BM25 (Gemini 2.5 SentencePiece) | 160 | 234 | 0.647 |
| VectorChord BM25 (pg_textsearch English tokenization) | 161 | 254 | 0.688 |

Potion found a relevant document in the top ten on five queries where SQLite BM25 missed. SQLite BM25 succeeded on 110 queries where Potion missed. Both succeeded on 144 and both missed on 41.

VectorChord with PostgreSQL English tokenization returned the same ten documents in the same order as pg_textsearch on all 300 queries. Both scored 0.68808 nDCG@10. For SciFact inputs, pg_textsearch uses PostgreSQL’s English `to_tsvector` output and counts positions per lexeme. We applied that function to every document and query, assigned each distinct lexeme a unique integer ID, and passed its frequency to VectorChord. Both engines used their default BM25 parameters of k1 = 1.2 and b = 0.75. [pg_textsearch 1.6.0 tokenizer](https://github.com/timescale/pg_textsearch/blob/v1.6.0/src/access/build.c#L1106-L1156) · [VectorChord 0.3.0 scoring](https://github.com/tensorchord/VectorChord-bm25/blob/0.3.0/src/weight.rs)

The PGroonga default scorer counts occurrences of any query word. For the claim “ADAR1 binds to Dicer to cleave pre-miRNA,” its first result was a paper about placebo-controlled trials. The only query word in its title and abstract was “to,” repeated 50 times, and its score was 50. Switching only the scorer to TF-IDF raised top-ten hits from 54 to 200 by downweighting words that occur across many abstracts. Removing PostgreSQL’s English stop words from the query raised that count to 203. All four PGroonga runs used the same index definition. [Groonga scorer documentation](https://groonga.org/docs/reference/scorers/scorer_tf_idf.html)

## Reproduce

Use Python 3 with NumPy, SQLite FTS5, and Psycopg 3 (`pip install numpy psycopg`). The script connects to PostgreSQL using standard libpq settings such as `PGHOST`, `PGPORT`, `PGDATABASE` and `PGUSER`. Use an account with permission to create temporary tables. Place the official scifact.zip in the working directory. Start the nano-node encoder on loopback port 35981 and the MiniLM TEI endpoint on port 35982 (or set POTION_PORT and MINILM_PORT). Both endpoints must accept POST /embed with a JSON inputs array. Use the benchmark's model configuration for both.

```bash
curl -fLO https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip
python3 evaluate.py
```

To run just PostgreSQL, use `python3 evaluate.py --postgres-only` in the directory containing the archive. On a Debian or Ubuntu host with PostgreSQL 17 and postgresql-common installed, `pg_virtualenv -v 17 python3 evaluate.py --postgres-only` creates a disposable cluster for the run. This mode runs independently of the encoder endpoints.

The script verifies the archive before evaluating. Corpus files and generated vectors are unnecessary for storing the results.

## PostgreSQL extension runs

Each engine ran in a separate PostgreSQL 17 container with one CPU, 256 MiB of RAM, and swap disabled. PostgreSQL used 16 MiB of shared buffers, 32 MiB of maintenance work memory, 2 MiB of work memory, and serial builds and queries. The client ran on the host. These measurements cover the database workload. The complete GoodMem nano-node has a separate memory benchmark.

Each run created a range-partitioned parent with one leaf for all 5,183 SciFact documents and a second leaf containing a control record. Creating the search index on the parent built two physical child indexes. All 300 queries searched the corpus leaf directly, with corpus order as the tiebreaker. The saved plans show each engine using the corpus index. Cross-partition ranking was outside this test. [Results, versions and query plans](extension-results.json)

PGroonga used its default term-frequency score with OR across distinct query words and index scans enabled for scoring. ParadeDB used its disjunctive match operator. The Gemini SentencePiece run used the original case and punctuation, counting SentencePiece token IDs for documents and queries on the client and scoring those sparse vectors in PostgreSQL. Google’s SDK maps Gemini 2.5 Flash and Pro to the same 262,144-piece model. The evaluator verifies the model SHA-256. [Google SDK mapping](https://github.com/googleapis/python-genai/blob/main/google/genai/_local_tokenizer_loader.py)

To reproduce, use the SciFact archive and Python environment described above. Point libpq at a fresh database with the selected extension installed and enabled, using the extension versions in the results file. For pg_textsearch and ParadeDB preload their respective libraries on server startup. Run one command per database from the directory containing the archive, using the path to the evaluator in this repository.

```sh
python3 extensions.py pg_textsearch --rankings pg_textsearch.ranks
python3 extensions.py pg_search
python3 extensions.py pg_search --english-stemmer
python3 extensions.py pgroonga
python3 extensions.py pgroonga --tf-idf
python3 extensions.py pgroonga --stopwords /usr/share/postgresql/17/tsearch_data/english.stop
python3 extensions.py pgroonga --tf-idf --stopwords /usr/share/postgresql/17/tsearch_data/english.stop
pip install sentencepiece==0.2.3
curl -fLo gemini.model https://raw.githubusercontent.com/google/gemma_pytorch/014acb7ac4563a5f77c76d7ff98f31b568c16508/tokenizer/gemma3_cleaned_262144_v2.spiece.model
python3 extensions.py vchord_bm25 --model gemini.model
python3 extensions.py vchord_bm25 --pg-english --rankings vchord_english.ranks
cmp pg_textsearch.ranks vchord_english.ranks
```

To regenerate the chart from the checked-in result files, install Matplotlib and run `python3 plot_quality.py`.
