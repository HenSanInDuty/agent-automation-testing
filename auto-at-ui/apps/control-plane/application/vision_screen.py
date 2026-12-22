"""Read-only, authorized viewport preview; never starts or resumes browser actions."""

from auto_at.contracts.vision_worker import VisualWorkerIdentity
from domain.authorization import Permission

from application.vision_replay import VisionReplay


class VisionScreenUnavailable(RuntimeError):
    pass


class VisionScreen:
    def __init__(self, sessions, worker):
        self.sessions, self.worker = sessions, worker

    def identity(self, *, tenant_id, principal, session_id) -> VisualWorkerIdentity | None:
        """Worker scope of a running session the caller may read; `None` when nothing is live."""
        record = VisionReplay(self.sessions, None, None)._session(
            tenant_id, principal, session_id, Permission.READ
        )
        if record.state != "running" or record.trace_version != "v4" or record.fencing_token < 1:
            return None
        return VisualWorkerIdentity(
            tenant_id=tenant_id, project_id=record.project_id,
            session_id=session_id, fencing_token=record.fencing_token,
        )

    async def read(self, *, tenant_id, principal, session_id):
        identity = self.identity(tenant_id=tenant_id, principal=principal, session_id=session_id)
        if identity is None:
            return None
        try:
            return await self.worker.screen(identity)
        except Exception:
            raise VisionScreenUnavailable from None


class VisionScreenStream:
    """Live viewport stream for an authorized viewer.

    The viewer is authorized once per connection inside a short unit of work; no database
    session is held while frames are relayed. `sessions` is a context manager yielding the
    session repository, `worker` an async context manager yielding the worker transport.
    """

    def __init__(self, sessions, worker):
        self.sessions, self.worker = sessions, worker

    def open(self, *, tenant_id, principal, session_id):
        """Frames of a running session (the first item is the media type), or `None`."""
        with self.sessions() as sessions:
            identity = VisionScreen(sessions, None).identity(
                tenant_id=tenant_id, principal=principal, session_id=session_id,
            )
        return None if identity is None else self._relay(identity)

    async def _relay(self, identity):
        async with self.worker() as worker:
            async for chunk in worker.screen_stream(identity):
                yield chunk
