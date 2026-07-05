from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cleanflow.pipeline import clean_notes, normalize_bool, parse_amount, parse_date  # noqa: E402


def test_parse_amount_handles_commas_and_na() -> None:
    assert parse_amount("1,234.50") == 1234.5
    assert str(parse_amount("N/A")) == "nan"


def test_parse_date_supports_multiple_formats() -> None:
    assert parse_date("2024-01-20").strftime("%Y-%m-%d") == "2024-01-20"
    assert parse_date("20/01/2024").strftime("%Y-%m-%d") == "2024-01-20"


def test_normalize_bool_maps_values() -> None:
    true_vals = {"yes", "y", "1", "true"}
    false_vals = {"no", "n", "0", "false"}
    assert normalize_bool("Yes", true_vals, false_vals) is True
    assert normalize_bool("0", true_vals, false_vals) is False


def test_clean_notes_strips_html_and_whitespace() -> None:
    assert clean_notes(" <b>Urgent</b>  ") == "Urgent"
