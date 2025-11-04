import hashlib
import json
import os
from typing import Dict, List, Tuple

import numpy as np
import sqlalchemy as sa
from sqlalchemy import text

try:
    import chromadb
    from chromadb.utils import embedding_functions

    HAVE_CHROMA = True
except Exception:
    HAVE_CHROMA = False

try:
    from sentence_transformers import SentenceTransformer

    HAVE_ST = True
except Exception:
    HAVE_ST = False


class SimpleVectorStore:
    def __init__(self, dirpath: str):
        os.makedirs(dirpath, exist_ok=True)
        self.emb_model = SentenceTransformer("all-MiniLM-L6-v2") if HAVE_ST else None
        self.docs: Dict[str, list] = (
            {}
        )  # key: collection -> list[(id, text, meta, emb)]

    def _embed(self, texts: List[str]):
        if self.emb_model:
            return self.emb_model.encode(texts, normalize_embeddings=True).tolist()
        vecs = []
        for t in texts:
            h = hashlib.sha256(t.encode()).digest()
            v = np.frombuffer(h[:128], dtype=np.uint8).astype(np.float32)
            v = v / (np.linalg.norm(v) + 1e-9)
            vecs.append(v.tolist())
        return vecs

    def add(self, name: str, ids: List[str], texts: List[str], metadatas: List[dict]):
        embs = self._embed(texts)
        coll = self.docs.setdefault(name, [])
        for i, txt, meta, e in zip(ids, texts, metadatas, embs):
            coll.append((i, txt, meta, np.array(e)))

    def query(
        self, name: str, text: str, top_k: int = 5, allowed_tables: List[str] = None
    ):
        coll = self.docs.get(name, [])
        if not coll:
            return []
        q = np.array(self._embed([text])[0])
        sims = []
        for i, txt, meta, e in coll:
            # Filter by allowed_tables if specified
            if allowed_tables is not None:
                table = meta.get("table")
                if table not in allowed_tables:
                    continue
            sims.append((float(np.dot(q, e)), i, txt, meta))
        sims.sort(reverse=True)
        return sims[:top_k]


class ChromaVectorStore:
    def __init__(self, dirpath: str):
        if not HAVE_CHROMA:
            raise RuntimeError("chromadb not installed")
        self.client = chromadb.PersistentClient(path=dirpath)
        self.embedder = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        self.collections = {}

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = self.client.get_or_create_collection(
                name=name, embedding_function=self.embedder
            )
        return self.collections[name]

    def add(self, name: str, ids: List[str], texts: List[str], metadatas: List[dict]):
        self.collection(name).add(ids=ids, documents=texts, metadatas=metadatas)

    def query(
        self, name: str, text: str, top_k: int = 5, allowed_tables: List[str] = None
    ):
        # ChromaDB metadata filtering
        where_filter = None
        if allowed_tables is not None and len(allowed_tables) > 0:
            # Use $in operator for multiple table filtering
            where_filter = {"table": {"$in": allowed_tables}}
            print(f"[ChromaVectorStore.query] 🔍 Applying where filter: {where_filter}")
        else:
            print(f"[ChromaVectorStore.query] 🔍 No filtering, querying all tables")

        res = self.collection(name).query(
            query_texts=[text], n_results=top_k, where=where_filter
        )

        # Debug: show what tables were actually returned
        returned_tables = set()
        for meta in res.get("metadatas", [[]])[0]:
            if meta and "table" in meta:
                returned_tables.add(meta["table"])
        print(f"[ChromaVectorStore.query] 📊 Returned {len(res.get('ids', [[]])[0])} chunks from tables: {returned_tables}")

        out = []
        for score, _id, doc, meta in zip(
            res.get("distances", [[]])[0],
            res.get("ids", [[]])[0],
            res.get("documents", [[]])[0],
            res.get("metadatas", [[]])[0],
        ):
            out.append((1.0 - score, _id, doc, meta))
        return out


class PgVectorStore:
    def __init__(self, conn_str: str, table: str = "nlq_embeddings"):
        self.engine = sa.create_engine(conn_str)
        self.table = table
        self.dim = 384
        self._ensure_table()
        self.emb_model = SentenceTransformer("all-MiniLM-L6-v2") if HAVE_ST else None

    def _ensure_table(self):
        with self.engine.begin() as con:
            con.execute(
                text(
                    f"""
            CREATE TABLE IF NOT EXISTS {self.table} (
              id TEXT PRIMARY KEY,
              collection TEXT NOT NULL,
              document TEXT NOT NULL,
              metadata JSONB,
              embedding vector({self.dim})
            );
            CREATE INDEX IF NOT EXISTS ix_{self.table}_coll ON {self.table}(collection);
            """
                )
            )

    def _embed(self, texts: List[str]):
        if self.emb_model:
            return self.emb_model.encode(texts, normalize_embeddings=True).tolist()
        vecs = []
        import hashlib

        import numpy as np

        for t in texts:
            h = hashlib.sha256(t.encode()).digest()
            v = np.frombuffer(h[: self.dim], dtype=np.uint8).astype(np.float32)
            v = v / (np.linalg.norm(v) + 1e-9)
            vecs.append(v.tolist())
        return vecs

    def add(self, name: str, ids: List[str], texts: List[str], metadatas: List[dict]):
        embs = self._embed(texts)
        rows = [
            {
                "id": i,
                "collection": name,
                "document": t,
                "metadata": json.dumps(m),
                "embedding": emb,
            }
            for i, t, m, emb in zip(ids, texts, metadatas, embs)
        ]
        with self.engine.begin() as con:
            for r in rows:
                con.execute(
                    text(
                        f"""
                    INSERT INTO {self.table} (id, collection, document, metadata, embedding)
                    VALUES (:id, :collection, :doc, CAST(:meta AS JSONB), :emb)
                    ON CONFLICT (id) DO UPDATE SET document=:doc, metadata=CAST(:meta AS JSONB), embedding=:emb, collection=:collection
                    """
                    ),
                    {
                        "id": r["id"],
                        "collection": r["collection"],
                        "doc": r["document"],
                        "meta": r["metadata"],
                        "emb": r["embedding"],
                    },
                )

    def query(
        self, name: str, text: str, top_k: int = 5, allowed_tables: List[str] = None
    ):
        q = self._embed([text])[0]
        with self.engine.begin() as con:
            # Build WHERE clause with table filtering
            where_clause = "WHERE collection = :coll"
            params = {"q": q, "k": top_k, "coll": name}

            if allowed_tables is not None and len(allowed_tables) > 0:
                # Add table filtering using JSONB operator
                where_clause += " AND metadata->>'table' = ANY(:allowed_tables)"
                params["allowed_tables"] = allowed_tables

            res = (
                con.execute(
                    text(
                        f"""
                SELECT id, document, metadata, 1 - (embedding <#> :q::vector) AS score
                  FROM {self.table}
                 {where_clause}
              ORDER BY embedding <#> :q::vector
                 LIMIT :k
            """
                    ),
                    params,
                )
                .mappings()
                .all()
            )
        return [(float(r["score"]), r["id"], r["document"], r["metadata"]) for r in res]
