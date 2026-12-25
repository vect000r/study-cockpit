from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from cockpit.eval import baseline as baselines
from cockpit.eval import report
from cockpit.eval.acse_eval import MIN_SAMPLES
from cockpit.eval.golden import load_golden
from cockpit.eval.runner import EvalOptions, run_eval_sync, write_results

SIDECAR = Path(__file__).resolve().parents[3]
DEFAULT_GOLDEN = SIDECAR / "eval" / "golden" / "demo.yaml"
DEFAULT_BASELINE = SIDECAR / "eval" / "baseline.json"
DEFAULT_OUT_ROOT = Path("eval-results")
REPORT_FILE = "report.md"
BACKENDS = ("mock", "claude")
EMBEDDERS = ("hash", "onnx")
TOLERANCE_KEY = "baseline_tolerance"
USAGE_ERROR = 2
REGRESSION = 1

Echo = Callable[[str], None]


def parse_ks(text: str) -> tuple[int, ...]:
    try:
        values = tuple(int(part) for part in text.split(","))
    except ValueError:
        raise ValueError(f"--k must be comma separated numbers, got {text!r}") from None
    if not values or any(value < 1 for value in values):
        raise ValueError("--k values must be positive")
    return values


def expected_runs(options: EvalOptions) -> int:
    count = len(load_golden(options.golden).items)
    return count if options.limit is None else min(count, max(0, options.limit))


def expected_acse_runs(options: EvalOptions) -> int:
    items = load_golden(options.golden).items
    chosen = items if options.limit is None else items[: max(0, options.limit)]
    return sum(item.answerable for item in chosen) * options.samples


def needs_confirmation(options: EvalOptions) -> list[str]:
    runs = expected_runs(options)
    lines = []
    if options.backend == "claude":
        lines.append(f"--backend claude starts about {runs} claude CLI runs")
    if options.judge:
        lines.append(f"--judge starts about {runs} more claude CLI runs")
    if options.acse and options.backend == "claude":
        lines.append(f"--acse starts about {expected_acse_runs(options)} more claude CLI runs")
    return lines


def default_out() -> Path:
    return DEFAULT_OUT_ROOT / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def execute(
    options: EvalOptions,
    out: Path | None,
    baseline_path: Path | None,
    update_baseline: bool,
    yes: bool,
    echo: Echo,
) -> int:
    if options.embedder not in EMBEDDERS or options.backend not in BACKENDS:
        echo(f"embedder must be one of {EMBEDDERS} and backend one of {BACKENDS}")
        return USAGE_ERROR
    if options.acse and options.samples < MIN_SAMPLES:
        echo(f"--samples must be at least {MIN_SAMPLES}")
        return USAGE_ERROR
    warnings = needs_confirmation(options)
    if warnings and not yes:
        for line in warnings:
            echo(line)
        echo("These runs use your own claude CLI and plan limits. Add --yes to continue.")
        return USAGE_ERROR
    results = run_eval_sync(options)
    directory = out or default_out()
    write_results(results, directory)
    if update_baseline:
        target = baseline_path or DEFAULT_BASELINE
        baselines.save_baseline(baselines.make_baseline(results), target)
        (directory / REPORT_FILE).write_text(report.render(results), encoding="utf-8")
        echo(f"Baseline written to {target}")
        return 0
    changes = None
    if baseline_path is not None:
        tolerance = load_golden(options.golden).thresholds.get(
            TOLERANCE_KEY, baselines.DEFAULT_TOLERANCE
        )
        changes = baselines.compare(baselines.load_baseline(baseline_path), results, tolerance)
    (directory / REPORT_FILE).write_text(report.render(results, changes), encoding="utf-8")
    echo(f"Results written to {directory}")
    failed = [change.metric for change in baselines.regressions(changes or [])]
    if failed:
        echo(f"Regression against baseline: {', '.join(failed)}")
        return REGRESSION
    return 0
