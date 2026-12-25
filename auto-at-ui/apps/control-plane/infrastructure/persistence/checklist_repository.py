"""Tenant-scoped persistence for uploaded checklists: uploads, checklists and their rows.

Every query filters on `tenant_id`. Later phases add their own methods here (analyses,
approvals, results); they do not edit the ones below.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from auto_at.contracts.checklist import ChecklistRow, ChecklistState
from domain.checklist import ChecklistConflict
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from infrastructure.persistence.models import (
    ArtifactModel,
    AuditEventModel,
    ChecklistAnalysisModel,
    ChecklistApprovalModel,
    ChecklistModel,
    ChecklistResultModel,
    ChecklistRowModel,
    ChecklistUploadModel,
    OutboxEventModel,
    ProjectExecutionPolicyModel,
    ProjectModel,
    TestCaseModel,
    TestRunModel,
)


@dataclass(frozen=True)
class RunView:
    """What the checklist needs to read back from one run it created."""

    run_id: UUID
    status: str
    result: dict[str, object] | None
    created_at: datetime
    # `(id, kind)` of the pictures of a scan run (kind `scan@...`); empty for any other run.
    artifacts: tuple[tuple[UUID, str], ...] = ()


class SqlAlchemyChecklistRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def commit(self) -> None:
        """Persist what is pending now, for the one case that must survive a raised refusal."""
        self._session.commit()

    # -- project ---------------------------------------------------------------------------------

    def project_exists(self, tenant_id: str, project_id: UUID) -> bool:
        return (
            self._session.scalar(
                select(ProjectModel.id).where(
                    ProjectModel.tenant_id == tenant_id, ProjectModel.id == project_id
                )
            )
            is not None
        )

    def allowed_origins(self, tenant_id: str, project_id: UUID) -> list[str] | None:
        """The project's execution allowlist, or None when it has no policy."""
        policy = self._session.scalar(
            select(ProjectExecutionPolicyModel).where(
                ProjectExecutionPolicyModel.tenant_id == tenant_id,
                ProjectExecutionPolicyModel.project_id == project_id,
            )
        )
        return None if policy is None else list(policy.allowed_origins)

    # -- uploads ---------------------------------------------------------------------------------

    def add_upload(
        self, *, tenant_id: str, upload_id: UUID, project_id: UUID, filename: str,
        content_type: str, size: int, sha256: str, storage_key: str, created_by: str,
    ) -> ChecklistUploadModel:
        """Insert; the partial unique index turns a concurrent twin into `duplicate_upload`."""
        upload = ChecklistUploadModel(
            id=upload_id, tenant_id=tenant_id, project_id=project_id, filename=filename,
            content_type=content_type, size=size, sha256=sha256, storage_key=storage_key,
            state="stored", created_by=created_by,
        )
        try:
            with self._session.begin_nested():
                self._session.add(upload)
                self._session.flush()
        except IntegrityError as error:
            existing = self.live_upload_by_sha(tenant_id, project_id, sha256)
            if existing is None:
                raise
            raise ChecklistConflict("duplicate_upload", upload_id=str(existing.id)) from error
        return upload

    def set_upload_state(self, upload: ChecklistUploadModel, state: str) -> None:
        upload.state = state
        self._session.flush()

    def get_upload(self, tenant_id: str, upload_id: UUID) -> ChecklistUploadModel | None:
        return self._session.scalar(
            select(ChecklistUploadModel).where(
                ChecklistUploadModel.tenant_id == tenant_id, ChecklistUploadModel.id == upload_id
            )
        )

    def live_upload_by_sha(
        self, tenant_id: str, project_id: UUID, sha256: str
    ) -> ChecklistUploadModel | None:
        return self._session.scalar(
            select(ChecklistUploadModel).where(
                ChecklistUploadModel.tenant_id == tenant_id,
                ChecklistUploadModel.project_id == project_id,
                ChecklistUploadModel.sha256 == sha256,
                ChecklistUploadModel.state != "deleted",
            )
        )

    # -- checklists ------------------------------------------------------------------------------

    def get_checklist(self, tenant_id: str, checklist_id: UUID) -> ChecklistModel | None:
        return self._session.scalar(
            select(ChecklistModel).where(
                ChecklistModel.tenant_id == tenant_id, ChecklistModel.id == checklist_id
            )
        )

    def project_of(self, tenant_id: str, upload_id: UUID) -> UUID | None:
        upload = self.get_upload(tenant_id, upload_id)
        return None if upload is None else upload.project_id

    def checklist_for_sheet(
        self, tenant_id: str, upload_id: UUID, sheet_name: str
    ) -> ChecklistModel | None:
        return self._session.scalar(
            select(ChecklistModel).where(
                ChecklistModel.tenant_id == tenant_id,
                ChecklistModel.upload_id == upload_id,
                ChecklistModel.sheet_name == sheet_name,
            )
        )

    def add_checklist(
        self, *, tenant_id: str, upload_id: UUID, sheet_name: str, column_map: dict[str, object],
        target_url: str, created_by: str, rows: Sequence[ChecklistRow],
    ) -> tuple[ChecklistModel, bool]:
        """Insert a checklist and its rows; a concurrent twin yields the winner, `created` False."""
        checklist = ChecklistModel(
            tenant_id=tenant_id, upload_id=upload_id, sheet_name=sheet_name,
            column_map=column_map, target_url=target_url, state="parsed", created_by=created_by,
        )
        try:
            with self._session.begin_nested():
                self._session.add(checklist)
                self._session.flush()
                self._session.add_all(
                    ChecklistRowModel(
                        tenant_id=tenant_id, checklist_id=checklist.id, **row.model_dump()
                    )
                    for row in rows
                )
                self._session.flush()
        except IntegrityError:
            existing = self.checklist_for_sheet(tenant_id, upload_id, sheet_name)
            if existing is None:
                raise
            return existing, False
        return checklist, True

    def list_checklists(self, tenant_id: str, project_id: UUID) -> list[ChecklistModel]:
        return list(
            self._session.scalars(
                select(ChecklistModel)
                .join(ChecklistUploadModel, ChecklistUploadModel.id == ChecklistModel.upload_id)
                .where(
                    ChecklistModel.tenant_id == tenant_id,
                    ChecklistUploadModel.project_id == project_id,
                )
                .order_by(ChecklistModel.created_at.desc(), ChecklistModel.id)
            )
        )

    def row_counts(self, tenant_id: str, checklist_ids: Sequence[UUID]) -> dict[UUID, int]:
        found = self._session.execute(
            select(ChecklistRowModel.checklist_id, func.count())
            .where(
                ChecklistRowModel.tenant_id == tenant_id,
                ChecklistRowModel.checklist_id.in_(checklist_ids),
            )
            .group_by(ChecklistRowModel.checklist_id)
        )
        return {checklist_id: count for checklist_id, count in found}

    def upload_filenames(
        self, tenant_id: str, upload_ids: Sequence[UUID]
    ) -> dict[UUID, str]:
        found = self._session.execute(
            select(ChecklistUploadModel.id, ChecklistUploadModel.filename).where(
                ChecklistUploadModel.tenant_id == tenant_id,
                ChecklistUploadModel.id.in_(upload_ids),
            )
        )
        return {upload_id: filename for upload_id, filename in found}

    def list_rows(self, tenant_id: str, checklist_id: UUID) -> list[ChecklistRowModel]:
        return list(
            self._session.scalars(
                select(ChecklistRowModel)
                .where(
                    ChecklistRowModel.tenant_id == tenant_id,
                    ChecklistRowModel.checklist_id == checklist_id,
                )
                .order_by(ChecklistRowModel.row_no)
            )
        )

    def class_counts(self, tenant_id: str, checklist_id: UUID) -> dict[str, int]:
        """Rows per `plan.row_class`; rows with no plan yet count as `unclassified`."""
        label = ChecklistRowModel.plan["row_class"].as_string()
        found = self._session.execute(
            select(label, func.count())
            .where(
                ChecklistRowModel.tenant_id == tenant_id,
                ChecklistRowModel.checklist_id == checklist_id,
            )
            .group_by(label)
        )
        return {(name or "unclassified"): count for name, count in found}

    def status_counts(self, tenant_id: str, checklist_id: UUID) -> dict[str, int]:
        """Results of the latest approved decision, by status (none before the first run)."""
        latest = (
            select(ChecklistApprovalModel.id)
            .where(
                ChecklistApprovalModel.tenant_id == tenant_id,
                ChecklistApprovalModel.checklist_id == checklist_id,
                ChecklistApprovalModel.approved.is_(True),
            )
            .order_by(ChecklistApprovalModel.created_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        found = self._session.execute(
            select(ChecklistResultModel.status, func.count())
            .where(
                ChecklistResultModel.tenant_id == tenant_id,
                ChecklistResultModel.approval_id == latest,
            )
            .group_by(ChecklistResultModel.status)
        )
        return {status: count for status, count in found}

    # -- analysis (phase 3) ----------------------------------------------------------------------

    def lock_checklist(self, tenant_id: str, checklist_id: UUID) -> ChecklistModel | None:
        """The checklist row, locked for the transaction: requests and edits run one at a time.

        `populate_existing` refreshes the row already loaded in this session, so `state` is read
        after the lock was granted, not before (a writer that committed meanwhile is seen)."""
        return self._session.scalar(
            select(ChecklistModel)
            .where(ChecklistModel.tenant_id == tenant_id, ChecklistModel.id == checklist_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def flush(self) -> None:
        self._session.flush()

    def add_analysis(
        self, *, tenant_id: str, checklist_id: UUID, batch_no: int, provider: str, model: str,
        prompt_version: str, input_hash: str, output: dict[str, object], created_by: str,
    ) -> ChecklistAnalysisModel:
        analysis = ChecklistAnalysisModel(
            tenant_id=tenant_id, checklist_id=checklist_id, batch_no=batch_no, provider=provider,
            model=model, prompt_version=prompt_version, input_hash=input_hash, output=output,
            state="queued", created_by=created_by,
        )
        self._session.add(analysis)
        self._session.flush()
        return analysis

    def analysis_by_hash(
        self, tenant_id: str, checklist_id: UUID, input_hash: str, batch_no: int
    ) -> ChecklistAnalysisModel | None:
        return self._session.scalar(
            select(ChecklistAnalysisModel).where(
                ChecklistAnalysisModel.tenant_id == tenant_id,
                ChecklistAnalysisModel.checklist_id == checklist_id,
                ChecklistAnalysisModel.input_hash == input_hash,
                ChecklistAnalysisModel.batch_no == batch_no,
            )
        )

    def claim_analysis(self, tenant_id: str, analysis_id: UUID) -> ChecklistAnalysisModel | None:
        """Move one batch from `queued` to `running`; None when it is not queued any more."""
        analysis = self._session.scalar(
            select(ChecklistAnalysisModel)
            .where(
                ChecklistAnalysisModel.tenant_id == tenant_id,
                ChecklistAnalysisModel.id == analysis_id,
                ChecklistAnalysisModel.state == "queued",
            )
            .with_for_update(skip_locked=True)
        )
        if analysis is not None:
            analysis.state = "running"
            self._session.flush()
        return analysis

    def list_analyses(self, tenant_id: str, checklist_id: UUID) -> list[ChecklistAnalysisModel]:
        return list(
            self._session.scalars(
                select(ChecklistAnalysisModel)
                .where(
                    ChecklistAnalysisModel.tenant_id == tenant_id,
                    ChecklistAnalysisModel.checklist_id == checklist_id,
                )
                .order_by(ChecklistAnalysisModel.created_at, ChecklistAnalysisModel.batch_no)
            )
        )

    def rows_by_numbers(
        self, tenant_id: str, checklist_id: UUID, row_nos: Sequence[int]
    ) -> list[ChecklistRowModel]:
        return list(
            self._session.scalars(
                select(ChecklistRowModel)
                .where(
                    ChecklistRowModel.tenant_id == tenant_id,
                    ChecklistRowModel.checklist_id == checklist_id,
                    ChecklistRowModel.row_no.in_(row_nos),
                )
                .order_by(ChecklistRowModel.row_no)
            )
        )

    def set_row_plan(
        self, row: ChecklistRowModel, plan: dict[str, object] | None, source: str | None,
        edited_by: str | None,
    ) -> None:
        row.plan, row.plan_source, row.edited_by = plan, source, edited_by
        self._session.flush()

    def clear_model_plans(self, tenant_id: str, checklist_id: UUID) -> None:
        """A failed analysis leaves no half-classified table behind."""
        self._session.execute(
            update(ChecklistRowModel)
            .where(
                ChecklistRowModel.tenant_id == tenant_id,
                ChecklistRowModel.checklist_id == checklist_id,
                ChecklistRowModel.plan_source == "model",
            )
            .values(plan=None, plan_source=None)
            .execution_options(synchronize_session="fetch")
        )

    def set_checklist_state(
        self, checklist: ChecklistModel, state: str, *, plan_hash: str | None = None,
        failure_reason: str | None = None,
    ) -> None:
        checklist.state = state
        checklist.failure_reason = failure_reason
        checklist.plan_hash = plan_hash
        self._session.flush()

    # -- resolve (phase 5) -----------------------------------------------------------------------

    def get_test_case(self, test_case_id: str) -> TestCaseModel | None:
        return self._session.get(TestCaseModel, test_case_id)

    def add_test_case(self, model: TestCaseModel) -> None:
        self._session.add(model)
        self._session.flush()

    def run_by_key(self, tenant_id: str, idempotency_key: str) -> RunView | None:
        """The run created under `idempotency_key` (`CreateRun` records it in the outbox)."""
        event = self._session.scalar(
            select(OutboxEventModel).where(
                OutboxEventModel.tenant_id == tenant_id,
                OutboxEventModel.idempotency_key == idempotency_key,
            )
        )
        if event is None:
            return None
        found = self._session.scalar(
            select(TestRunModel).where(
                TestRunModel.tenant_id == tenant_id,
                TestRunModel.id == UUID(str(event.payload["run_id"])),
            )
        )
        if found is None:
            return None
        pictures = self._session.execute(
            select(ArtifactModel.id, ArtifactModel.kind)
            .where(
                ArtifactModel.tenant_id == tenant_id,
                ArtifactModel.run_id == found.id,
                ArtifactModel.kind.like("scan@%"),
            )
            .order_by(ArtifactModel.kind)
        )
        return RunView(
            found.id, found.status, found.result, found.created_at,
            tuple((artifact_id, kind) for artifact_id, kind in pictures),
        )

    def set_page_map(self, checklist: ChecklistModel, document: dict[str, object] | None) -> None:
        """Keep the page map of the checklist; the same scan (same `run_id`) written again changes
        nothing. The map is read as `checklist.page_map`."""
        stored = checklist.page_map
        if (
            document is not None and stored is not None
            and stored.get("run_id") == document.get("run_id")
        ):
            return
        checklist.page_map = document
        self._session.flush()

    def set_row_resolve(self, row: ChecklistRowModel, resolve: dict[str, object] | None) -> None:
        if row.resolve != resolve:
            row.resolve = resolve
            self._session.flush()

    def mark_resolved(self, checklist: ChecklistModel, plan_hash: str) -> None:
        """`analyzed` -> `resolved` for exactly the plan the runs were made from."""
        checklist.state = ChecklistState.RESOLVED.value
        checklist.resolved_plan_hash = plan_hash
        self._session.flush()

    # -- approval, runs, results (phase 6) -------------------------------------------------------

    def set_state(self, checklist: ChecklistModel, state: str) -> None:
        """Only the state; `plan_hash` and `failure_reason` stay (unlike `set_checklist_state`)."""
        checklist.state = state
        self._session.flush()

    def approved_for_hash(
        self, tenant_id: str, checklist_id: UUID, plan_hash: str
    ) -> ChecklistApprovalModel | None:
        return self._session.scalar(
            select(ChecklistApprovalModel).where(
                ChecklistApprovalModel.tenant_id == tenant_id,
                ChecklistApprovalModel.checklist_id == checklist_id,
                ChecklistApprovalModel.plan_hash == plan_hash,
                ChecklistApprovalModel.approved.is_(True),
            )
        )

    def add_approval(
        self, *, tenant_id: str, checklist_id: UUID, plan_hash: str, approved: bool,
        decided_by: str, reason: str | None, plan_snapshot: dict[str, object] | None = None,
    ) -> ChecklistApprovalModel:
        approval = ChecklistApprovalModel(
            tenant_id=tenant_id, checklist_id=checklist_id, plan_hash=plan_hash,
            approved=approved, decided_by=decided_by, reason=reason,
            plan_snapshot=plan_snapshot,
        )
        self._session.add(approval)
        self._session.flush()
        return approval

    def latest_run_approval(
        self, tenant_id: str, checklist_id: UUID
    ) -> ChecklistApprovalModel | None:
        """The newest approved decision that has result rows (an edit leaves it in place)."""
        return self._session.scalar(
            select(ChecklistApprovalModel)
            .where(
                ChecklistApprovalModel.tenant_id == tenant_id,
                ChecklistApprovalModel.checklist_id == checklist_id,
                ChecklistApprovalModel.approved.is_(True),
                select(ChecklistResultModel.id)
                .where(ChecklistResultModel.approval_id == ChecklistApprovalModel.id)
                .exists(),
            )
            .order_by(ChecklistApprovalModel.created_at.desc())
            .limit(1)
        )

    def audit_exists(self, tenant_id: str, entity_id: UUID, action: str) -> bool:
        return (
            self._session.scalar(
                select(AuditEventModel.id)
                .where(
                    AuditEventModel.tenant_id == tenant_id,
                    AuditEventModel.entity_id == entity_id,
                    AuditEventModel.action == action,
                )
                .limit(1)
            )
            is not None
        )

    def results_of(self, tenant_id: str, approval_id: UUID) -> list[ChecklistResultModel]:
        return list(
            self._session.scalars(
                select(ChecklistResultModel).where(
                    ChecklistResultModel.tenant_id == tenant_id,
                    ChecklistResultModel.approval_id == approval_id,
                )
            )
        )

    def upsert_result(
        self, existing: ChecklistResultModel | None, *, tenant_id: str, checklist_id: UUID,
        approval_id: UUID, row_id: UUID, viewport: str, status: str, run_id: UUID | None,
        test_name: str | None, detail: dict[str, object],
    ) -> None:
        """One cell of (approval, row, viewport); an existing cell is reset, never duplicated."""
        if existing is None:
            self._session.add(ChecklistResultModel(
                tenant_id=tenant_id, checklist_id=checklist_id, approval_id=approval_id,
                row_id=row_id, viewport=viewport, status=status, run_id=run_id,
                test_name=test_name, detail=detail,
            ))
        else:
            existing.status, existing.run_id, existing.test_name = status, run_id, test_name
            existing.detail, existing.updated_at = detail, datetime.now(UTC)
        self._session.flush()

    def set_result(
        self, cell: ChecklistResultModel, status: str, detail: dict[str, object]
    ) -> None:
        cell.status, cell.detail, cell.updated_at = status, detail, datetime.now(UTC)
        self._session.flush()

    def run_views(self, tenant_id: str, run_ids: Sequence[UUID]) -> dict[UUID, RunView]:
        found = self._session.scalars(
            select(TestRunModel).where(
                TestRunModel.tenant_id == tenant_id, TestRunModel.id.in_(run_ids)
            )
        )
        return {run.id: RunView(run.id, run.status, run.result, run.created_at) for run in found}

    def screenshot_artifacts(
        self, tenant_id: str, run_ids: Sequence[UUID]
    ) -> dict[UUID, list[tuple[UUID, str, str]]]:
        """`(artifact id, kind, uri)` of the artifacts of each run; the caller picks the `.png`."""
        out: dict[UUID, list[tuple[UUID, str, str]]] = {}
        found = self._session.scalars(
            select(ArtifactModel)
            .where(ArtifactModel.tenant_id == tenant_id, ArtifactModel.run_id.in_(run_ids))
            .order_by(ArtifactModel.id)
        )
        for artifact in found:
            out.setdefault(artifact.run_id, []).append((artifact.id, artifact.kind, artifact.uri))
        return out

    # -- agent rows (phase 9) --------------------------------------------------------------------

    @property
    def session(self) -> Session:
        """The transaction of the use case; the agent rows write their Vision sessions in it."""
        return self._session

    def agent_cells(
        self, tenant_id: str, approval_id: UUID
    ) -> list[tuple[ChecklistRowModel, ChecklistResultModel]]:
        """`(row, desktop cell)` of every `agent` row of one approval, in row order."""
        found = self._session.execute(
            select(ChecklistRowModel, ChecklistResultModel)
            .join(ChecklistResultModel, ChecklistResultModel.row_id == ChecklistRowModel.id)
            .where(
                ChecklistResultModel.tenant_id == tenant_id,
                ChecklistResultModel.approval_id == approval_id,
                ChecklistResultModel.viewport == "desktop",
                ChecklistRowModel.plan["row_class"].as_string() == "agent",
            )
            .order_by(ChecklistRowModel.row_no)
        )
        return [(row, cell) for row, cell in found]

    def link_session(self, cell: ChecklistResultModel, session_id: UUID) -> None:
        cell.session_id, cell.updated_at = session_id, datetime.now(UTC)
        self._session.flush()
