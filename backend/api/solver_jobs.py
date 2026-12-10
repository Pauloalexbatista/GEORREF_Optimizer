"""Gestor de jobs assíncronos em memória para o Solver OR-Tools."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import uuid
from typing import Any, Callable, Dict, Optional

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="solver-worker")
_JOBS_LOCK = threading.Lock()
_JOBS: Dict[str, Dict[str, Any]] = {}
_JOB_TTL = timedelta(minutes=30)


def _prune_expired_jobs() -> None:
    cutoff = datetime.now(timezone.utc) - _JOB_TTL
    expired = [jid for jid, job in _JOBS.items() if job.get("created_at", cutoff) < cutoff]
    for jid in expired:
        _JOBS.pop(jid, None)


def submit_solver_job(
    empresa_id: int,
    project_id: int,
    fn: Callable[[], Any],
) -> str:
    """Agenda a execução do solver em background e devolve o job_id."""
    job_id = uuid.uuid4().hex
    with _JOBS_LOCK:
        _prune_expired_jobs()
        _JOBS[job_id] = {
            "job_id": job_id,
            "empresa_id": empresa_id,
            "project_id": project_id,
            "status": "queued",
            "created_at": datetime.now(timezone.utc),
            "finished_at": None,
            "result": None,
            "error": None,
        }

    def _runner() -> None:
        with _JOBS_LOCK:
            if job_id in _JOBS:
                _JOBS[job_id]["status"] = "running"
        try:
            result = fn()
            with _JOBS_LOCK:
                if job_id in _JOBS:
                    _JOBS[job_id]["status"] = "completed"
                    _JOBS[job_id]["result"] = result
                    _JOBS[job_id]["finished_at"] = datetime.now(timezone.utc)
        except Exception as exc:
            detail = getattr(exc, "detail", None) or str(exc)
            with _JOBS_LOCK:
                if job_id in _JOBS:
                    _JOBS[job_id]["status"] = "failed"
                    _JOBS[job_id]["error"] = str(detail)
                    _JOBS[job_id]["finished_at"] = datetime.now(timezone.utc)

    _EXECUTOR.submit(_runner)
    return job_id


def get_solver_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None
