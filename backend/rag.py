import hashlib
import math
import os
import re
from functools import lru_cache
from threading import RLock

import chromadb
from chromadb.config import Settings
from db import Document, Session, Setting, uid
from retrieval import KeywordIndex, Passage, chunks, rank_fusion

_index_lock = RLock()

SOURCE = "https://www.who.int/news-room/questions-and-answers/item/stress"
SEED = {
    "压力与专注": "考试压力大、焦虑时可能很难集中注意力。试着在日程中安排学习和休息，先列出今天能做的一件小事。如果持续影响生活或学习，请向专业人员求助。",
    "睡眠习惯": "失眠、晚上睡不着时，可以先从固定起床和入睡时间开始。睡前减少手机屏幕使用，尽量让卧室安静、昏暗，晚间少喝咖啡。",
    "社会支持": "孤独或情绪低落时，可以联系信任的朋友或家人，约个时间聊天。试着告诉对方你需要倾听还是一起想办法。",
    "运动与放松": "日常运动可以帮助缓解紧张。选择适合自己的活动，比如散步，从容易坚持的短时间开始。",
}


def embed(value):
    text = re.sub(r"\W+", "", value.lower())
    vec = [0.0] * 1024
    for n, weight in [(1, 0.5), (2, 1.5)]:
        for i in range(len(text) - n + 1):
            digest = hashlib.blake2b(text[i : i + n].encode(), digest_size=4).digest()
            vec[int.from_bytes(digest) % len(vec)] += weight
    length = math.sqrt(sum(x * x for x in vec)) or 1
    return [x / length for x in vec]


@lru_cache
def collection():
    settings = Settings(anonymized_telemetry=False)
    if host := os.getenv("CHROMA_HOST"):
        client = chromadb.HttpClient(host=host, settings=settings)
    else:
        client = chromadb.PersistentClient(
            path=os.getenv("VECTOR_DIR", "data/chroma"), settings=settings
        )
    return client.get_or_create_collection(
        "mindbridge_v1", embedding_function=None, metadata={"hnsw:space": "cosine"}
    )


def index(doc):
    parts = list(chunks(doc.body))
    doc.chunks = len(parts)
    for i in range(0, len(parts), 64):
        batch = parts[i : i + 64]
        collection().upsert(
            ids=[f"{doc.id}-{i + j}" for j in range(len(batch))],
            documents=batch,
            embeddings=[embed(doc.name + p) for p in batch],
            metadatas=[{"doc": doc.id, "part": i + j + 1} for j in range(len(batch))],
        )


@lru_cache(maxsize=1)
def lexical():
    with Session() as s:
        docs = s.query(Document).order_by(Document.created, Document.name).all()
        return KeywordIndex(
            Passage(
                d.id, d.name, number, part, SOURCE if SEED.get(d.name) == d.body else ""
            )
            for d in docs
            for number, part in enumerate(chunks(d.body), 1)
        )


def startup():
    with _index_lock, Session.begin() as s:
        lexical.cache_clear()
        if not s.get(Setting, "seed"):
            s.add(Setting(name="seed", value="1"))
            for name, body in SEED.items():
                s.add(Document(id=uid(), name=name, body=body, chunks=1))
        # Check IDs as well as count: one orphan can hide one missing vector.
        existing = set(collection().get(include=[])["ids"])
        for doc in s.query(Document).all():
            if any(f"{doc.id}-{i}" not in existing for i in range(doc.chunks)):
                index(doc)


def add(name, body):
    body = re.sub(r"\s+", " ", body).strip()
    if not body or len(body.encode()) > 60000 or not re.search(r"\w", body):
        raise ValueError
    doc = Document(id=uid(), name=name, body=body)
    with _index_lock:
        try:
            index(doc)
            with Session.begin() as s:
                s.add(doc)
        except Exception:
            collection().delete(where={"doc": doc.id})
            raise
        lexical.cache_clear()
    return doc.id


def remove(doc_id):
    with _index_lock, Session.begin() as s:
        doc = s.get(Document, doc_id)
        if not doc:
            raise LookupError
        collection().delete(where={"doc": doc_id})
        s.delete(doc)
        lexical.cache_clear()


def search(query, k=3, mode="hybrid"):
    if mode not in {"vector", "keyword", "hybrid"}:
        raise ValueError("Unknown retrieval mode")
    pool = max(12, k * 3)
    with _index_lock:
        corpus = lexical()
        if not corpus.passages:
            return []
        cosine = {}
        if mode != "keyword":
            hits = collection().query(
                query_embeddings=[embed(query)], n_results=pool, include=["distances"]
            )
            cosine = {
                key: round(1 - dist, 4)
                for key, dist in zip(hits["ids"][0], hits["distances"][0])
                if key in corpus.passages
            }
    # Immutable snapshot: no per-hit SQL lookups, no lock while scoring BM25.
    keyword = corpus.rank(query, pool) if mode != "vector" else []
    ranking = rank_fusion(cosine, keyword)
    result, seen = [], set()
    for key, ranks in ranking:
        p = corpus.passages[key]
        if mode == "hybrid" and p.text in seen:
            continue
        seen.add(p.text)
        result.append(
            dict(
                id=p.doc_id,
                name=p.name,
                part=p.part,
                text=p.text,
                score=cosine.get(key),
                url=p.url,
                ranks=ranks,
                eligible="keyword" in ranks
                if mode != "vector"
                else cosine[key] >= 0.065,
            )
        )
        if len(result) == k:
            break
    return result
