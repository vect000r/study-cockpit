# RAG evaluation

Commit 52802ea, embedder hash, backend mock, 2026-12-23T23:17:02+00:00

## Headline

| Metric | Value | Change |
| --- | --- | --- |
| Recall@5 | 0.722 | = 0.000 |
| MRR | 0.675 | = 0.000 |
| Citation faithfulness | 0.958 | = 0.000 |
| Citation precision | 0.972 | = 0.000 |
| Page grounding | 1.000 | = 0.000 |
| Refusal accuracy | 0.952 | = 0.000 |
| Relevance to question (similarity proxy) | 0.236 | = 0.000 |
| Relevance to reference (similarity proxy) | 0.961 | = 0.000 |

## By language

| Group | Items | Recall@5 | MRR |
| --- | --- | --- | --- |
| en | 17 | 0.706 | 0.657 |
| pl | 19 | 0.737 | 0.692 |

## By tag

| Group | Items | Recall@5 | MRR |
| --- | --- | --- | --- |
| cross_lang | 14 | 0.286 | 0.367 |
| keyword | 15 | 1.000 | 0.844 |
| multi_doc | 5 | 0.600 | 0.800 |
| ocr | 3 | 0.500 | 0.333 |
| paraphrase | 8 | 0.875 | 0.830 |
| table | 7 | 1.000 | 0.905 |

## Worst items

- g33: faithfulness 0.50; citation precision 0.50
- g34: faithfulness 0.50; citation precision 0.50
- g23: expected page not retrieved
- g25: first relevant chunk at rank 7
- g26: expected page not retrieved

Regressions: none
