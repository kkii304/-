from pathlib import Path

from app.config import Settings


def test_local_mode_ignores_remote_database_and_storage(
    monkeypatch,
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "local-data"
    monkeypatch.setenv("USE_LOCAL_DATA", "true")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/remote")
    monkeypatch.setenv("S3_BUCKET", "remote-bucket")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://example.invalid")

    settings = Settings.from_env()

    assert settings.data_dir == data_dir
    assert settings.db_path == data_dir / "zhihui.db"
    assert settings.database_url == ""
    assert settings.s3_bucket == ""
    assert settings.s3_endpoint_url == ""


def test_local_mode_is_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("USE_LOCAL_DATA", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/remote")
    monkeypatch.setenv("S3_BUCKET", "remote-bucket")

    settings = Settings.from_env()

    assert settings.database_url == "postgresql://example.invalid/remote"
    assert settings.s3_bucket == "remote-bucket"
