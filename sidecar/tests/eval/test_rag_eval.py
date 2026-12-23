import pytest

from cockpit.eval import cli
from cockpit.eval.runner import EvalOptions

pytestmark = pytest.mark.eval
OUT = cli.DEFAULT_OUT_ROOT / "pytest"


def test_default_run_has_no_regression_against_the_baseline() -> None:
    lines: list[str] = []
    options = EvalOptions(golden=cli.DEFAULT_GOLDEN)
    code = cli.execute(options, OUT, cli.DEFAULT_BASELINE, False, False, lines.append)
    assert code == 0, "\n".join(lines)
    assert (OUT / cli.REPORT_FILE).exists()
