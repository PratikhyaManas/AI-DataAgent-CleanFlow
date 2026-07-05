from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cleanflow.config import default_paths  # noqa: E402
from cleanflow.pipeline import run_pipeline  # noqa: E402
from cleanflow.sample_data import generate_sample_data  # noqa: E402


def test_pipeline_runs_end_to_end(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    reports_dir = tmp_path / "reports"
    paths = default_paths(tmp_path)

    generate_sample_data(paths.raw_path, size=80, seed=7)
    stats = run_pipeline(paths)

    assert (data_dir / "processed" / "customer_orders_clean.csv").exists()
    assert (reports_dir / "transformation_log.json").exists()
    assert (reports_dir / "data_quality_report.md").exists()
    assert stats["raw_rows"] >= stats["clean_rows"]
