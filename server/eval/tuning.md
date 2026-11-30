Retrieval-only sweep: 1194 movies, 50 labelled queries, `BAAI/bge-base-en-v1.5`; fusion uses the best dense config.

| Config | nDCG@10 | Recall@20 | MRR |
|---|---|---|---|
| dense doc:passage q:bge-instr | 0.411 | 0.558 | 0.610 |
| rrf(dense doc:passage q:bge-instr, bm25 x0.1) | 0.403 | 0.554 | 0.591 |
| dense doc:passage q:query | 0.397 | 0.546 | 0.572 |
| dense doc:passage q:none | 0.380 | 0.560 | 0.524 |
| rrf(dense doc:passage q:bge-instr, bm25 x0.25) | 0.372 | 0.532 | 0.575 |
| dense doc:none q:bge-instr | 0.349 | 0.469 | 0.536 |
| rrf(dense doc:passage q:bge-instr, bm25 x0.5) | 0.338 | 0.461 | 0.568 |
| dense doc:none q:none | 0.332 | 0.486 | 0.534 |
| dense doc:none q:query | 0.328 | 0.456 | 0.519 |
| rrf(dense doc:passage q:bge-instr, bm25 x1.0) | 0.301 | 0.386 | 0.511 |
| bm25 | 0.158 | 0.243 | 0.300 |
