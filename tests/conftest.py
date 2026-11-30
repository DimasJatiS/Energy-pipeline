import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingestion.storage import LocalStorage  # noqa: E402
from ingestion.writer import RunManifest, utc_now_str  # noqa: E402


@pytest.fixture
def storage(tmp_path):
    return LocalStorage(tmp_path / "raw")


@pytest.fixture
def manifest(storage):
    return RunManifest(run_id="20261130T000000Z_abc123", started_at_utc=utc_now_str(),
                       mode="incremental", storage_root=storage.uri_root)
