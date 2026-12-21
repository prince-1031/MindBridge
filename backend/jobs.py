import asyncio
import hashlib
import logging

from agents import redact
import job_store
from db import Job, JobAttempt, Session
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from runtime import harness
from sqlalchemy.exc import IntegrityError


class AttemptView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    number: int
    trace_id: str | None
    started: int
    finished: int | None
    deadline: int
    outcome: str


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str
    attempts: int
    created: int
    due: int
    kind: str
    prompt: str
    trace_id: str | None
    error: str | None
    max_attempts: int = job_store.MAX_ATTEMPTS
    history: list[AttemptView] = Field(default_factory=list)


def views(jid: str | None = None) -> list[JobView]:
    # Batch the journal read instead of issuing one query per job.
    with Session() as s:
        query = select(Job).order_by(Job.created.desc(), Job.id).limit(100)
        if jid is not None:
            query = query.where(Job.id == jid)
        jobs = {row.id: JobView.model_validate(row) for row in s.scalars(query)}
        if jobs:
            attempts = (
                select(JobAttempt)
                .where(JobAttempt.job_id.in_(list(jobs)))
                .order_by(JobAttempt.number)
            )
            for row in s.scalars(attempts):
                jobs[row.job_id].history.append(AttemptView.model_validate(row))
        return list(jobs.values())


def enqueue(key, text):
    digest = hashlib.sha256(key.encode()).hexdigest()
    prompt = redact(text)[:2000]
    try:
        with Session.begin() as s:
            job = Job(key_hash=digest, prompt=prompt)
            s.add(job)
        return job
    except IntegrityError:
        with Session() as s:
            job = s.query(Job).filter_by(key_hash=digest).one_or_none()
            if job is None:
                raise
            if prompt != job.prompt:
                raise ValueError
            return job


async def tick():
    job_store.recover_expired()
    claim = job_store.claim_next()
    if claim is None:
        return
    try:
        async with asyncio.timeout(job_store.TIMEOUT_SECONDS):
            await harness.run(claim.prompt, claim=claim)
    except asyncio.CancelledError:
        job_store.fail(claim.job_id, claim.number, "cancelled")
        raise
    except TimeoutError:
        job_store.fail(claim.job_id, claim.number, "timeout")
    except Exception:
        job_store.fail(claim.job_id, claim.number, "failed")


async def worker():
    while True:
        try:
            await tick()
        except Exception:
            logging.warning("Queue unavailable")
        await asyncio.sleep(1)
