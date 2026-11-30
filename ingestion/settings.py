"""Runtime settings: static config from config/pipeline.yml + secrets from env vars."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "pipeline.yml"


@dataclass(frozen=True)
class Settings:
    config: dict[str, Any]
    ember_api_key: str | None
    eia_api_key: str | None
    storage_backend: str  # "local" | "s3"
    local_data_dir: Path
    s3_bucket: str | None
    s3_prefix: str
    aws_region: str
    http_timeout: int = 30
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def countries(self) -> list[str]:
        return list(self.config["countries"])


def load_settings(config_path: Path | None = None) -> Settings:
    path = Path(os.getenv("PIPELINE_CONFIG", config_path or DEFAULT_CONFIG))
    with open(path, encoding="utf-8") as fh:
        config = yaml.safe_load(fh)

    backend = os.getenv("STORAGE_BACKEND", "local").lower()
    if backend not in {"local", "s3"}:
        raise ValueError(f"STORAGE_BACKEND must be 'local' or 's3', got {backend!r}")

    bucket = os.getenv("S3_BUCKET") or None
    if backend == "s3" and not bucket:
        raise ValueError("STORAGE_BACKEND=s3 requires S3_BUCKET")

    return Settings(
        config=config,
        ember_api_key=os.getenv("EMBER_API_KEY") or None,
        eia_api_key=os.getenv("EIA_API_KEY") or None,
        storage_backend=backend,
        local_data_dir=Path(os.getenv("LOCAL_DATA_DIR", PROJECT_ROOT / "data" / "raw")),
        s3_bucket=bucket,
        s3_prefix=os.getenv("S3_PREFIX", "raw").strip("/"),
        aws_region=os.getenv("AWS_REGION", "ap-southeast-1"),
        http_timeout=int(os.getenv("HTTP_TIMEOUT_SECONDS", "30")),
    )
