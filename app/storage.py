from __future__ import annotations

import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .config import Settings


class ObjectStorage:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.use_s3 = bool(settings.s3_bucket)
        self._client = None
        if self.use_s3:
            import boto3

            self._client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url or None,
                region_name=settings.s3_region or "auto",
                aws_access_key_id=settings.s3_access_key_id or None,
                aws_secret_access_key=settings.s3_secret_access_key or None,
            )

    def save_file(self, source: Path, key: str, *, move: bool = True) -> str:
        if self.use_s3:
            self._client.upload_file(str(source), self.settings.s3_bucket, key)
            if move:
                source.unlink(missing_ok=True)
            return f"s3://{self.settings.s3_bucket}/{key}"
        destination = self.settings.upload_dir / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        if move:
            source.replace(destination)
        else:
            shutil.copy2(source, destination)
        return str(destination)

    @contextmanager
    def materialize(self, storage_path: str, *, suffix: str = ""):
        if not storage_path.startswith("s3://"):
            path = Path(storage_path)
            yield path
            return
        bucket, key = storage_path[5:].split("/", 1)
        temporary_path = None
        with tempfile.NamedTemporaryFile(
            suffix=suffix or Path(key).suffix,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        try:
            self._client.download_file(bucket, key, str(temporary_path))
            yield temporary_path
        finally:
            temporary_path.unlink(missing_ok=True)

    def delete(self, storage_path: str) -> None:
        if storage_path.startswith("s3://"):
            bucket, key = storage_path[5:].split("/", 1)
            self._client.delete_object(Bucket=bucket, Key=key)
        else:
            Path(storage_path).unlink(missing_ok=True)

    def exists(self, storage_path: str) -> bool:
        if storage_path.startswith("s3://"):
            bucket, key = storage_path[5:].split("/", 1)
            try:
                self._client.head_object(Bucket=bucket, Key=key)
                return True
            except Exception:
                return False
        return Path(storage_path).exists()


_STORAGE_CACHE: dict[tuple, ObjectStorage] = {}


def get_storage(settings: Settings) -> ObjectStorage:
    key = (
        settings.s3_bucket,
        settings.s3_endpoint_url,
        settings.s3_region,
        settings.s3_access_key_id,
        settings.s3_secret_access_key,
        str(settings.upload_dir),
    )
    if key not in _STORAGE_CACHE:
        _STORAGE_CACHE[key] = ObjectStorage(settings)
    return _STORAGE_CACHE[key]
