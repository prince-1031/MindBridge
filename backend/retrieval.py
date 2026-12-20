"""Local lexical index for the small, single-process demo knowledge base."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from heapq import nlargest

# No remote tokenization, model or download. Never split an English identifier
# into common adjacent pairs (e.g. "AI" in "mail").
WORD = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+")
CJK = re.compile(r"[\u3400-\u9fff]")
STOP = frozenset(
    "自己 己的 你的 我的 他的 她的 他们 我们 你们 可以 怎么 如何 什么 么样 为什 还有 是否 哪些 有没 没有 一个 一些 这个 那个 需要 时候 请问 一下 不是 能不 不能 帮我".split()
)


def terms(text):
    for word in WORD.findall(unicodedata.normalize("NFKC", text).lower()):
        if CJK.match(word):
            for i in range(len(word) - 1):
                if word[i : i + 2] not in STOP:
                    yield word[i : i + 2]
        elif len(word) > 1:
            yield word


def chunks(text):
    for start in range(0, len(text), 360):
        yield text[start : start + 420]


@dataclass(frozen=True)
class Passage:
    doc_id: str
    name: str
    part: int
    text: str
    url: str = ""

    @property
    def key(self):
        # Stored Chroma IDs are zero-based; citation labels are one-based.
        return f"{self.doc_id}-{self.part - 1}"


class KeywordIndex:
    """BM25 with positive smoothed IDF, sparse postings and length normalization."""

    def __init__(self, passages):
        self.passages = {}
        self.postings = defaultdict(list)
        lengths = {}
        for p in passages:
            self.passages[p.key] = p
            counts = Counter(terms(p.name + " " + p.text))
            lengths[p.key] = sum(counts.values())
            for token, freq in counts.items():
                self.postings[token].append((p.key, freq))
        n = len(lengths)
        average = sum(lengths.values()) / max(1, n) or 1
        self.norm = {
            key: 1.5 * (0.25 + 0.75 * size / average) for key, size in lengths.items()
        }

    def rank(self, query, limit):
        scores = Counter()
        for token in sorted(set(terms(query))):
            postings = self.postings.get(token)
            if not postings:
                continue
            idf = math.log((len(self.passages) + 1) / (len(postings) + 0.5))
            for key, count in postings:
                scores[key] += idf * count * 2.5 / (count + self.norm[key])
        return nlargest(limit, scores, key=lambda key: scores[key])


def rank_fusion(vector, keyword):
    """Rank-based merge. Break equal scores in favor of exact lexical matches."""
    positions = {}
    for channel, ranking in (("keyword", keyword), ("vector", vector)):
        for rank, key in enumerate(ranking, 1):
            positions.setdefault(key, {})[channel] = rank
    return sorted(
        positions.items(),
        key=lambda item: sum(1 / (60 + r) for r in item[1].values()),
        reverse=True,
    )
