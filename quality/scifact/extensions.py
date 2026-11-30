"""Score one extension in a fresh PG17 database using the SciFact evaluator."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import psycopg
from evaluate import evaluate, texts, questions

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('engine', choices=['pg_textsearch', 'pg_search', 'pgroonga', 'vchord_bm25'])
parser.add_argument('--model', type=Path, default=Path('gemini.model'))
parser.add_argument('--english-stemmer', action='store_true', help='Use English stemming with pg_search')
parser.add_argument('--tf-idf', action='store_true', help='Use Groonga’s TF-IDF scorer with PGroonga')
parser.add_argument('--stopwords', type=Path, help='Remove these newline-separated words from PGroonga queries')
parser.add_argument('--pg-english', action='store_true', help='Encode VectorChord inputs with PostgreSQL English text search')
parser.add_argument('--rankings', type=Path, help='Write ordered corpus ordinals per test query for comparison')
args = parser.parse_args()
if args.pg_english and args.engine != 'vchord_bm25':
    parser.error('--pg-english requires vchord_bm25')
if args.stopwords and args.engine != 'pgroonga':
    parser.error('--stopwords requires pgroonga')
stopwords = set(args.stopwords.read_text().split()) if args.stopwords else set()
if args.tf_idf and args.engine != 'pgroonga':
    parser.error('--tf-idf requires pgroonga')
engine = args.engine
vector = engine == 'vchord_bm25'
if vector and not args.pg_english:
    import sentencepiece as sp
    digest = hashlib.sha256(args.model.read_bytes()).hexdigest()
    assert digest == '1299c11d7cf632ef3b4e11937501358ada021bbdf7c47638d13c0ee982f2e79c'
    tokenizer = sp.SentencePieceProcessor(model_file=str(args.model))

def pg_english_vectors(conn, inputs):
    vocabulary = {}
    vectors = {}
    for text in inputs:
        # pg_textsearch splits inputs above 256 KiB. All SciFact inputs take its single-chunk path.
        assert len(text.encode()) <= 256 * 1024
        rows = conn.execute("""SELECT lexeme, cardinality(positions)
            FROM unnest(to_tsvector('pg_catalog.english', %s))""", (text,))
        counts = {}
        for term, frequency in rows:
            term_id = vocabulary.setdefault(term, len(vocabulary))
            counts[term_id] = frequency
        vectors[text] = vector_literal(counts)
    return vectors

def vector_literal(counts):
    return '{' + ', '.join(f'{i}:{n}' for i, n in sorted(counts.items())) + '}'

def sparse(text):
    if args.pg_english:
        return english_vectors[text]
    return vector_literal(Counter(tokenizer.encode(text)))

def query_param(text):
    if vector:
        return sparse(text)
    if engine == 'pgroonga':
        terms = dict.fromkeys(re.findall(r'[^\W_]+', text.lower()))
        filtered = [term for term in terms if term not in stopwords]
        return ' OR '.join(f'"{t}"' for t in (filtered or terms))
    return text

indexes = {
    'pg_textsearch': "bm25 (body) WITH (text_config='english')",
    'pg_search': "bm25 (ordinal, body) WITH (key_field='ordinal')",
    'pgroonga': 'pgroonga (body)',
    'vchord_bm25': 'bm25 (tokens bm25_ops)',
}
if args.english_stemmer:
    if engine != "pg_search":
        parser.error("--english-stemmer requires pg_search")
    indexes[engine] = "bm25 (ordinal, (body::pdb.simple('stemmer=english'))) WITH (key_field='ordinal')"

with psycopg.connect() as conn:
    conn.execute('SET LOCAL search_path TO public, bm25_catalog, tokenizer_catalog, pdb')
    if args.pg_english:
        english_vectors = pg_english_vectors(conn, texts + ['control marker'] + questions)
    fields = 'ordinal int PRIMARY KEY, body text' + (', tokens bm25vector' if vector else '')
    conn.execute(f'CREATE TABLE docs ({fields}) PARTITION BY RANGE (ordinal)')
    conn.execute('CREATE TABLE corpus PARTITION OF docs FOR VALUES FROM (0) TO (5183)')
    conn.execute('CREATE TABLE control PARTITION OF docs DEFAULT')
    with conn.cursor().copy('COPY docs FROM STDIN') as writer:
        for i, body in enumerate(texts + ['control marker']):
            writer.write_row((i, body, sparse(body)) if vector else (i, body))
    conn.execute('CREATE INDEX docs_search ON docs USING ' + indexes[engine])
    children = conn.execute("""SELECT inhrelid::regclass::text, indrelid::regclass::text
        FROM pg_inherits JOIN pg_index ON indexrelid=inhrelid
        WHERE inhparent='docs_search'::regclass ORDER BY 2""").fetchall()
    assert len(children) == 2
    index = next(name for name, table in children if table == 'corpus')
    conn.execute('ANALYZE docs')
    if engine == 'pgroonga':
        conn.execute('SET LOCAL enable_seqscan = off')
        conn.execute('SET LOCAL enable_bitmapscan = off')
    queries = {
        'pg_textsearch': f"SELECT ordinal, body <@> to_bm25query(%s, '{index}') AS score FROM corpus ORDER BY score, ordinal LIMIT 10",
        'pg_search': 'SELECT ordinal, pdb.score(ordinal) AS score FROM corpus WHERE body ||| %s ORDER BY score DESC, ordinal LIMIT 10',
        'pgroonga': 'SELECT ordinal, pgroonga_score(tableoid,ctid) AS score FROM corpus WHERE body &@~ %s ORDER BY score DESC, ordinal LIMIT 10',
        'vchord_bm25': f"SELECT ordinal, tokens <&> to_bm25query('{index}', %s::bm25vector) AS score FROM corpus ORDER BY score, ordinal LIMIT 10",
    }
    query = queries[engine]
    if args.tf_idf:
        query = """SELECT ordinal, pgroonga_score(tableoid, ctid) AS score FROM corpus
                   WHERE body &@~ pgroonga_condition(%s, scorers => ARRAY['scorer_tf_idf($index)'])
                   ORDER BY score DESC, ordinal LIMIT 10"""
    plan = [row[0] for row in conn.execute('EXPLAIN ' + query, (query_param(questions[0]),))]
    ranked = []
    for question in questions:
        rows = conn.execute(query, (query_param(question),)).fetchall()
        assert rows and rows[0][1] != 0, question
        ranked.append([i for i, score in rows if score != 0])
    result = dict(engine=engine, postgres=conn.execute('SHOW server_version').fetchone()[0],
                  version=conn.execute('SELECT extversion FROM pg_extension WHERE extname=%s',(engine,)).fetchone()[0],
                  metrics=evaluate(ranked), index_definition=indexes[engine], indexes=children, example_plan=plan)
    if args.pg_english:
        result['tokenizer'] = "PostgreSQL english tsvector lexemes and position counts"
    if args.rankings:
        args.rankings.write_text(json.dumps(ranked) + '\n')
    print(json.dumps(result, indent=2))
    conn.rollback()
