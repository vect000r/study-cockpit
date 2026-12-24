# RAG evaluation

`uv run cockpit eval` builds a temporary index of the demo course in `demo_course/`, runs the golden questions in `golden/demo.yaml` and writes `results.json` and `report.md` under `eval-results/`. The default run uses the offline hash embedder and a scripted mock backend, takes a few seconds and needs no network. `uv run pytest -m eval` checks the result against `baseline.json`.

Useful flags: `--embedder onnx`, `--backend claude` (real runs, asks for `--yes`), `--judge`, `--limit N`, `--baseline FILE`, `--update-baseline`.

## ACSE

`--acse [--samples N]` adds Adaptive Conformal Semantic Entropy (Karimi, Meyappan and Samavi, IJCAI 2026, [page](https://ijcai.org/proceedings/2026/711), [arXiv](https://arxiv.org/abs/2605.04295), [PDF](https://ijcai.org/proceedings/2026/0711.pdf)). It samples `N` answers per question, embeds them and scores how much their meaning disagrees. The report shows the AUROC of that score against wrong answers. With the mock backend the samples are deterministic fakes. With `--backend claude` every sample is a real run, so the command asks for `--yes` first. Formulas, code map, cost and limits are in [docs/eval/acse.md](../../docs/eval/acse.md).
