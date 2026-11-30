from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest
from conftest import write_run_results
from streamlit.testing.v1 import AppTest

from scripts.export_snapshot import export_snapshot

APP = str(Path(__file__).resolve().parent.parent / "dashboard" / "app.py")
NOW = datetime(2024, 12, 10, tzinfo=UTC)


def run_app(snapshot_dir, monkeypatch):
    monkeypatch.setenv("DASHBOARD_SNAPSHOT_DIR", str(snapshot_dir))
    return AppTest.from_file(APP, default_timeout=60).run()


@pytest.fixture
def snapshot_with(tiny_warehouse, tmp_path):
    def make(source="live", statuses=("pass",), now=NOW, sql=None):
        if sql:
            con = duckdb.connect(str(tiny_warehouse))
            con.execute(sql)
            con.close()
        out = tmp_path / f"snap_{source}_{len(statuses)}_{now:%Y%m%d}_{hash(sql)}"
        export_snapshot(tiny_warehouse, out, source, write_run_results(tmp_path / "rr.json", list(statuses)), now)
        return out
    return make


def test_app_renders_live_snapshot(tiny_snapshot, monkeypatch):
    at = run_app(tiny_snapshot, monkeypatch)
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Overview", "Power mix", "Oil & gas prices", "Data quality"]
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Singapore gas share"] == "91.1 %"
    assert metrics["Indonesia coal share"] == "69.4 %"
    assert metrics["Brent (Nov 2024)"] == "$72.00"
    assert not any("Synthetic" in w.value for w in at.warning)
    assert any("days old" in w.value for w in at.warning)  # fixture snapshot is from 2024
    assert not at.error


def test_app_warns_on_synthetic(snapshot_with, monkeypatch):
    at = run_app(snapshot_with(source="synthetic"), monkeypatch)
    assert not at.exception
    assert "Synthetic test data — not real figures." in at.warning[0].value


def test_app_missing_snapshot(tmp_path, monkeypatch):
    at = run_app(tmp_path / "empty", monkeypatch)
    assert not at.exception
    assert "make transform snapshot" in at.error[0].value
    assert not at.tabs


def test_app_empty_selection(tiny_snapshot, monkeypatch):
    at = run_app(tiny_snapshot, monkeypatch)
    at.sidebar.multiselect[0].set_value([]).run()
    assert not at.exception
    assert "Select at least one country in the sidebar." in [i.value for i in at.info]


def test_app_flags_failing_dbt(snapshot_with, monkeypatch):
    at = run_app(snapshot_with(statuses=("pass", "fail")), monkeypatch)
    assert not at.exception
    assert "Last dbt build had failing tests — marts may be stale." in [e.value for e in at.error]


def test_app_fresh_snapshot_has_no_warnings(snapshot_with, monkeypatch):
    at = run_app(snapshot_with(now=datetime.now(UTC)), monkeypatch)
    assert not at.exception
    assert not at.warning
    assert any("dbt build for this snapshot passed" in s.value for s in at.success)


def test_app_price_tiles_use_prices_beyond_last_ember_year(snapshot_with, monkeypatch):
    sql = """insert into marts.mart_energy_prices_monthly values
        ('2026-01-01', 61, 57, 3.0, 4, 59, 63, 21), ('2026-02-01', 63, 59, 3.2, 4, 61, 65, 20)"""
    at = run_app(snapshot_with(now=datetime(2026, 3, 10, tzinfo=UTC), sql=sql), monkeypatch)
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Brent (Feb 2026)"] == "$63.00"


def test_app_handles_empty_prices(tiny_snapshot, monkeypatch):
    prices = tiny_snapshot / "mart_energy_prices_monthly.csv"
    prices.write_text(prices.read_text().splitlines()[0] + "\n")
    at = run_app(tiny_snapshot, monkeypatch)
    assert not at.exception
    assert any(i.value.startswith("No price data") for i in at.info)
    assert {m.label: m.value for m in at.metric}["Brent (latest month)"] == "—"


def test_app_handles_all_null_metric(snapshot_with, monkeypatch):
    at = run_app(snapshot_with(sql="update marts.mart_country_power_profile_yearly set gas_share_pct = null"), monkeypatch)
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Singapore gas share"] == "—"


def test_app_handles_empty_profile_mart(snapshot_with, monkeypatch):
    at = run_app(snapshot_with(sql="delete from marts.mart_country_power_profile_yearly"), monkeypatch)
    assert not at.exception
    assert "make transform snapshot" in at.error[0].value


def test_app_errors_do_not_reveal_server_paths(tmp_path, monkeypatch):
    at = run_app(tmp_path / "empty", monkeypatch)
    assert at.error and str(tmp_path) not in at.error[0].value


def test_app_states_no_affiliation(tiny_snapshot, monkeypatch):
    at = run_app(tiny_snapshot, monkeypatch)
    assert any("not affiliated with Keppel or Timas Suplindo" in c.value for c in at.caption)
