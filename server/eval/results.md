Corpus: 1194 movies in `movies_hybrid` | 50 labelled queries | LLM: `gemini-3.5-flash` | embeddings: `BAAI/bge-base-en-v1.5` + BM25

Gemini rows skipped (--skip-llm).

| Config | nDCG@10 | Recall@20 | MRR |
|---|---|---|---|
| dense_e5_prefix | 0.397 | 0.546 | 0.572 |
| dense | 0.411 | 0.558 | 0.610 |
| bm25 | 0.159 | 0.243 | 0.302 |
| hybrid | 0.339 | 0.466 | 0.523 |
