"""Checklist analysis jobs beneath their own private directory (`.checklist` under the spool).

The authorization, claim, cancel, receipt and reconcile mechanics are `GenerationSpool`'s and are
reused unchanged; only the job and response types, and the three files a job carries, differ. The
generation classes are pinned to `CodexGenerationJob` and are deliberately left untouched.
"""

import hashlib
import os
from datetime import UTC, datetime
from uuid import uuid4

from auto_at.contracts.checklist_analysis import (
    ChecklistAnalysisJob,
    ChecklistAnalysisResponse,
    analysis_schema,
)
from auto_at.contracts.codex_bridge import canonical_bytes, content_hash

from infrastructure.codex_bridge.generation_spool import GenerationSpool
from infrastructure.codex_bridge.spool import SpoolError

RESPONSE_LIMIT = 131_072


class ChecklistSpool(GenerationSpool):
    def load(self, job_id):
        request = ChecklistAnalysisJob.model_validate_json(
            self.read_file(self.path(job_id), "request.json", 16_384),
        )
        self._scope(request)
        if request.job_id != job_id:
            raise SpoolError("analysis identity mismatch")
        return request

    def publish(self, request, payload):
        """Write request, row payload and the response schema as one atomic directory."""
        self._scope(request)
        if not request.created_at <= datetime.now(UTC) < request.deadline:
            raise SpoolError("analysis deadline expired")
        if len(payload) != request.input_bytes or hashlib.sha256(payload).hexdigest() != (
            request.input_hash
        ):
            raise SpoolError("analysis input mismatch")
        with self.lock():
            if len(self.jobs()) >= self.max_pending:
                raise SpoolError("analysis queue full")
            target = self.path(request.job_id)
            if target.exists():
                raise SpoolError("analysis request already published")
            staging = self.root / f".staging-{uuid4()}"
            staging.mkdir(mode=0o700)
            try:
                self._write(staging, "request.json", canonical_bytes(request), exclusive=True)
                self._write(staging, "generation.json", payload, exclusive=True)
                self._write(staging, "response.schema.json", analysis_schema(), exclusive=True)
                if self.owner_uid is not None:
                    os.chown(staging, self.owner_uid, -1)
                staging.rename(target)
            finally:
                if staging.exists():
                    self._remove(staging)

    def result(self, request):
        self._scope(request)
        try:
            response = ChecklistAnalysisResponse.model_validate_json(
                self.read_file(self.path(request.job_id), "response.json", RESPONSE_LIMIT),
            )
        except FileNotFoundError:
            return None
        if response.request_hash != content_hash(request):
            raise SpoolError("analysis response mismatch")
        return response
