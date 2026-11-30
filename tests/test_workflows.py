from pathlib import Path

import yaml

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "pipeline.yml"


def test_only_the_publish_job_can_write_to_the_repo():
    wf = yaml.safe_load(WF.read_text())
    assert wf["permissions"].get("contents") == "read"  # ingestion + pip-installed code never get a push token
    writers = [name for name, job in wf["jobs"].items() if job.get("permissions", {}).get("contents") == "write"]
    assert writers == ["publish-snapshot"]
    publish = wf["jobs"]["publish-snapshot"]
    assert publish["needs"] == "run"
    assert all("pip install" not in step.get("run", "") for step in publish["steps"])
