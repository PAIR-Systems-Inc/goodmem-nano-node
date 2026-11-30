"""Render the SciFact results from the two checked-in evaluation files."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
baseline = json.loads((HERE / "results.json").read_text())
extensions = json.loads((HERE / "extension-results.json").read_text())
methods = {
    "pg_textsearch · English": "pg_textsearch",
    "VectorChord · PostgreSQL English": "vchord_bm25_pg_english",
    "SQLite FTS5 · BM25": "SQLite FTS5 BM25",
    "ParadeDB · English stemming": "parade_stemmed",
    "ParadeDB · default": "pg_search",
    "VectorChord · Gemini SentencePiece": "vchord_bm25",
    "MiniLM-L6-v2": "MiniLM",
    "PostgreSQL tsvector · ts_rank": "PostgreSQL tsvector",
    "PGroonga · opt-in TF-IDF, stop words removed": "pgroonga_tfidf_stopwords",
    "PGroonga · opt-in TF-IDF": "pgroonga_tfidf",
    "Potion-base-2M": "Potion",
    "PGroonga · default score, stop words removed": "pgroonga_stopwords",
    "PGroonga · default": "pgroonga",
    "All-zero control · expected": "zero_expected",
}
rows = [extensions[key]["metrics"] if key in extensions else baseline[key] for key in methods.values()]
fig, axes = plt.subplots(1, 3, figsize=(13, 7.1), sharey=True)
fig.subplots_adjust(left=.32, right=.965, top=.88, bottom=.07, wspace=.23)
for ax, (metric, title, limit) in zip(axes, [
    ("top1_hits", "Top-1 hits / 300", 300),
    ("top10_hits", "Top-10 hits / 300", 300),
    ("ndcg10", "nDCG@10", 1),
], strict=True):
    for i, row in enumerate(rows):
        value = row[metric]
        ax.barh(i, value, height=.48, color="#27777b" if i < 2 else "#7696a4")
        label = f"{value:.3f}" if limit == 1 else f"{value:.2f}" if i == len(rows)-1 else str(value)
        ax.text(value + limit*.022, i, label, va="center", fontsize=10, color="#173a47")
    ax.set_xlim(0, limit)
    ax.set_title(title, loc="left", fontsize=14, color="#173a47", weight="bold")
    ax.set_xticks([0, limit/2, limit])
    ax.grid(axis="x", color="#e3e9eb")
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, labelcolor="#38525d", pad=6)
axes[0].set_yticks(range(len(rows)), methods.keys())
axes[0].invert_yaxis()
fig.suptitle("SciFact retrieval quality", x=.035, y=.985, ha="left", weight="bold", fontsize=21, color="#173a47")
fig.savefig(HERE / "scifact-quality.png", dpi=160, facecolor="white")
