# file cấu hình các thông tin từ env
from functools import lru_cache
from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and an optional `.env` file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Auto-AT Control Plane"
    environment: str = "local"
    log_level: str = "INFO"
    json_logging_enabled: bool = True
    log_service_name: str = "auto-at-control-plane"
    auth_mode: str = "local"
    session_cookie_name: str = "auto_at_session"
    csrf_cookie_name: str = "auto_at_csrf"
    session_ttl_seconds: int = Field(default=28_800, ge=300, le=2_592_000)
    auth_login_max_attempts: int = Field(default=5, ge=1, le=100)
    dashboard_cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    port: int = Field(default=7000, ge=1, le=65535)
    ollama_model: str = "ollama:devstral-2"
    ollama_base_url: str = "http://127.0.0.1:11434"
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    huggingface_api_key: str | None = None
    gemini_api_key: str | None = Field(default=None, repr=False, exclude=True)
    huggingface_base_url: str = "https://router.huggingface.co/v1"
    agent_provider: str = "huggingface"
    agent_model: str = "Qwen/Qwen2.5-Coder-32B-Instruct"
    agent_fallback_enabled: bool = False
    agent_fallback_provider: str | None = None
    agent_fallback_model: str | None = None
    agent_evidence_metadata_enabled: bool = True
    agent_evidence_redacted_text_enabled: bool = True
    agent_evidence_screenshots_enabled: bool = False
    agent_step_max_tokens: int = Field(default=8_000, ge=1, le=100_000)
    agent_max_steps_per_run: int = Field(default=2, ge=1, le=10)
    agent_max_evidence_bytes_per_step: int = Field(default=250_000, ge=1_024, le=5_000_000)
    agent_max_concurrency: int = Field(default=1, ge=1, le=100)
    agent_generation_max_tokens: int = Field(default=4_000, ge=1, le=100_000)
    agent_generation_prompt_version: str = "test-generation-v5"
    agent_generation_redaction_policy_version: str = "generation-redaction-v1"
    vision_enabled: bool = False
    vision_trace_v4_enabled: bool = False
    # Opt-in browser-agent engine (`engine=agent_loop`); the planner stays the default.
    vision_agent_loop_enabled: bool = False
    vision_agent_snapshot_chars: int = Field(default=24_000, ge=4_000, le=24_000)
    # Opt-in agent evidence for the accuracy benchmark (ADR-040); each is independent and read only
    # by the processor (`job-worker`). Off keeps worker requests, traces and results unchanged.
    # A1: scroll offset and URL fingerprint on every confirmed click in `/trace`.
    vision_agent_click_context_enabled: bool = False
    # A2: `dom_path` locators for controls without an accessible name.
    vision_agent_dom_path_enabled: bool = False
    # A3: per-state page inventory of what the agent observed (`/result` `pages`).
    vision_agent_inventory_enabled: bool = False
    # ADR-047: share of same-task sessions that must repeat the modal assessment status before a
    # draft may be offered. A starting point measured on a fixture, not a proven constant.
    agent_task_consistency_threshold: float = Field(default=0.9, gt=0, le=1)
    codex_bridge_enabled: bool = False
    codex_bridge_id: UUID | None = None
    codex_bridge_allowed_tenant: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,200}$")
    codex_bridge_host_spool: str | None = None
    codex_bridge_container_spool: str = "/codex-jobs"
    codex_bridge_spool_owner_uid: int | None = Field(default=None, ge=1, le=2_147_483_647)
    codex_bridge_executable: str | None = None
    # One bridge container runs one CLI engine: `codex exec` or `claude -p`.
    codex_bridge_engine: Literal["codex", "claude"] = "codex"
    # Read-only mounted OAuth token file for `claude -p`; never an application secret.
    claude_bridge_token_file: str = "/bridge-secrets/claude-oauth-token"
    codex_bridge_heartbeat_seconds: float = Field(default=2, gt=0, le=2)
    codex_bridge_stale_seconds: float = Field(default=10, ge=3, le=10)
    codex_bridge_cancel_poll_seconds: float = Field(default=1, gt=0, le=2)
    codex_bridge_kill_grace_seconds: float = Field(default=3, gt=0, le=3)
    codex_bridge_max_pending: int = Field(default=10, ge=1, le=10)
    vision_provider: str = "huggingface"
    vision_model: str = "Qwen/Qwen3.8-27B:deepinfra"
    vision_raw_screenshot_transfer_accepted: bool = False
    vision_raw_screenshot_transfer_provider: str | None = None
    vision_max_steps: int = Field(default=3, ge=1, le=20)
    vision_max_screenshot_bytes: int = Field(default=1_000_000, ge=1_024, le=5_000_000)
    vision_max_session_seconds: int = Field(default=120, ge=1, le=3_600)
    vision_max_cost_usd: float = Field(default=0.25, gt=0, le=1_000)
    vision_max_requests_per_minute: int = Field(default=5, ge=1, le=10_000)
    # Fernet key supplied only through environment/secret configuration.  Vision
    # submission remains unavailable when an enabled tenant has not configured it.
    vision_intent_encryption_key: str | None = None
    vision_intent_retention_days: int = Field(default=60, ge=1, le=60)
    # Separate deployment-secret namespace for privileged diagnostic evidence.
    vision_debug_evidence_encryption_key: str | None = None
    vision_debug_evidence_key_id: str | None = None
    vision_debug_evidence_previous_encryption_key: str | None = None
    vision_debug_evidence_previous_key_id: str | None = None
    vision_debug_evidence_retention_days: int = Field(default=7, ge=7, le=7)
    vision_debug_evidence_cleanup_interval_seconds: int = Field(default=3_600, ge=60, le=86_400)
    vision_debug_evidence_cleanup_batch_size: int = Field(default=100, ge=1, le=1_000)
    vision_worker_secret: str | None = None
    google_drive_service_account_file: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE", "GOOGLE_APPLICATION_CREDENTIALS"
        ),
    )
    google_drive_oauth_client_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GOOGLE_DRIVE_OAUTH_CLIENT_ID", "GOOGLE_CLIENT_ID"),
    )
    google_drive_oauth_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GOOGLE_DRIVE_OAUTH_CLIENT_SECRET", "GOOGLE_CLIENT_SECRET"),
    )
    google_drive_oauth_refresh_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GOOGLE_DRIVE_OAUTH_REFRESH_TOKEN", "GOOGLE_REFRESH_TOKEN"),
    )
    google_drive_vision_folder_id: str | None = None
    google_drive_vision_delete_after_delivery: bool = False
    vision_temporary_url_ttl_seconds: int = Field(default=60, ge=1, le=60)
    agent_reporting_prompt_version: str = "run-review-v2"
    database_url: str = "postgresql://auto_at:local-development-only@127.0.0.1:5432/auto_at"
    rustfs_endpoint: str = "http://127.0.0.1:9000"
    rustfs_access_key: str = "rustfsadmin"
    rustfs_secret_key: str = "rustfsadmin"
    rustfs_bucket: str = "auto-at-artifacts"
    rustfs_secure: bool = False
    rustfs_region: str = "us-east-1"
    rustfs_path_style: bool = True
    artifact_upload_max_bytes: int = Field(default=100_000_000, ge=1_024, le=1_000_000_000)
    # Uploaded QA checklists (untrusted xlsx/csv): size, zip-bomb and row limits.
    checklist_upload_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1_024, le=50_000_000)
    checklist_zip_max_entries: int = Field(default=500, ge=1, le=10_000)
    checklist_zip_max_uncompressed_bytes: int = Field(
        default=50 * 1024 * 1024, ge=1_024, le=500_000_000
    )
    checklist_zip_max_ratio: int = Field(default=100, ge=1, le=10_000)
    checklist_max_rows: int = Field(default=500, ge=1, le=5_000)
    # Read from the analysis (phase 3) and the run (phase 6) steps; defined here with the rest.
    # Below this the proposal becomes `manual`; between this and the dashboard's "not sure" label
    # (0.6) the proposal is kept (ADR-049 addendum D18).
    checklist_min_confidence: float = Field(default=0.3, ge=0, le=1)
    checklist_analysis_batch_rows: int = Field(default=35, ge=1, le=200)
    # Decision D20: planning opens the target page once, read-only, and sends its outline (roles
    # and names) to the analysis model with the rows. False never opens the page when planning.
    checklist_page_grounding: bool = True
    # How long a batch waits for that page run, counted from the run's creation (the wait for a
    # free worker is part of it, and the scan alone can take up to 65 s). After it the batch is
    # planned from the checklist text alone.
    checklist_page_wait_seconds: int = Field(default=150, ge=0, le=600)
    # A checklist run waits behind the worker slots, so its deadline is this base plus
    # `checklist_run_seconds_each` for every round of `run_dispatch_max_concurrent_runs` runs.
    checklist_run_deadline_seconds: int = Field(default=600, ge=1, le=7_200)
    checklist_run_seconds_each: int = Field(default=30, ge=1, le=600)
    # Decision D16: false lets one person approve their own plan; true refuses an author
    # (`reviewer_is_author`). The same value is sent to the screens as `second_person_required`.
    checklist_require_second_approver: bool = False
    # Commit of the running build (env GIT_SHA), recorded with each approved checklist plan.
    git_sha: str | None = None
    playwright_worker_url: str = "http://127.0.0.1:7100"
    worker_progress_callback_secret: str | None = None
    # Read side of the log store (ADR-052). No default URL: unset answers 503 (unconfigured).
    clickhouse_url: str | None = None
    clickhouse_reader_user: str = "log_reader"
    clickhouse_reader_password: str | None = None
    # Staging-only shared volume used between the worker and workflow promoter.
    artifact_root: str = "/tmp/auto-at-artifacts"
    artifact_retention_cleanup_interval_seconds: int = Field(default=3_600, ge=60, le=86_400)
    # Run dispatch lane (ADR-053): a claim/lease queue on `outbox_events`.
    # Runs sent to the runner at once by one worker (one claim loop each).
    run_dispatch_max_concurrent_runs: int = Field(default=2, ge=1, le=10)
    # A claimed event is lost to its worker when the lease runs out; the owner renews it every
    # `run_dispatch_lease_renew_seconds`, which must stay under half the lease.
    run_dispatch_lease_seconds: int = Field(default=60, ge=10, le=600)
    run_dispatch_lease_renew_seconds: int = Field(default=20, ge=1, le=300)
    run_dispatch_poll_interval_seconds: float = Field(default=1.0, ge=0.1, le=60.0)
    # From `requested_at`, so it counts the wait for a free slot and every retry.
    run_dispatch_deadline_seconds: int = Field(default=1_200, ge=1, le=7_200)
    run_dispatch_retry_initial_seconds: int = Field(default=1, ge=1, le=300)
    run_dispatch_retry_maximum_seconds: int = Field(default=30, ge=1, le=600)
    run_dispatch_retry_maximum_attempts: int = Field(default=3, ge=1, le=10)

    def checklist_deadline_seconds(self, runs: int) -> int:
        """Seconds a checklist waits for each of `runs` runs created together (queue included)."""
        rounds = -(-max(runs, 0) // self.run_dispatch_max_concurrent_runs)
        return self.checklist_run_deadline_seconds + rounds * self.checklist_run_seconds_each

    @model_validator(mode="after")
    def validate_run_dispatch(self) -> "Settings":
        if self.run_dispatch_lease_renew_seconds * 2 >= self.run_dispatch_lease_seconds:
            raise ValueError("run dispatch lease renewal must be under half the lease")
        return self

    @model_validator(mode="after")
    def validate_codex_bridge(self) -> "Settings":
        for value in (self.codex_bridge_host_spool, self.codex_bridge_container_spool,
                      self.codex_bridge_executable):
            if value is None:
                continue
            windows, posix = PureWindowsPath(value), PurePosixPath(value)
            if (not (windows.is_absolute() or posix.is_absolute())
                    or ".." in windows.parts or ".." in posix.parts
                    or any(ord(c) < 32 for c in value) or '"' in value
                    or value.startswith(("\\\\", "//"))):
                raise ValueError("Codex paths must be absolute local paths without traversal")
        executable = self.codex_bridge_executable
        allowed = {"codex.exe", "codex"} if self.codex_bridge_engine == "codex" else {"claude"}
        if executable and PureWindowsPath(executable).name.lower() not in allowed:
            raise ValueError("bridge requires a fixed native executable, not a shell or shim")
        if self.codex_bridge_enabled and (
            self.environment != "local" or not self.codex_bridge_id
            or not self.codex_bridge_allowed_tenant or not self.codex_bridge_host_spool
            or not executable
        ):
            raise ValueError("enabled Codex bridge requires explicit local tenant, ID and paths")
        if self.codex_bridge_stale_seconds <= self.codex_bridge_heartbeat_seconds:
            raise ValueError("bridge stale limit must exceed heartbeat interval")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
