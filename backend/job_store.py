"""SQL transitions for durable, bounded attempts. No model calls inside transactions."""

from dataclasses import dataclass

from db import Job, JobAttempt, Session, Task, Trace, now
from sqlalchemy import select, update

MAX_ATTEMPTS = 3
TIMEOUT_SECONDS = 60
LEASE_MS = (TIMEOUT_SECONDS + 15) * 1000
ERRORS = {
    "failed": "执行失败",
    "timeout": "执行超时",
    "expired": "执行中断，租约到期",
    "cancelled": "服务停止",
}


class LostClaim(Exception):
    """An older worker may no longer commit a reply."""


@dataclass(frozen=True)
class Claim:
    job_id: str
    number: int
    prompt: str
    deadline: int


def claim_next() -> Claim | None:
    instant = now()
    with Session() as s:
        row = s.execute(
            select(Job.id, Job.attempts, Job.prompt)
            .where(
                Job.status == "queued", Job.due <= instant, Job.attempts < MAX_ATTEMPTS
            )
            .order_by(Job.due, Job.created, Job.id)
            .limit(1)
        ).first()
    if not row:
        return None
    # End the read transaction before racing on the conditional write (SQLite).
    claim = Claim(row.id, row.attempts + 1, row.prompt, instant + LEASE_MS)
    with Session.begin() as s:
        changed = s.execute(
            update(Job)
            .where(
                Job.id == row.id,
                Job.status == "queued",
                Job.attempts == row.attempts,
                Job.due <= instant,
            )
            .values(status="running", attempts=claim.number, error=None, trace_id=None)
        )
        if not changed.rowcount:
            return None
        s.add(
            JobAttempt(
                job_id=row.id,
                number=claim.number,
                started=instant,
                deadline=claim.deadline,
                outcome="running",
            )
        )
    return claim


def bind_trace(s, claim: Claim, trace_id: str) -> None:
    changed = s.execute(
        update(JobAttempt)
        .where(
            JobAttempt.job_id == claim.job_id,
            JobAttempt.number == claim.number,
            JobAttempt.outcome == "running",
            JobAttempt.deadline > now(),
            JobAttempt.trace_id.is_(None),
        )
        .values(trace_id=trace_id)
    )
    if not changed.rowcount:
        raise LostClaim


def _close(s, job_id: str, number: int, outcome: str, instant: int) -> None:
    """The attempt number fences out a late worker, even after a new claim."""
    conditions = [
        JobAttempt.job_id == job_id,
        JobAttempt.number == number,
        JobAttempt.outcome == "running",
    ]
    if outcome == "done":
        conditions.append(JobAttempt.deadline > instant)
    if outcome == "expired":
        conditions.append(JobAttempt.deadline <= instant)
    if not s.execute(
        update(JobAttempt).where(*conditions).values(outcome=outcome, finished=instant)
    ).rowcount:
        raise LostClaim
    attempt = s.get(JobAttempt, (job_id, number))
    values = {"trace_id": attempt.trace_id, "error": ERRORS.get(outcome)}
    if outcome == "done":
        if not attempt.trace_id:
            raise LostClaim
        values["status"] = "done"
    elif number >= MAX_ATTEMPTS:
        values["status"] = "dead"
    else:
        values.update(status="queued", due=instant + 1000 * 2**number)
    changed = s.execute(
        update(Job)
        .where(Job.id == job_id, Job.attempts == number, Job.status == "running")
        .values(**values)
    )
    if not changed.rowcount:
        raise LostClaim
    if attempt.trace_id and outcome != "done":
        s.execute(
            update(Trace)
            .where(Trace.id == attempt.trace_id, Trace.status == "running")
            .values(status="failed", events=[ERRORS[outcome]])
        )
        s.execute(
            update(Task)
            .where(Task.trace_id == attempt.trace_id, Task.status == "running")
            .values(status="failed")
        )


def complete(s, claim: Claim) -> None:
    """Caller owns the transaction that inserts the assistant message."""
    _close(s, claim.job_id, claim.number, "done", now())


def fail(job_id: str, number: int, outcome: str) -> bool:
    if outcome not in ERRORS:
        raise ValueError("Unknown attempt outcome")
    try:
        with Session.begin() as s:
            _close(s, job_id, number, outcome, now())
        return True
    except LostClaim:
        return False


def recover_expired() -> int:
    with Session() as s:
        expired = s.execute(
            select(JobAttempt.job_id, JobAttempt.number)
            .where(JobAttempt.outcome == "running", JobAttempt.deadline <= now())
            .order_by(JobAttempt.deadline)
            .limit(50)
        ).all()
    return sum(fail(jid, number, "expired") for jid, number in expired)


def recover_startup() -> None:
    # Pre-journal versions may have left a running job without an attempt.
    active = select(JobAttempt.trace_id).where(
        JobAttempt.outcome == "running", JobAttempt.trace_id.is_not(None)
    )
    recorded = (
        select(JobAttempt.job_id)
        .where(JobAttempt.job_id == Job.id, JobAttempt.number == Job.attempts)
        .exists()
    )
    with Session.begin() as s:
        for state, limit in [
            ("queued", Job.attempts < MAX_ATTEMPTS),
            ("dead", Job.attempts >= MAX_ATTEMPTS),
        ]:
            s.execute(
                update(Job)
                .where(Job.status == "running", ~recorded, limit)
                .values(status=state, error="进程中断")
            )
        for table, tid in [(Trace, Trace.id), (Task, Task.trace_id)]:
            s.execute(
                update(table)
                .where(table.status == "running", tid.not_in(active))
                .values(status="failed")
            )
    recover_expired()
