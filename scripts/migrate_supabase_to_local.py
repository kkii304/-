from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import socket
import sqlite3
import sys
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlsplit

import boto3
import httpx
import psycopg
from dotenv import dotenv_values
from psycopg.rows import dict_row

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Database


TABLE_ORDER = [
    "users",
    "sessions",
    "workspaces",
    "workspace_members",
    "workspace_invitations",
    "knowledge_bases",
    "knowledge_base_members",
    "documents",
    "chunks",
    "audit_events",
    "jobs",
    "topics",
    "topic_documents",
    "conversations",
    "messages",
    "auth_tokens",
    "phone_codes",
    "collab_pages",
    "collab_updates",
    "collab_comments",
    "notes",
    "collab_versions",
    "collab_knowledge_items",
    "workspace_model_configs",
    "workspace_quotas",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Copy the Supabase PostgreSQL data into an isolated local SQLite runtime."
    )
    parser.add_argument("--source-url", help="Defaults to DATABASE_URL from .env")
    parser.add_argument("--target-dir", default="local-data")
    parser.add_argument("--retry-rounds", type=int, default=3)
    parser.add_argument("--connect-timeout", type=int, default=8)
    parser.add_argument(
        "--transport",
        choices=("auto", "postgres", "rest"),
        default="auto",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing target directory after a successful migration.",
    )
    return parser.parse_args()


def database_candidates(
    database_url: str,
    rounds: int,
    timeout_seconds: int,
):
    parts = urlsplit(database_url)
    if parts.scheme not in {"postgres", "postgresql"}:
        raise ValueError("The source URL must be PostgreSQL")
    userinfo, hostpart = parts.netloc.rsplit("@", 1)
    username, _, password = userinfo.partition(":")
    host = hostpart.split(":", 1)[0]
    original_port = int(hostpart.split(":", 1)[1]) if ":" in hostpart else 5432
    query = dict(parse_qsl(parts.query))
    database = unquote(parts.path.lstrip("/")) or "postgres"
    addresses = sorted(
        {
            entry[4][0]
            for entry in socket.getaddrinfo(
                host,
                original_port,
                socket.AF_INET,
                socket.SOCK_STREAM,
            )
        }
    )
    ports = [original_port]
    if 6543 not in ports:
        ports.append(6543)
    for round_number in range(rounds):
        for port in ports:
            for address in addresses:
                yield {
                    "host": host,
                    "hostaddr": address,
                    "port": port,
                    "user": unquote(username),
                    "password": unquote(password),
                    "dbname": database,
                    "sslmode": query.get("sslmode", "require"),
                    "connect_timeout": timeout_seconds,
                    "row_factory": dict_row,
                    "prepare_threshold": None,
                    "_round": round_number + 1,
                }


def connect_source(database_url: str, rounds: int, timeout_seconds: int):
    last_error = None
    for candidate in database_candidates(database_url, rounds, timeout_seconds):
        label = (
            f"round={candidate['_round']} "
            f"{candidate['hostaddr']}:{candidate['port']}"
        )
        params = {key: value for key, value in candidate.items() if not key.startswith("_")}
        try:
            connection = psycopg.connect(**params)
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            print(f"source_connection=ok {label}")
            return connection
        except Exception as exc:
            last_error = exc
            print(f"source_connection=failed {label} type={type(exc).__name__}")
    raise RuntimeError("Could not connect to Supabase after all retries") from last_error


class SupabaseRestSource:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        headers = {
            "apikey": api_key,
            "Accept": "application/json",
        }
        if api_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {api_key}"
        self.client = httpx.Client(
            timeout=60,
            headers=headers,
        )

    def fetch_rows(
        self,
        table: str,
        columns: list[str],
        *,
        order: str = "",
    ) -> list[dict]:
        rows: list[dict] = []
        page_size = 500
        offset = 0
        selected = ",".join(quote(column, safe="") for column in columns)
        while True:
            params = {"select": selected}
            if order:
                params["order"] = order
            response = self.client.get(
                f"{self.base_url}/rest/v1/{quote(table, safe='')}",
                params=params,
                headers={"Range": f"{offset}-{offset + page_size - 1}"},
            )
            response.raise_for_status()
            page = response.json()
            rows.extend(page)
            if len(page) < page_size:
                break
            offset += page_size
        return rows

    def close(self) -> None:
        self.client.close()


def normalize_value(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return base64.b64encode(raw).decode("ascii")
    return value


def safe_destination(root: Path, key: str) -> Path:
    root = root.resolve()
    destination = (root / key).resolve()
    if destination != root and root not in destination.parents:
        raise ValueError(f"Unsafe storage key: {key}")
    return destination


def copy_storage_files(
    env: dict[str, str],
    source_rows: list[dict],
    upload_dir: Path,
) -> tuple[list[dict], list[str]]:
    bucket = env.get("S3_BUCKET", "").strip()
    client = None
    if bucket:
        client = boto3.client(
            "s3",
            endpoint_url=env.get("S3_ENDPOINT_URL", "").strip() or None,
            region_name=env.get("S3_REGION", "auto").strip() or "auto",
            aws_access_key_id=env.get("S3_ACCESS_KEY_ID", "").strip() or None,
            aws_secret_access_key=env.get("S3_SECRET_ACCESS_KEY", "").strip() or None,
        )
    missing: list[str] = []
    copied = 0
    for row in source_rows:
        storage_path = str(row.get("storage_path") or "")
        if not storage_path:
            missing.append(f"document:{row.get('id')}:empty-storage-path")
            continue
        try:
            if storage_path.startswith("s3://"):
                source_bucket, key = storage_path[5:].split("/", 1)
                destination = safe_destination(upload_dir, key)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if client is None:
                    raise RuntimeError("S3 client is not configured")
                client.download_file(source_bucket, key, str(destination))
            else:
                source = Path(storage_path)
                if not source.exists():
                    raise FileNotFoundError(str(source))
                relative = Path(source.name)
                destination = safe_destination(
                    upload_dir,
                    str(relative),
                )
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
            row["storage_path"] = str(destination)
            copied += 1
        except Exception as exc:
            missing.append(
                f"document:{row.get('id')}:{type(exc).__name__}:{exc}"
            )
    print(f"storage_files_copied={copied} missing={len(missing)}")
    return source_rows, missing


def copy_table(
    source,
    rest_source: SupabaseRestSource | None,
    sqlite_connection: sqlite3.Connection,
    table: str,
) -> int:
    columns = [
        row[1]
        for row in sqlite_connection.execute(f'PRAGMA table_info("{table}")')
    ]
    if not columns:
        print(f"table={table} target_missing=true")
        return 0
    quoted = ", ".join(f'"{column}"' for column in columns)
    try:
        if rest_source:
            rows = rest_source.fetch_rows(table, columns)
        else:
            with source.cursor() as cursor:
                cursor.execute(f'SELECT {quoted} FROM "{table}"')
                rows = cursor.fetchall()
    except psycopg.errors.UndefinedTable:
        print(f"table={table} source_missing=true")
        return 0
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            print(f"table={table} source_missing=true")
            return 0
        raise
    placeholders = ", ".join("?" for _ in columns)
    insert_sql = (
        f'INSERT OR REPLACE INTO "{table}" ({quoted}) VALUES ({placeholders})'
    )
    payload = [
        tuple(normalize_value(row.get(column)) for column in columns)
        for row in rows
    ]
    if payload:
        sqlite_connection.executemany(insert_sql, payload)
    print(f"table={table} rows={len(payload)}")
    return len(payload)


def main() -> int:
    args = parse_args()
    root = Path(__file__).resolve().parents[1]
    env = {
        key: value
        for key, value in os.environ.items()
    }
    env.update(
        {
            key: str(value)
            for key, value in dotenv_values(root / ".env").items()
            if value is not None
        }
    )
    migration_env_path = root / ".env.migration"
    if migration_env_path.exists():
        env.update(
            {
                key: str(value)
                for key, value in dotenv_values(migration_env_path).items()
                if value is not None
            }
        )
    source_url = args.source_url or env.get("DATABASE_URL", "")
    rest_key = env.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    rest_url = env.get("SUPABASE_URL", "").strip()
    if not rest_url:
        s3_endpoint = env.get("S3_ENDPOINT_URL", "").strip()
        if s3_endpoint:
            storage_host = urlsplit(s3_endpoint).hostname or ""
            if storage_host.endswith(".storage.supabase.co"):
                rest_url = f"https://{storage_host.removesuffix('.storage.supabase.co')}.supabase.co"
    if not source_url and not (rest_url and rest_key):
        raise RuntimeError(
            "DATABASE_URL or SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY is required"
        )

    target_dir = (root / args.target_dir).resolve()
    if target_dir.exists() and not args.force:
        raise RuntimeError(f"Target already exists: {target_dir}")
    staging_dir = root / f".local-data-migrating-{int(time.time())}"
    if staging_dir.exists():
        raise RuntimeError(f"Staging directory already exists: {staging_dir}")
    staging_dir.mkdir(parents=True)
    target_db = staging_dir / "zhihui.db"
    target_upload = staging_dir / "uploads"
    target_upload.mkdir(parents=True)

    source = None
    rest_source = None
    use_rest = args.transport == "rest" or (
        args.transport == "auto" and bool(rest_url and rest_key)
    )
    if use_rest:
        if not (rest_url and rest_key):
            raise RuntimeError("REST transport requires SUPABASE_URL and key")
        rest_source = SupabaseRestSource(rest_url, rest_key)
        print("source_transport=rest")
    else:
        try:
            source = connect_source(
                source_url,
                rounds=max(1, args.retry_rounds),
                timeout_seconds=max(3, args.connect_timeout),
            )
        except RuntimeError:
            if not (rest_url and rest_key):
                raise
            rest_source = SupabaseRestSource(rest_url, rest_key)
            print("source_transport=rest_fallback")
    try:
        Database(target_db).initialize()
        sqlite_connection = sqlite3.connect(target_db, timeout=30)
        counts: dict[str, int] = {}
        storage_missing: list[str] = []
        try:
            sqlite_connection.execute("PRAGMA foreign_keys = OFF")
            document_columns = [
                row[1]
                for row in sqlite_connection.execute(
                    'PRAGMA table_info("documents")'
                )
            ]
            if rest_source:
                documents = rest_source.fetch_rows(
                    "documents",
                    document_columns,
                    order="created_at.asc,id.asc",
                )
            else:
                quoted_document_columns = ", ".join(
                    f'"{column}"' for column in document_columns
                )
                with source.cursor() as cursor:
                    cursor.execute(
                        f'SELECT {quoted_document_columns} FROM documents '
                        "ORDER BY created_at, id"
                    )
                    documents = list(cursor.fetchall())
            documents, storage_missing = copy_storage_files(
                env,
                documents,
                target_upload,
            )
            columns = [
                row[1]
                for row in sqlite_connection.execute(
                    'PRAGMA table_info("documents")'
                )
            ]
            quoted = ", ".join(f'"{column}"' for column in columns)
            placeholders = ", ".join("?" for _ in columns)
            if documents:
                sqlite_connection.executemany(
                    f'INSERT OR REPLACE INTO "documents" ({quoted}) '
                    f"VALUES ({placeholders})",
                    [
                        tuple(
                            normalize_value(document.get(column))
                            for column in columns
                        )
                        for document in documents
                    ],
                )
            counts["documents"] = len(documents)
            print(f"table=documents rows={len(documents)}")

            for table in TABLE_ORDER:
                if table == "documents":
                    continue
                counts[table] = copy_table(
                    source,
                    rest_source,
                    sqlite_connection,
                    table,
                )
            sqlite_connection.commit()
            violations = list(
                sqlite_connection.execute("PRAGMA foreign_key_check")
            )
            if violations:
                raise RuntimeError(
                    f"SQLite foreign key validation failed: {violations[:5]}"
                )
        finally:
            sqlite_connection.close()
    finally:
        if source:
            source.close()
        if rest_source:
            rest_source.close()

    source_secret = root / "data" / ".model_secret"
    if source_secret.exists():
        shutil.copy2(source_secret, staging_dir / ".model_secret")
    source_collab = root / "data" / "collab"
    if source_collab.exists():
        shutil.copytree(
            source_collab,
            staging_dir / "collab",
            dirs_exist_ok=True,
        )

    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "source": {
            "scheme": "postgresql",
            "host": (
                urlsplit(source_url).hostname
                if source_url.startswith(("postgres://", "postgresql://"))
                else urlsplit(rest_url).hostname
            ),
            "transport": "rest" if rest_source else "postgres",
        },
        "tables": counts,
        "storage_missing": storage_missing,
    }
    (staging_dir / "migration-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if target_dir.exists():
        backup_dir = target_dir.with_name(
            f"{target_dir.name}-backup-{int(time.time())}"
        )
        target_dir.rename(backup_dir)
        print(f"previous_target_backup={backup_dir}")
    staging_dir.rename(target_dir)
    print(f"migration=ok target={target_dir}")
    print(f"database={target_dir / 'zhihui.db'}")
    print(f"uploads={target_dir / 'uploads'}")
    if storage_missing:
        print(f"storage_warnings={len(storage_missing)}")
        for warning in storage_missing[:20]:
            print(f"warning={warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
