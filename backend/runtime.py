import asyncio
from contextlib import contextmanager
from time import perf_counter
from weakref import WeakValueDictionary

import job_store
import tools
from agents import HELP, REFUSE, CoordinatorAgent, KnowledgeAgent, SafetyAgent, redact
from db import Artifact, Call, Conversation, Message, Session, Task, Trace, now, uid
from memory import CONTEXT_ROUTES, MemoryManager


def elapsed(start):
    return round((perf_counter() - start) * 1000)


def answer_origin(events):
    if "安全提示" in events:
        return "安全提示"
    return next(
        (
            v
            for v in events
            if v.startswith("模型生成")
            or v in ("模型不可用", "引用校验失败", "缺少依据")
        ),
        "本地处理",
    )


class CollaborationBlackboard:
    def __init__(self, trace_id):
        self.trace_id = trace_id

    @contextmanager
    def claim(self, agent):
        with Session.begin() as s:
            task = Task(
                agent=type(agent).__name__, trace_id=self.trace_id, status="pending"
            )
            s.add(task)
            s.flush()
            task.status = "running"
        started = perf_counter()
        result = {}
        try:
            yield result
        except BaseException:
            task.status = "failed"
            raise
        else:
            task.status = "done"
        finally:
            task.ms = elapsed(started)
            with Session.begin() as s:
                s.merge(task)
                s.add(Artifact(task_id=task.id, result=result))


class ExecutionError(Exception):
    pass


class MindBridgeAgentHarness:
    def __init__(self):
        self.memory = MemoryManager()
        self.coordinator = CoordinatorAgent()
        self.knowledge = KnowledgeAgent()
        self.safety = SafetyAgent()
        # Single FastAPI event loop. Hold the lock while waiting as well as
        # executing, then let unused conversations fall out of the registry.
        self.locks = WeakValueDictionary()
        self.slots = asyncio.Semaphore(4)

    async def call(self, tid, key, name, text):
        start = perf_counter()
        call = Call(trace_id=tid, name=name, status="failed")
        try:
            value = await tools.invoke(name, key, text)
            call.status = "done"
            return value
        finally:
            call.ms = elapsed(start)
            with Session.begin() as s:
                s.add(call)

    async def run(self, text, cid=None, claim: job_store.Claim | None = None):
        if not 0 < len(text.strip()) <= 2000:
            raise ValueError
        conversation_id = cid or uid()
        lock = self.locks.setdefault(conversation_id, asyncio.Lock())
        async with lock, self.slots:
            return await self._execute(
                redact(text.strip())[:2000], conversation_id, claim, cid is None
            )

    async def _execute(self, text, cid, claim, is_new):
        start = perf_counter()
        with Session.begin() as s:
            conv = (
                s.get(Conversation, cid)
                if not is_new
                else Conversation(id=cid, title=text[:36])
            )
            if not conv:
                raise LookupError
            s.add(conv)
            s.flush()
            trace = Trace(id=uid(), conversation_id=conv.id, status="running")
            s.add(trace)
            s.flush()
            if claim:
                job_store.bind_trace(s, claim, trace.id)
            s.add(Message(trace_id=trace.id, role="user", content=text))
        board = CollaborationBlackboard(trace.id)
        events, sources = [], []
        try:
            signal = self.safety.signal(text)
            decision = self.coordinator.route(text, signal)
            memory_start = perf_counter()
            if decision.needs_memory:
                memory = await asyncio.to_thread(self.memory.read, conv)
            else:
                memory = {"recent": [], "summary": "", "source": "skipped"}
            memory_ms = elapsed(memory_start)
            events.append(f"记忆 · {len(memory['recent'])} 条")
            with board.claim(self.coordinator) as plan:
                decision = decision.resolve(memory["recent"])
                plan["memory"] = {
                    "source": memory["source"],
                    "count": len(memory["recent"]),
                    "ms": memory_ms,
                }
                route, query = decision.route, decision.query
                # The expanded query may include previous messages. Store only a reason code.
                plan["reason"] = decision.reason
                trace.route = plan["route"] = route
                plan["safety_override"] = bool(signal)
                if decision.reason == "command":
                    draft = await self.call(
                        trace.id, claim.job_id if claim else trace.id, route, query
                    )
                elif decision.reason == "safety":
                    draft = ""
                else:
                    if route == "knowledge":
                        with board.claim(self.knowledge) as result:
                            sources = await asyncio.to_thread(
                                self.knowledge.retrieve, query
                            )
                            result["documents"] = [x["id"] for x in sources]
                            result["method"] = "BM25 + Chroma · RRF"
                            result["passages"] = [
                                {"part": x["part"], "ranks": x["ranks"]}
                                for x in sources
                            ]
                    plan["generation"] = {}
                    draft, sources = await self.coordinator.compose(
                        route,
                        query,
                        memory,
                        self.knowledge,
                        sources,
                        events,
                        plan["generation"],
                    )
            with board.claim(self.safety) as review:
                answer = self.safety.review(draft, route)
                review["filtered"] = answer != draft
                review["decision"] = "redact" if answer != draft else "pass"
                if answer in (HELP, REFUSE):
                    sources = []
                    trace.route = route = "help" if answer == HELP else "boundary"
                    review["decision"] = route
                    events.append("输入安全拦截" if signal else "输出安全拦截")
                    events.append("安全提示")
                review["citations"] = len(sources)
            trace.status = "done"
            trace.ms = elapsed(start)
            trace.events = events
            with Session.begin() as s:
                if claim:
                    job_store.complete(s, claim)
                conv.updated = now()
                s.add(conv)
                s.add(trace)
                msg = Message(
                    trace_id=trace.id, role="assistant", content=answer, sources=sources
                )
                s.add(msg)
                s.flush()
                if route in CONTEXT_ROUTES:
                    context = self.memory.advance(s, conv, memory, text, answer)
        except BaseException as exc:
            with Session.begin() as s:
                trace.status = "failed"
                trace.ms = elapsed(start)
                trace.events = events + ["执行失败"]
                s.merge(trace)
            if not isinstance(exc, Exception):
                raise
            raise ExecutionError(trace.id) from None
        if route in CONTEXT_ROUTES:
            await asyncio.to_thread(self.memory.publish, conv, context)
        return {
            "conversation_id": conv.id,
            "trace_id": trace.id,
            "route": route,
            "request": text,
            "answer": answer,
            "sources": sources,
            "origin": answer_origin(events),
        }


harness = MindBridgeAgentHarness()
