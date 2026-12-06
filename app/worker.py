from __future__ import annotations

import json
import logging
import shutil
import threading
from pathlib import Path
from typing import Any

from .config import Settings
from .db import Database
from .ingestion import extract_archive_safely, ingest_path, reprocess_document
from .model_config import effective_settings


logger = logging.getLogger("zhihui.worker")


class JobWorker:
    def __init__(self, database: Database, settings: Settings):
        self.database = database
        self.settings = settings
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="zhihui-job-worker",
            daemon=True,
        )

    def start(self) -> None:
        self.database.recover_interrupted_jobs()
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                job = self.database.claim_next_job()
                if not job:
                    self._stop.wait(0.5)
                    continue
                self._process(job)
            except Exception:
                logger.exception("Unexpected worker failure")
                self._stop.wait(1)

    def _process(self, job: dict[str, Any]) -> None:
        try:
            payload = json.loads(job["payload_json"])
            if job["kind"] == "document":
                result = self._process_document(payload)
            elif job["kind"] == "archive":
                result = self._process_archive(payload)
            else:
                raise ValueError(f"未知任务类型：{job['kind']}")
            if result.get("failed"):
                self.database.fail_job(
                    job["id"],
                    result.get("error", "处理失败"),
                    retry=False,
                )
            else:
                self.database.complete_job(job["id"], result)
        except Exception as exc:
            logger.exception("Job %s failed", job["id"])
            self.database.fail_job(job["id"], str(exc))

    def _process_document(self, payload: dict[str, Any]) -> dict[str, Any]:
        document = self.database.get_document(payload["document_id"], payload["kb_id"])
        if not document:
            return {"failed": True, "error": "文件记录不存在"}
        kb = self.database.get_knowledge_base(payload["kb_id"])
        process_settings = (
            effective_settings(self.database, self.settings, kb["workspace_id"])
            if kb
            else self.settings
        )
        updated = reprocess_document(
            database=self.database,
            settings=process_settings,
            document=document,
            user_id=payload["user_id"],
        )
        if updated.get("status") != "ready":
            return {
                "failed": True,
                "error": updated.get("error", "文件处理失败"),
                "document_id": updated.get("id"),
            }
        return {
            "failed": False,
            "document_id": updated["id"],
            "status": "ready",
            "chunk_count": updated.get("chunk_count", 0),
        }

    def _process_archive(self, payload: dict[str, Any]) -> dict[str, Any]:
        archive_path = Path(payload["archive_path"])
        extract_dir = Path(payload["extract_dir"])
        documents: list[dict[str, Any]] = []
        skipped: list[str] = []
        kb = self.database.get_knowledge_base(payload["kb_id"])
        process_settings = (
            effective_settings(self.database, self.settings, kb["workspace_id"])
            if kb
            else self.settings
        )
        try:
            extracted = extract_archive_safely(
                archive_path=archive_path,
                destination=extract_dir,
                settings=process_settings,
            )
            skipped = extracted.skipped
            for child_path, display_name, child_ext in extracted.files:
                documents.append(
                    ingest_path(
                        database=self.database,
                        settings=process_settings,
                        kb_id=payload["kb_id"],
                        user_id=payload["user_id"],
                        source_path=child_path,
                        display_name=display_name,
                        ext=child_ext,
                    )
                )
            self.database.add_audit_event(
                user_id=payload["user_id"],
                action="archive.process",
                resource_type="knowledge_base",
                resource_id=payload["kb_id"],
                metadata={
                    "name": payload["original_name"],
                    "extracted": len(documents),
                    "skipped": len(skipped),
                },
            )
            return {
                "failed": False,
                "document_ids": [item.get("id") for item in documents],
                "skipped": skipped,
            }
        finally:
            if (
                extract_dir.parent == archive_path.parent
                and extract_dir.name.startswith("extract-")
                and extract_dir.exists()
            ):
                shutil.rmtree(extract_dir)
