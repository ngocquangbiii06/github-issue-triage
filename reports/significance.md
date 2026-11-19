# Significance check (test set)

257 test issues. Paired bootstrap: 10000 resamples, seed 0. McNemar: exact two-sided binomial test on issues where exactly one model is correct.

| Comparison | Macro-F1 diff | 95% CI | Only A correct | Only B correct | McNemar p |
| --- | --- | --- | --- | --- | --- |
| LLM − TF-IDF | +0.096 | [+0.033, +0.163] | 34 | 13 | 0.0031 |
| Hybrid − TF-IDF | +0.094 | [+0.050, +0.144] | 24 | 3 | 0.0000 |
| LLM − Hybrid | +0.002 | [-0.041, +0.047] | 10 | 10 | 1.0000 |

Hybrid policy (frozen threshold 0.50 on TF-IDF max probability): 82/257 issues (31.9%) go to the LLM; the rest use TF-IDF only.
