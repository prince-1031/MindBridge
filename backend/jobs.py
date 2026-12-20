import asyncio
import hashlib
import logging

from agents import redact
from db import Job, Session, now
from runtime import ExecutionError, harness
from sqlalchemy.exc import IntegrityError

MAX_ATTEMPTS = 3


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
            job = s.query(Job).filter_by(key_hash=digest).one()
            if prompt != job.prompt:
                raise ValueError
            return job


def recover():
    with Session.begin() as s:
        for job in s.query(Job).filter_by(status="running"):
            job.status = "queued" if job.attempts < MAX_ATTEMPTS else "dead"
            job.error = "进程中断"


async def tick():
    with Session.begin() as s:
        job = (
            s.query(Job)
            .filter(Job.status == "queued", Job.due <= now())
            .order_by(Job.created)
            .first()
        )
        if not job:
            return
        job.status = "running"
        job.attempts += 1
    try:
        response = await harness.run(job.prompt, job_id=job.id)
        job.status = "done"
        job.trace_id = response["trace_id"]
        job.error = None
    except Exception as exc:
        if isinstance(exc, ExecutionError):
            job.trace_id = str(exc)
        job.error = "执行失败"
        job.status = "dead" if job.attempts >= MAX_ATTEMPTS else "queued"
        job.due = now() + 1000 * 2**job.attempts
    with Session.begin() as s:
        s.merge(job)


async def worker():
    while True:
        try:
            await tick()
        except Exception:
            logging.warning("Queue unavailable")
        await asyncio.sleep(1)
