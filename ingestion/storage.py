"""Raw landing zone. Same interface for local disk (dev/CI) and S3 (prod).

Key layout (relative to the storage root, which is s3://<bucket>/<S3_PREFIX>/ in prod):

    <source>/<dataset>/ingest_date=YYYY-MM-DD/<partition>__<run_id>.ndjson
    _manifests/<run_id>.json

Files are immutable and append-only: every run writes new files, nothing is
overwritten. De-duplication happens in the dbt staging layer.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from ingestion.settings import Settings


class Storage(Protocol):
    uri_root: str

    def write_text(self, key: str, content: str) -> str: ...
    def read_text(self, key: str) -> str: ...
    def list_keys(self, prefix: str) -> Iterator[str]: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.uri_root = self.root.resolve().as_uri()

    def write_text(self, key: str, content: str) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return str(path)

    def read_text(self, key: str) -> str:
        return (self.root / key).read_text(encoding="utf-8")

    def list_keys(self, prefix: str) -> Iterator[str]:
        base = self.root / prefix
        if not base.exists():
            return
        for p in sorted(base.rglob("*")):
            if p.is_file():
                yield p.relative_to(self.root).as_posix()


class S3Storage:
    def __init__(self, bucket: str, prefix: str, region: str):
        import boto3  # imported lazily so local dev doesn't need AWS creds

        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.client = boto3.client("s3", region_name=region)
        self.uri_root = f"s3://{bucket}/{self.prefix}"

    def _full(self, key: str) -> str:
        return f"{self.prefix}/{key}" if self.prefix else key

    def write_text(self, key: str, content: str) -> str:
        full = self._full(key)
        self.client.put_object(
            Bucket=self.bucket,
            Key=full,
            Body=content.encode("utf-8"),
            ContentType="application/x-ndjson" if key.endswith(".ndjson") else "application/json",
            ServerSideEncryption="AES256",
        )
        return f"s3://{self.bucket}/{full}"

    def read_text(self, key: str) -> str:
        obj = self.client.get_object(Bucket=self.bucket, Key=self._full(key))
        return obj["Body"].read().decode("utf-8")

    def list_keys(self, prefix: str) -> Iterator[str]:
        paginator = self.client.get_paginator("list_objects_v2")
        strip = len(self.prefix) + 1 if self.prefix else 0
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self._full(prefix)):
            for obj in page.get("Contents", []):
                yield obj["Key"][strip:]


def get_storage(settings: Settings) -> Storage:
    if settings.storage_backend == "s3":
        assert settings.s3_bucket  # validated in load_settings
        return S3Storage(settings.s3_bucket, settings.s3_prefix, settings.aws_region)
    return LocalStorage(settings.local_data_dir)
