from dataclasses import replace

import boto3
from moto import mock_aws

from app.storage import ObjectStorage


@mock_aws
def test_s3_storage_save_materialize_and_delete(tmp_path, settings, monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket="zhihui-test")

    s3_settings = replace(
        settings,
        s3_bucket="zhihui-test",
        s3_endpoint_url="",
        s3_region="us-east-1",
        s3_access_key_id="testing",
        s3_secret_access_key="testing",
    )
    source = tmp_path / "source.txt"
    source.write_text("对象存储内容", encoding="utf-8")
    storage = ObjectStorage(s3_settings)
    storage_path = storage.save_file(source, "documents/test.txt")
    assert storage_path == "s3://zhihui-test/documents/test.txt"
    assert not source.exists()
    assert storage.exists(storage_path)
    with storage.materialize(storage_path) as restored:
        assert restored.read_text(encoding="utf-8") == "对象存储内容"
    storage.delete(storage_path)
    assert not storage.exists(storage_path)
