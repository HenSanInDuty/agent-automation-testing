"""Checksum-verified, tenant-scoped RustFS object storage adapter."""

import hashlib
from time import sleep
from urllib.parse import urlparse
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from config import Settings
from domain.entities import ArtifactRecord, VisualOperationFrameRecord, VisualReplayFrameRecord

# Seconds between verified read attempts of an operation frame (about 1.1 s total).
OPERATION_FRAME_READ_RETRY_DELAYS = (0.05, 0.15, 0.3, 0.6)


class ArtifactStorageError(RuntimeError):
    """Safe storage failure: never surface provider diagnostics to callers."""


def checklist_source_key(tenant_id: str, upload_id: UUID) -> str:
    """The only key an uploaded checklist file may live under."""
    if not tenant_id or "/" in tenant_id or ".." in tenant_id:
        raise ValueError("checklist storage key is invalid")
    return f"tenants/{tenant_id}/checklists/{upload_id}/source.bin"


class RustFSArtifactStore:
    def __init__(self, settings: Settings, client=None) -> None:
        self._settings = settings
        self._bucket = settings.rustfs_bucket
        self._client = client or boto3.client(
            "s3",
            endpoint_url=settings.rustfs_endpoint,
            aws_access_key_id=settings.rustfs_access_key,
            aws_secret_access_key=settings.rustfs_secret_key,
            region_name=settings.rustfs_region,
            use_ssl=settings.rustfs_secure,
            config=Config(
                s3={"addressing_style": "path" if settings.rustfs_path_style else "virtual"}
            ),
        )
        self._bucket_ready = client is not None

    def put_verified(
        self, key: str, content: bytes, checksum: str, content_type: str | None
    ) -> str:
        self._validate_key(key)
        if hashlib.sha256(content).hexdigest() != checksum:
            raise ValueError("artifact checksum verification failed")
        try:
            self._ensure_bucket()
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=content,
                ContentType=content_type or "application/octet-stream",
                Metadata={"sha256": checksum},
            )
            head = self._client.head_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("artifact upload failed") from error
        if (
            head.get("ContentLength") != len(content)
            or head.get("Metadata", {}).get("sha256") != checksum
        ):
            raise ArtifactStorageError("artifact upload verification failed")
        return f"s3://{self._bucket}/{key}"

    def read_verified_bytes(self, artifact: ArtifactRecord, max_bytes: int) -> bytes:
        key = self._key_for_artifact(artifact)
        if artifact.size > max_bytes:
            raise ValueError("artifact exceeds the configured raw-byte cap")
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=key)
            if (
                head.get("ContentLength") != artifact.size
                or head.get("Metadata", {}).get("sha256") != artifact.checksum
            ):
                raise ValueError("artifact checksum verification failed")
            content = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("artifact read failed") from error
        if (
            len(content) != artifact.size
            or hashlib.sha256(content).hexdigest() != artifact.checksum
        ):
            raise ValueError("artifact checksum verification failed")
        return content

    def write_replay_frame(self, frame: VisualReplayFrameRecord, content: bytes) -> None:
        """Write and head-verify a private replay PNG without returning a storage URI."""
        expected_key = (
            f"tenants/{frame.tenant_id}/vision-explorations/{frame.session_id}"
            f"/states/{frame.state_id}.png"
        )
        if frame.storage_key != expected_key or frame.content_type != "image/png":
            raise ValueError("visual replay storage key is invalid")
        if frame.size != len(content) or hashlib.sha256(content).hexdigest() != frame.checksum:
            raise ValueError("visual replay checksum verification failed")
        try:
            self._ensure_bucket()
            head = self._existing_replay_frame(frame.storage_key)
            if head is None:
                self._client.put_object(
                    Bucket=self._bucket,
                    Key=frame.storage_key,
                    Body=content,
                    ContentType=frame.content_type,
                    Metadata={"sha256": frame.checksum},
                )
                head = self._client.head_object(Bucket=self._bucket, Key=frame.storage_key)
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("visual replay upload failed") from error
        if (
            head.get("ContentLength") != frame.size
            or head.get("Metadata", {}).get("sha256") != frame.checksum
        ):
            raise ArtifactStorageError("visual replay upload verification failed")

    def _existing_replay_frame(self, key: str) -> dict[str, object] | None:
        """Return an existing object only when its immutable key already exists."""
        try:
            return self._client.head_object(Bucket=self._bucket, Key=key)
        except KeyError:
            return None
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NoSuchObject"}:
                return None
            raise

    def write_operation_frame(self, record: VisualOperationFrameRecord, content: bytes) -> None:
        """Conditional creation prevents competing writers from replacing evidence."""
        frame = record.metadata
        if (len(content) != frame.byte_count
            or hashlib.sha256(content).hexdigest() != frame.checksum):
            raise ValueError("operation frame checksum verification failed")
        try:
            self._ensure_bucket()
            try:
                self._client.put_object(
                    Bucket=self._bucket, Key=record.storage_key, Body=content,
                    ContentType=frame.content_type, Metadata={"sha256": frame.checksum},
                    IfNoneMatch="*",
                )
            except ClientError as error:
                if str(error.response.get("Error", {}).get("Code")) not in {
                    "PreconditionFailed", "412", "ConditionalRequestConflict", "409",
                }:
                    raise
            if self.read_operation_frame(record) != content:
                raise ValueError("operation frame immutable key conflict")
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("operation frame upload failed") from error

    def read_operation_frame(self, record: VisualOperationFrameRecord) -> bytes:
        """Verified read with a short bounded retry for RustFS read-after-write lag.

        Pinned RustFS alpha.73 can serve a just-written object as zero bytes
        (FileCorrupt / aborted body) for a moment after a successful PUT. Only
        exact bytes with the recorded length and SHA-256 are ever returned; a
        persistent mismatch still fails after the bounded attempts.
        """
        if record.metadata.deleted_at is not None:
            raise ValueError("operation frame is deleted")
        for delay in (*OPERATION_FRAME_READ_RETRY_DELAYS, None):
            try:
                return self._read_operation_frame_once(record)
            except (ArtifactStorageError, ValueError):
                if delay is None:
                    raise
                sleep(delay)
        raise AssertionError("unreachable")

    def _read_operation_frame_once(self, record: VisualOperationFrameRecord) -> bytes:
        frame = record.metadata
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=record.storage_key)
            body = response["Body"]
            try:
                if (response.get("ContentLength") != frame.byte_count
                    or response.get("ContentType") != frame.content_type
                    or response.get("Metadata", {}).get("sha256") != frame.checksum):
                    raise ValueError("operation frame metadata verification failed")
                content = body.read(frame.byte_count + 1)
            finally:
                body.close()
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("operation frame read failed") from error
        if (len(content) != frame.byte_count
            or hashlib.sha256(content).hexdigest() != frame.checksum):
            raise ValueError("operation frame checksum verification failed")
        return content

    def delete_operation_frame(self, record: VisualOperationFrameRecord) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=record.storage_key)
        except (BotoCoreError, ClientError) as error:
            raise ArtifactStorageError("operation frame deletion failed") from error

    def delete(self, artifact: ArtifactRecord) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=self._key_for_artifact(artifact))
        except (BotoCoreError, ClientError) as error:
            raise ArtifactStorageError("artifact deletion failed") from error

    def read_replay_frame(self, frame: VisualReplayFrameRecord) -> bytes:
        """Read a replay frame only after verifying its immutable object metadata."""
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=frame.storage_key)
            if (
                head.get("ContentLength") != frame.size
                or head.get("Metadata", {}).get("sha256") != frame.checksum
            ):
                raise ValueError("visual replay checksum verification failed")
            content = self._client.get_object(
                Bucket=self._bucket, Key=frame.storage_key
            )["Body"].read()
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("visual replay read failed") from error
        if len(content) != frame.size or hashlib.sha256(content).hexdigest() != frame.checksum:
            raise ValueError("visual replay checksum verification failed")
        return content

    def delete_replay_frame(self, frame: VisualReplayFrameRecord) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=frame.storage_key)
        except (BotoCoreError, ClientError) as error:
            raise ArtifactStorageError("visual replay deletion failed") from error

    def put_checklist_source(
        self, tenant_id: str, upload_id: UUID, content: bytes, checksum: str
    ) -> str:
        """Store an uploaded checklist file under its own key, head-verified; returns the key."""
        key = checklist_source_key(tenant_id, upload_id)
        if hashlib.sha256(content).hexdigest() != checksum:
            raise ValueError("checklist source checksum verification failed")
        try:
            self._ensure_bucket()
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=content,
                ContentType="application/octet-stream",
                Metadata={"sha256": checksum},
            )
            head = self._client.head_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("checklist source upload failed") from error
        if (
            head.get("ContentLength") != len(content)
            or head.get("Metadata", {}).get("sha256") != checksum
        ):
            raise ArtifactStorageError("checklist source upload verification failed")
        return key

    def read_checklist_source(
        self, tenant_id: str, upload_id: UUID, size: int, checksum: str
    ) -> bytes:
        key = checklist_source_key(tenant_id, upload_id)
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=key)
            if (
                head.get("ContentLength") != size
                or head.get("Metadata", {}).get("sha256") != checksum
            ):
                raise ValueError("checklist source checksum verification failed")
            body = self._client.get_object(Bucket=self._bucket, Key=key)["Body"]
            content = body.read(size + 1)
        except (BotoCoreError, ClientError, KeyError) as error:
            raise ArtifactStorageError("checklist source read failed") from error
        if len(content) != size or hashlib.sha256(content).hexdigest() != checksum:
            raise ValueError("checklist source checksum verification failed")
        return content

    def delete_checklist_source(self, tenant_id: str, upload_id: UUID) -> None:
        try:
            self._client.delete_object(
                Bucket=self._bucket, Key=checklist_source_key(tenant_id, upload_id)
            )
        except (BotoCoreError, ClientError) as error:
            raise ArtifactStorageError("checklist source deletion failed") from error

    def list_keys(self, tenant_id: str, run_id) -> list[str]:
        prefix = f"tenants/{tenant_id}/runs/{run_id}/"
        try:
            response = self._client.list_objects_v2(Bucket=self._bucket, Prefix=prefix)
        except (BotoCoreError, ClientError) as error:
            raise ArtifactStorageError("artifact listing failed") from error
        return sorted(
            item["Key"] for item in response.get("Contents", []) if isinstance(item.get("Key"), str)
        )

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") not in {"404", "NoSuchBucket"}:
                raise
            self._client.create_bucket(Bucket=self._bucket)
        self._bucket_ready = True

    def _key_for_artifact(self, artifact: ArtifactRecord) -> str:
        parsed = urlparse(artifact.uri)
        if parsed.scheme != "s3" or parsed.netloc != self._bucket:
            raise ValueError("artifact URI is invalid")
        key = parsed.path.lstrip("/")
        expected = f"tenants/{artifact.tenant_id}/runs/{artifact.run_id}/artifacts/"
        if not key.startswith(expected):
            raise ValueError("artifact URI is outside its tenant/run scope")
        self._validate_key(key)
        return key

    @staticmethod
    def _validate_key(key: str) -> None:
        if (
            not key.startswith("tenants/")
            or "/runs/" not in key
            or "/artifacts/" not in key
            or ".." in key.split("/")
        ):
            raise ValueError("artifact storage key is invalid")
