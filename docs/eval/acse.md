# ACSE: Adaptive Conformal Semantic Entropy

ACSE scores how unsure the model is about one question by asking it several times and measuring how much the meanings of the answers differ. The eval can run it with `cockpit eval --acse` and reports how well that score predicts wrong answers.

Paper: Hamed Karimi, Vaishali Meyappan and Reza Samavi, "LLMs Uncertainty Quantification via Adaptive Conformal Semantic Entropy", IJCAI 2026.

- IJCAI page: <https://ijcai.org/proceedings/2026/711>
- IJCAI PDF: <https://ijcai.org/proceedings/2026/0711.pdf>
- arXiv: <https://arxiv.org/abs/2605.04295> (we followed version 2, [PDF](https://arxiv.org/pdf/2605.04295v2))
- The authors' code, linked from the paper: <https://github.com/tailabTMU/ACSE>. We did not copy it; this implementation follows the paper text.

Section and equation numbers below refer to the paper.

## What it is

1. Ask the same question `n` times and keep the `n` answers (section 2.1).
2. Embed every answer and treat the vectors as points on a sphere (section 2.2).
3. Group answers that mean the same thing into clusters (section 2.3).
4. Measure how spread out the meaning is. One cluster means the model agrees with itself. Many clusters of similar weight mean it does not.
5. Raise that number when the clusters look fragile, for example when the biggest cluster is small or loose (section 3.1).
6. Pick a cut-off on held-out answers with conformal calibration, so that at most a chosen share of correct answers is rejected (section 3.2).

The score is `û(x)` in `[0, 1]`. Higher means less trustworthy.

## Formulas and where they live in the code

Code is in `sidecar/src/cockpit/eval/`. `acse.py` holds the maths, `conformal.py` the quantiles, `acse_eval.py` and `acse_samplers.py` the evaluation.

| Step | Paper | Formula | Code |
| --- | --- | --- | --- |
| Unit embeddings, cosine distance | eq 4, 5 | `dist(v, w) = 1 - v·w` | `acse.unit`, `acse.average_linkage` |
| Clusters | section 2.3, eq 6 | average-linkage HAC, cut at distance `ε = 0.35` | `acse.average_linkage` |
| Centroid | section 2.3 | `c_k` is the mean of the members | `acse.soft_cluster` |
| Affinity | eq 7 | `a_ik = (1 + cos(v_i, c_k)) / 2` | `acse.soft_cluster` |
| Soft assignment | eq 8 | `s_ik = a_ik / Σ_k a_ik` | `acse.soft_cluster` |
| Cluster mass | section 2.3 | `P(C_k) = (1/n) Σ_i s_ik` | `acse.soft_cluster` |
| Semantic entropy | eq 9 | `H = -Σ P log P` | `acse.semantic_entropy` |
| Normalised entropy | eq 10 | `u = H / log K`, and `0` when `K = 1` | `acse.normalised_entropy` |
| Centroid distance | feature 2 | `ã = 1 - a_{i*k*}` | `acse.score_prompt` |
| Dominant dispersion | eq 14 | `d = Σ (1 - cos(v, c_k*)) / (2 |C_k*|)` | `acse.dispersion` |
| Dominant size | eq 15 | `g = min(1, κ / |C_k*|)` | `acse.score_prompt` |
| Margin | eq 16 | `m = max(0, 1 - u / τ_ref)` | `acse.margin` |
| Brittleness | section 3.1 | `B = Σ w_l · l(x)` with `w = 1/5` each | `acse.score_prompt` |
| Inflation | eq 17 | `λ = 2 / (2 - B)` | `acse.inflation` |
| Adjusted score | eq 13 | `û = λu / (1 + (λ - 1) u)` | `acse.adjusted_uncertainty` |
| Prompt threshold | eq 18 | `τ̂` = `(1-α)`-quantile of `û` over prompts whose returned answer is correct | `acse_eval.calibrate` |
| Response conformity | eq 20 | `φ_i = s_{i k̂} · P(C_k̂)` | `acse.response_conformity` |
| Non-conformity | eq 21 | `S = (û + 1 - φ_i) / 2` | `acse.non_conformity` |
| Response threshold, set | eq 22 | `q̂`, `C = {y_i : S ≤ q̂}` | `acse_eval.calibrate`, `apply_thresholds` |

`K` is the number of clusters, `k*` the cluster with the largest mass, `i*` the answer with the largest `s_{i k*}` (this is the answer ACSE returns), `κ` the median over the question set of the size of the largest cluster, and `τ_ref` the `γ`-quantile of `u` over the question set with `γ = 0.75`.

Defaults come from the paper's implementation details: `ε = 0.35`, equal weights, `γ = 0.75`, `n = 10` samples.

## How correctness is decided

The paper labels an answer correct when the cosine between its embedding and the reference answer's embedding is at least `τ_cos` (section 2.2). We do the same with the golden set's `reference_answer`. The returned answer decides the question-level label. Every sampled answer gets its own label for the response-level threshold.

The AUROC in the report treats a wrong returned answer as the positive class and `û` as its score. 0.5 is chance, 1.0 is perfect.

## Usage

```
uv run cockpit eval --acse
uv run cockpit eval --acse --samples 6 --limit 12
uv run cockpit eval --acse --backend claude --yes
```

- `--acse` turns ACSE on. `--samples N` sets the number of answers per question (default 10, at least 2).
- With the default `--backend mock`, the answers come from a deterministic fake sampler. It mixes steady, split and wrongly agreed questions using a hash of the question id, so results are the same on every run. It needs no network and no confirmation, and CI uses it.
- With `--backend claude`, each sample is a full chat run through your own `claude` CLI. The command lists the number of runs and stops unless you add `--yes`.
- Unanswerable questions are skipped, because there is no reference answer to judge them against.
- Results go to `results.json` under `acse` and to a short `## ACSE` table in `report.md`. The headline number is `acse.auroc`. The file also has `kappa`, `tau_ref`, `tau_hat`, `q_hat`, the accept rate, the error rate among accepted questions, the mean prediction set size and one entry per question with its features.

## Cost

- Sampling dominates. Real runs cost `n` times the answer-only runs: 36 answerable questions in the demo set with 10 samples are 360 `claude` runs, on top of the normal eval.
- The app limits chat runs to 20 per hour (`chat_runs_per_hour`). A full real ACSE run needs `COCKPIT_CHAT_RUNS_PER_HOUR` raised, or a small `--limit` and `--samples`. Runs that are refused by the limit count as missing samples, and a question with fewer than 2 samples is reported as `too_few_samples`.
- The ACSE maths itself is tiny (a few clusters per question, pure Python). The paper's appendix B gives the cost as `O(n²d + n² log n + nKd)` per question.

## Limitations

- Calibration set and evaluation set are the same questions. `tau_hat`, `q_hat`, `kappa` and `tau_ref` are computed on them, so the accept rate and the error rate among accepted are optimistic in-sample numbers. The conformal guarantee needs new questions that were not used for calibration. The golden set has 42 questions (36 answerable), which is small for any of these numbers. AUROC also uses `kappa` and `tau_ref` from the same questions (no labels involved), so it is mildly optimistic too; read all of them as a pipeline check, not as a measured guarantee.
- A real sample that fails (for example when the hourly run limit refuses it) is dropped without its error code, so a question that loses samples shows as `too_few_samples`.
- Real samples are not drawn the way the paper does. It uses nucleus sampling with `η = 0.9` and temperature 0.3. The `claude` CLI does not expose either, so samples vary by whatever the CLI does by default. Each sample is a complete RAG answer (search, citations), not a bare completion.
- Answers are embedded with whichever embedder the eval uses (`--embedder hash` by default, `onnx` for the real model). The paper used `all-MiniLM-L6`. The `hash` embedder is a word-count hash, so AUROC from it only shows that the pipeline works.
- With the paper's affinity `(1 + cos) / 2`, even unrelated answers get a large share of each other's mass. Entropy therefore stays close to 1 whenever there is more than one cluster. This is how the formulas read, not a bug here.
- The correctness label is an embedding similarity to the reference, so a fluent wrong answer close to the reference is counted correct.

## Gaps in the paper

Points the paper does not fix. We chose a reading and wrote it down here.

- `τ_cos` has no value. The default is `0.7` (`AcseOptions.tau_cos`), our choice.
- The `(1 - α)`-quantile in eq 18 and eq 22 has no formula. The proofs speak of ranks among `M0 + 1` scores, so we use the standard finite-sample rank `⌈(M0 + 1)(1 - α)⌉` and take that order statistic. When the rank exceeds `M0` we use the largest score, which no longer carries the guarantee. With no correct calibration answers we abstain on everything (`tau_hat` is `null`). `α` defaults to 0.1.
- The `γ`-quantile of `u` for `τ_ref` has no interpolation rule. We use linear interpolation between order statistics.
- The tie rules are not given for the argmax over `P(C_k)` and over `s_{i k*}`. We take the lowest index.
- If `τ_ref = 0` the margin is `0/0`. We set it to 0.
- "Cutting the dendrogram at ε" is read as: merge while the average linkage is at most `ε`.
- `κ` and `τ_ref` are computed on the calibration questions only. Our eval uses all its questions for this, see Limitations.
- The weights are fixed and equal. The paper says they are a design choice and reports a sensitivity study. `AcseParams` accepts other weights, but the CLI does not expose them.
- The toy example in the introduction (9 of 10 answers "Sydney", mean cluster weights 0.87 and 0.13, `u = 0.55`) cannot be reproduced with eq 7 to 10. Two orthogonal meanings with 9 and 1 answers give weights of about 0.63 and 0.37 and `u` of about 0.95 by our calculation. We take the toy example as an illustration only.
- The paper reports AUROC against its own correctness labels and models (for example 0.88 on TriviaQA with Llama-3-8B). Our numbers come from a 36-question study set and are not comparable.
