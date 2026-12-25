"""Security invariants: nothing the public can see (logs, artifacts, the web app) may expose secrets,
server internals or the developer, and CI must not run mutable third-party code with a write token."""

import csv
import io
import logging
import re
import tomllib
from pathlib import Path

import pandas as pd
import pytest
import yaml

from ingestion.http import SourceError, build_session, get_json

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def test_urllib3_retry_logs_do_not_leak_api_key(caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(SourceError):
        get_json(build_session(total_retries=1, backoff_factor=0), "http://127.0.0.1:9/v1/x",
                 {"api_key": "FAKESECRET123"}, timeout=1)
    assert "Retrying" in caplog.text  # the urllib3 warning that used to carry the full URL
    assert "FAKESECRET123" not in caplog.text


def test_streamlit_config_hides_internals():
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert cfg["client"]["showErrorDetails"] == "none"  # no stack traces / server paths for visitors
    assert cfg["client"]["toolbarMode"] == "viewer"     # no developer menu entries
    assert cfg["browser"]["gatherUsageStats"] is False
    assert cfg.get("server", {}).get("enableXsrfProtection", True) is True


def test_devcontainer_keeps_xsrf_and_cors_protection():
    text = (ROOT / ".devcontainer" / "devcontainer.json").read_text()
    assert "enableXsrfProtection false" not in text
    assert "enableCORS false" not in text


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_actions_pinned_to_commit_sha(wf):
    uses = re.findall(r"uses:\s*(\S+)", wf.read_text())
    assert uses
    assert all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) for u in uses), uses


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_checkout_token_not_persisted_outside_publish_job(wf):
    for name, job in yaml.safe_load(wf.read_text())["jobs"].items():
        if name == "publish-snapshot":  # the one job that must push
            continue
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step.get("with", {}).get("persist-credentials") is False, (wf.name, name)


def test_public_artifacts_exclude_dbt_logs():
    for wf in WORKFLOWS:
        for job in yaml.safe_load(wf.read_text())["jobs"].values():
            for step in job["steps"]:
                if step.get("uses", "").startswith("actions/upload-artifact@"):
                    assert "logs" not in str(step["with"]["path"]), wf.name  # dbt.log can hold connection details


def test_dependabot_watches_actions_and_pip():
    cfg = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())
    assert {u["package-ecosystem"] for u in cfg["updates"]} >= {"github-actions", "pip"}


def test_dependabot_only_opens_needed_prs():
    updates = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())["updates"]
    # Our ranges already install the newest allowed version: raising the lower bound changes nothing.
    assert all(u.get("versioning-strategy") == "increase-if-necessary" for u in updates if u["package-ecosystem"] == "pip")
    assert all("groups" in u for u in updates if u["package-ecosystem"] == "github-actions")


def test_dependencies_are_audited_on_a_schedule():
    # GitHub alerts need exact versions; our requirement files are ranges, so pip-audit resolves and checks them.
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "audit.yml").read_text())
    assert wf[True]["schedule"]  # YAML 1.1 reads the `on` key as True
    assert any("pip-audit" in step.get("run", "") and "-r requirements-dev.txt" in step["run"]
               for job in wf["jobs"].values() for step in job["steps"])


def test_csv_download_neutralises_spreadsheet_formulas():
    import export
    names = ["=HYPERLINK(\"http://x\")", "+1", "-2", "@SUM(A1)", "Singapore"]
    df = pd.DataFrame({"name": names, "v": [1.0, -1.0, 2.0, 3.0, 4.0]})
    rows = list(csv.reader(io.StringIO(export.to_safe_csv(df))))
    assert [r[0] for r in rows[1:]] == ["'=HYPERLINK(\"http://x\")", "'+1", "'-2", "'@SUM(A1)", "Singapore"]
    assert [r[1] for r in rows[1:]] == ["1.0", "-1.0", "2.0", "3.0", "4.0"]  # numbers stay numbers
