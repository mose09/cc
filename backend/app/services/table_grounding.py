from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple, Union

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import text

from .mcp_client import MCPClient
from .sources import get_sqlalchemy_engine_for_source
from .vector_store import ChromaVectorStore, PgVectorStore, SimpleVectorStore

# Type alias for vector store
VectorStore = Union[SimpleVectorStore, ChromaVectorStore, PgVectorStore]

# ---------- Glossary ----------
_DEFAULT = {
    "USER": {
        "사용자",
        "회원",
        "고객",
        "사원",
        "계정",
        "user",
        "account",
        "person",
        "member",
    },
    "NAME": {
        "이름",
        "성명",
        "한글명",
        "kor_name",
        "name",
        "user_nm",
        "cust_nm",
        "姓名",
    },
    "LASTNAME": {"성", "last_name", "姓"},
    "EMAIL": {"이메일", "email"},
    "PHONE": {"휴대폰", "전화", "mobile", "phone"},
}


class AliasGlossary:
    def __init__(self, seed: Dict[str, set] | None = None):
        self.map = seed or _DEFAULT
        self.pinned: Dict[str, str] = {}  # term -> table_name

    def expand(self, term: str) -> set:
        return self.map.get(term, {term})

    def pin(self, term: str, table: str):
        self.pinned[term] = table


# ---------- Catalog Types ----------
@dataclass
class TableMeta:
    table: str
    keywords: str
    embedding: List[float]
    entity_score: float  # USER 엔터티 적합도(0~1)
    centrality: float  # 참조도(없으면 0.0)
    columns: List[str]


# ---------- Embedding helpers ----------
def _hash_embed(texts: List[str], dim: int = 384) -> List[List[float]]:
    # 실제 환경에선 app/services/llm.py 또는 sentence-transformers로 교체
    out = []
    for t in texts:
        h = abs(hash(t)) % (10**6)
        rng = np.random.default_rng(h)
        v = rng.random(dim)
        v = (v / (np.linalg.norm(v) + 1e-9)).tolist()
        out.append(v)
    return out


def _cos(a: List[float], b: List[float]) -> float:
    va, vb = np.array(a), np.array(b)
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


# ---------- Retriever ----------
class HybridRetriever:
    def __init__(self, metas: List[TableMeta]):
        self.metas = metas
        docs = [m.keywords.lower().split() for m in metas]
        self._bm25 = BM25Okapi(docs)
        self._embs = [m.embedding for m in metas]

    def search(self, query: str, k: int = 8) -> List[Tuple[TableMeta, float, float]]:
        q_tokens = query.lower().split()
        bm = self._bm25.get_scores(q_tokens)
        q_emb = _hash_embed([query])[0]
        sem = [_cos(q_emb, e) for e in self._embs]
        idxs = list(range(len(self.metas)))
        idxs.sort(key=lambda i: (sem[i] * 0.7 + (bm[i] / 10.0) * 0.3), reverse=True)
        out = []
        for i in idxs[:k]:
            out.append((self.metas[i], float(sem[i]), float(bm[i])))
        return out


# ---------- Loader from VectorStore ----------
def load_table_catalog(
    vector: VectorStore, tenant: str, source_id: str
) -> List[TableMeta]:
    """
    ingest.py에서 테이블 단위 메타(키워드/임베딩/엔터티스코어/중앙성/컬럼)를
    collection: f"{tenant}:{source_id}:tables" 로 저장했다고 가정하고 로드.
    """
    coll = f"{tenant}:{source_id}:tables"
    items = vector.list(
        coll
    )  # [{id, metadata:{table,keywords,entity,centrality,columns}, embedding:[...]}]
    metas: List[TableMeta] = []
    for it in items:
        md = it.get("metadata", {})
        metas.append(
            TableMeta(
                table=md.get("table"),
                keywords=md.get("keywords", ""),
                embedding=it.get("embedding")
                or _hash_embed([md.get("keywords", "")])[0],
                entity_score=float(md.get("entity", 0.0)),
                centrality=float(md.get("centrality", 0.0)),
                columns=md.get("columns", []),
            )
        )
    return metas


# ---------- Probing ----------
NAME_CANDS_RE = re.compile(r"(kor_name|name|user_nm|cust_nm|이름|성명|姓名)", re.I)
LAST_CANDS_RE = re.compile(r"(last_name|성|姓)", re.I)


def build_probe_sqls(
    table: str, columns: List[str], lastname_hint: str = "김"
) -> List[str]:
    sqls = []
    for c in columns:
        lc = c.lower()
        if NAME_CANDS_RE.fullmatch(lc):
            sqls.append(f"SELECT COUNT(*) AS cnt FROM {table} WHERE {c} LIKE :pfx")
        if LAST_CANDS_RE.fullmatch(lc):
            sqls.append(f"SELECT COUNT(*) AS cnt FROM {table} WHERE {c} = :ln")
    # 컬럼을 못찾으면 널리 쓰이는 이름 컬럼들로 시도
    if not sqls:
        sqls += [
            f"SELECT COUNT(*) AS cnt FROM {table} WHERE name LIKE :pfx",
            f"SELECT COUNT(*) AS cnt FROM {table} WHERE kor_name LIKE :pfx",
            f"SELECT COUNT(*) AS cnt FROM {table} WHERE last_name = :ln",
        ]
    return sqls[:3]


def run_probe(tenant: str, source_id: str, table: str, sqls: List[str]) -> int:
    """
    SQL 프로빙 실행 - MCP 서버를 통해 실행
    """
    return asyncio.run(_run_probe_mcp(tenant, source_id, table, sqls))


async def _run_probe_mcp(tenant: str, source_id: str, table: str, sqls: List[str]) -> int:
    """MCP 클라이언트를 통한 SQL 프로빙"""
    from .sources import _global_registry

    if not _global_registry:
        return 0

    try:
        cfg = _global_registry.get(tenant, source_id)
        if not cfg.conn_string:
            return 0

        mcp_client = MCPClient(source_id, cfg.conn_string)
        await mcp_client.connect()

        total = 0
        try:
            for s in sqls:
                try:
                    # 파라미터 바인딩을 SQL 문자열로 변환 (MCP는 파라미터 바인딩을 지원하지 않을 수 있음)
                    sql = s.replace(":pfx", "'김%'").replace(":ln", "'김'")
                    # LIKE 파라미터 처리
                    if "LIKE" in sql:
                        sql = sql.replace("LIKE '김%'", "LIKE '김%'")

                    result = await mcp_client.execute_query(sql)
                    if result["rows"]:
                        cnt = list(result["rows"][0].values())[0]
                        total += int(cnt or 0)
                except Exception:
                    continue
        finally:
            await mcp_client.disconnect()

        return total

    except Exception:
        return 0



# ---------- Scoring ----------
def attribute_fit(columns: List[str]) -> float:
    cols = " ".join(columns).lower()
    score = 0.0
    for key in (
        "name",
        "kor_name",
        "user_nm",
        "cust_nm",
        "이름",
        "성명",
        "last_name",
        "성",
    ):
        if key in cols:
            score += 0.15
    return min(score, 1.0)


def score_table(meta: TableMeta, text_sim: float, bm25: float) -> float:
    α, β, γ, δ, ε = 0.45, 0.2, 0.2, 0.1, 0.15
    bm = min(bm25 / 10.0, 1.0)
    attr = attribute_fit(meta.columns)
    return (
        α * text_sim + β * bm + γ * meta.entity_score + δ * meta.centrality + ε * attr
    )


# ---------- Public API ----------
def resolve_user_table(
    vector: VectorStore, tenant: str, source_id: str, query: str
) -> Dict[str, Any]:
    metas = load_table_catalog(vector, tenant, source_id)
    if not metas:
        return {"confident": False, "reason": "no_table_catalog", "candidates": []}

    retr = HybridRetriever(metas)
    ranked = []
    for m, sem, bm in retr.search(query, k=8):
        base = score_table(m, sem, bm)
        ranked.append((m, base))

    ranked.sort(key=lambda x: x[1], reverse=True)
    top = ranked[:3]

    # probe top-3
    enriched = []
    for m, s in top:
        sqls = build_probe_sqls(m.table, m.columns, lastname_hint="김")
        cnt = run_probe(tenant, source_id, m.table, sqls)
        conf = s * (1.0 if cnt > 0 else 0.7)
        enriched.append((m, conf, cnt, sqls))
    enriched.sort(key=lambda x: x[1], reverse=True)

    if not enriched:
        return {"confident": False, "candidates": []}

    best = enriched[0]
    confident = True if best[1] >= 0.6 else False

    return {
        "confident": confident,
        "chosen_table": best[0].table,
        "confidence": best[1],
        "probe_count": best[2],
        "schema_subset": {best[0].table: best[0].columns},
        "alternatives": [
            {"table": m.table, "confidence": c} for (m, c, _, _) in enriched[1:]
        ],
        "evidence": {"probe_sqls": best[3]},
    }
