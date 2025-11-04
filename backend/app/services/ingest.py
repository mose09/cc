import asyncio
import io
import json
import os
import uuid
from typing import Any, Dict, List

import sqlalchemy as sa
from fastapi import UploadFile

from .guard_tables import GuardTableRegistry
from .mcp_client import MCPClient
from .sources import SourceRegistry
from .vector_store import ChromaVectorStore, PgVectorStore, SimpleVectorStore

VECTOR_DIR = os.environ.get("VECTOR_DIR", ".chroma")
VECTOR_BACKEND = os.environ.get("VECTOR_STORE", "chroma")
PGVECTOR_CONN = os.environ.get(
    "PGVECTOR_CONN", "postgresql+psycopg2://user:pw@localhost:5432/nlq"
)
PGVECTOR_TABLE = os.environ.get("PGVECTOR_TABLE", "nlq_embeddings")


class IngestService:
    def __init__(
        self, registry: SourceRegistry, guard_registry: GuardTableRegistry = None
    ):
        self.registry = registry
        self.guard_registry = guard_registry or GuardTableRegistry()

        # Initialize vector store based on VECTOR_BACKEND
        if VECTOR_BACKEND == "pgvector":
            self.vector = PgVectorStore(PGVECTOR_CONN, PGVECTOR_TABLE)
        elif VECTOR_BACKEND == "chroma":
            self.vector = ChromaVectorStore(VECTOR_DIR)
        else:
            self.vector = SimpleVectorStore(VECTOR_DIR)

    def _coll(self, tenant: str, source_id: str) -> str:
        # ChromaDB requires collection names to match [a-zA-Z0-9._-]
        # Replace colon with underscore for compatibility
        return f"{tenant}_{source_id}"

    def ingest_from_db(self, tenant: str, source_id: str) -> int:
        """
        데이터베이스에서 스키마를 인제스트 (MCP 서버를 통해)
        """
        # MCP 클라이언트를 통한 비동기 인제스트
        return asyncio.run(self._ingest_from_db_mcp(tenant, source_id))

    async def _ingest_from_db_mcp(self, tenant: str, source_id: str) -> int:
        """MCP 클라이언트를 통한 스키마 인제스트"""
        try:
            # 설정 가져오기
            cfg = self.registry.get(tenant, source_id)
            if cfg.kind != "mcp" or not cfg.conn_string:
                raise ValueError("Source must be MCP with conn_string")

            print(f"[MCP] Connecting to database via MCP: {source_id}")

            # MCP 클라이언트 생성 및 연결
            mcp_client = MCPClient(source_id, cfg.conn_string)
            await mcp_client.connect()

            texts: List[str] = []
            metas: List[Dict[str, Any]] = []
            ids: List[str] = []
            tables_for_catalog: List[Dict[str, Any]] = []

            try:
                # MCP를 통해 스키마 조회
                schema_data = await mcp_client.get_schema()
                tables = schema_data.get("tables", [])
                foreign_keys = schema_data.get("foreign_keys", [])

                print(f"[MCP] Retrieved {len(tables)} tables from database")

                # 각 테이블의 스키마 문서 생성
                for table in tables:
                    table_name = table["table_name"]
                    columns = table["columns"]
                    table_comment = table.get("comment", "")

                    lines = [f"TABLE {table_name}"]
                    if table_comment:
                        lines.append(f"  # 테이블 설명: {table_comment}")

                    columns_for_catalog = []
                    for col in columns:
                        col_name = col["column_name"]
                        col_type = col["data_type"]
                        nullable = col["is_nullable"]
                        col_comment = col.get("comment", "")

                        col_line = f"- {col_name} {col_type} nullable={nullable}"
                        if col_comment:
                            col_line += f"\n    # {col_comment}"

                        lines.append(col_line)

                        columns_for_catalog.append({
                            "name": col_name,
                            "type": col_type,
                            "comment": col_comment
                        })

                    # 테이블 카탈로그에 추가
                    tables_for_catalog.append({
                        "name": table_name,
                        "columns": columns_for_catalog,
                        "comment": table_comment
                    })

                    # 벡터 스토어용 문서 생성
                    doc = "\n".join(lines)
                    texts.append(doc)
                    metas.append({
                        "kind": "schema",
                        "table": table_name,
                        "source_id": source_id,
                        "tenant": tenant
                    })
                    ids.append(str(uuid.uuid4()))
                    print(f"[MCP] Added schema for table: {table_name}")

                # 외래 키 관계 처리
                for fk in foreign_keys:
                    doc = f"FK {fk['table']}.{','.join(fk['constrained_columns'])} -> {fk['referred_table']}.{','.join(fk['referred_columns'])}"
                    texts.append(doc)
                    metas.append({
                        "kind": "fk",
                        "table": fk['table'],
                        "source_id": source_id,
                        "tenant": tenant
                    })
                    ids.append(str(uuid.uuid4()))

                print(f"[MCP] Successfully collected {len(ids)} schema items")

                # 벡터 스토어에 저장
                if ids:
                    coll_name = self._coll(tenant, source_id)
                    print(f"[MCP] Storing {len(ids)} items in vector store: {coll_name}")
                    self.vector.add(coll_name, ids, texts, metas)

                    # 가드 레지스트리에 테이블 추가
                    all_tables = list(set([meta.get("table") for meta in metas if meta.get("table")]))
                    if all_tables:
                        self.guard_registry.add_tables(tenant, source_id, all_tables)
                        print(f"[MCP] Added {len(all_tables)} tables to guard registry")

                # 테이블 카탈로그 빌드 및 저장
                if tables_for_catalog:
                    print(f"[MCP] Building table catalog with {len(tables_for_catalog)} tables...")
                    build_and_store_table_catalog(tenant, source_id, tables_for_catalog)

                return len(ids)

            finally:
                # MCP 클라이언트 연결 종료
                await mcp_client.disconnect()

        except Exception as e:
            print(f"[MCP] Error in ingest_from_db_mcp: {str(e)}")
            raise

    async def ingest_from_file(
        self, tenant: str, source_name: str, file: UploadFile
    ) -> Dict[str, Any]:
        content = await file.read()
        ext = (file.filename or "").split(".")[-1].lower()
        if ext not in ["csv", "tsv", "xlsx", "xls", "json", "ndjson"]:
            raise ValueError("Unsupported file type")

        source_id = source_name  # for file sources, use name directly (tenant scoped)
        up_dir = os.environ.get("UPLOAD_DIR", "./uploads")
        os.makedirs(up_dir, exist_ok=True)
        with open(os.path.join(up_dir, file.filename), "wb") as f:
            f.write(content)

        try:
            self.registry.get(tenant, source_id)
        except KeyError:
            from .sources import SourceConfig

            self.registry._tenants.setdefault(tenant, {})[source_id] = SourceConfig(
                name=source_name, kind="file"
            )

        # Parse file and convert to DB schema format
        texts: List[str] = []
        metas: List[Dict[str, Any]] = []
        ids: List[str] = []

        try:
            if ext == "csv" or ext == "tsv":
                import csv

                delimiter = "\t" if ext == "tsv" else ","
                rows = content.decode("utf-8").strip().split("\n")
                reader = csv.DictReader(rows, delimiter=delimiter)

                # Group by table_name and collect table descriptions
                tables = {}
                table_descriptions = {}
                for row in reader:
                    table = row.get("table_name", "unknown")
                    if table not in tables:
                        tables[table] = []
                    tables[table].append(row)

                    # Capture table description if provided
                    if "table_description" in row and row["table_description"]:
                        table_descriptions[table] = row["table_description"]

                # Create schema documents for each table
                for table_name, columns in tables.items():
                    lines = [f"TABLE {table_name}"]

                    # Add table description if exists
                    if table_name in table_descriptions:
                        lines.append(
                            f"  # 테이블 설명: {table_descriptions[table_name]}"
                        )

                    for col in columns:
                        col_name = col.get("column_name", "")
                        data_type = col.get("data_type", "")
                        nullable = col.get("nullable", "true")
                        desc = col.get("description", "")
                        col_line = f"- {col_name} {data_type} nullable={nullable}"
                        lines.append(col_line)
                        if desc:
                            lines.append(f"    # {desc}")

                    doc = "\n".join(lines)
                    texts.append(doc)
                    metas.append(
                        {
                            "kind": "schema",
                            "table": table_name,
                            "source_id": source_id,
                            "tenant": tenant,
                        }
                    )
                    ids.append(str(uuid.uuid4()))

            elif ext == "json":
                data = json.loads(content.decode("utf-8"))
                if isinstance(data, list):
                    # Group by table_name and collect table descriptions
                    tables = {}
                    table_descriptions = {}
                    for row in data:
                        table = row.get("table_name", "unknown")
                        if table not in tables:
                            tables[table] = []
                        tables[table].append(row)

                        # Capture table description if provided
                        if "table_description" in row and row["table_description"]:
                            table_descriptions[table] = row["table_description"]

                    # Create schema documents for each table
                    for table_name, columns in tables.items():
                        lines = [f"TABLE {table_name}"]

                        # Add table description if exists
                        if table_name in table_descriptions:
                            lines.append(
                                f"  # 테이블 설명: {table_descriptions[table_name]}"
                            )

                        for col in columns:
                            col_name = col.get("column_name", "")
                            data_type = col.get("data_type", "")
                            nullable = col.get("nullable", True)
                            desc = col.get("description", "")
                            col_line = f"- {col_name} {data_type} nullable={nullable}"
                            lines.append(col_line)
                            if desc:
                                lines.append(f"    # {desc}")

                        doc = "\n".join(lines)
                        texts.append(doc)
                        metas.append(
                            {
                                "kind": "schema",
                                "table": table_name,
                                "source_id": source_id,
                                "tenant": tenant,
                            }
                        )
                        ids.append(str(uuid.uuid4()))

            elif ext == "ndjson":
                lines_data = content.decode("utf-8").strip().split("\n")
                rows = [json.loads(line) for line in lines_data if line.strip()]

                # Group by table_name and collect table descriptions
                tables = {}
                table_descriptions = {}
                for row in rows:
                    table = row.get("table_name", "unknown")
                    if table not in tables:
                        tables[table] = []
                    tables[table].append(row)

                    # Capture table description if provided
                    if "table_description" in row and row["table_description"]:
                        table_descriptions[table] = row["table_description"]

                # Create schema documents for each table
                for table_name, columns in tables.items():
                    lines = [f"TABLE {table_name}"]

                    # Add table description if exists
                    if table_name in table_descriptions:
                        lines.append(
                            f"  # 테이블 설명: {table_descriptions[table_name]}"
                        )

                    for col in columns:
                        col_name = col.get("column_name", "")
                        data_type = col.get("data_type", "")
                        nullable = col.get("nullable", True)
                        desc = col.get("description", "")
                        col_line = f"- {col_name} {data_type} nullable={nullable}"
                        lines.append(col_line)
                        if desc:
                            lines.append(f"    # {desc}")

                    doc = "\n".join(lines)
                    texts.append(doc)
                    metas.append(
                        {
                            "kind": "schema",
                            "table": table_name,
                            "source_id": source_id,
                            "tenant": tenant,
                        }
                    )
                    ids.append(str(uuid.uuid4()))

            # Store in vector database
            if ids:
                coll_name = self._coll(tenant, source_id)
                self.vector.add(coll_name, ids, texts, metas)

                # Add all tables to guard registry
                all_tables = list(
                    set([meta.get("table") for meta in metas if meta.get("table")])
                )
                if all_tables:
                    self.guard_registry.add_tables(tenant, source_id, all_tables)
                    print(
                        f"Added {len(all_tables)} tables to guard registry for file source"
                    )

            return {"source_id": source_id, "chunks_indexed": len(ids)}

        except Exception as e:
            print(f"Error parsing file: {e}")
            return {"source_id": source_id, "chunks_indexed": 0, "error": str(e)}


# --- NEW: table catalog writer ---
import numpy as np


def _hash_embed(text: str, dim: int = 384) -> List[float]:
    """Generate a deterministic embedding from text using hash."""
    h = abs(hash(text)) % (10**6)
    rng = np.random.default_rng(h)
    v = rng.random(dim)
    return (v / (np.linalg.norm(v) + 1e-9)).tolist()


def build_and_store_table_catalog(
    tenant: str, source_id: str, tables: List[Dict[str, Any]]
) -> None:
    """
    Build and store table catalog with entity/centrality scoring.

    Args:
        tenant: Tenant identifier
        source_id: Source identifier
        tables: List of table metadata dicts with structure:
            [{"name": str, "columns": [{"name": str, "type": str, "comment": str}], "comment": str}]
    """
    # For now, store catalog metadata as JSON file
    # TODO: Implement proper vector store integration when VectorStore interface is stable
    catalog_dir = os.environ.get("CATALOG_DIR", ".catalog")
    os.makedirs(catalog_dir, exist_ok=True)

    catalog_file = os.path.join(catalog_dir, f"{tenant}_{source_id}_tables.json")

    catalog_data = []
    for t in tables:
        cols = [c["name"] for c in t.get("columns", [])]
        keywords = f"{t['name']} {t.get('comment', '')} " + " ".join(cols)
        entity = 0.0

        # Simple USER entity hint
        if any(
            k in " ".join(cols).lower()
            for k in (
                "name",
                "kor_name",
                "email",
                "mobile",
                "last_login",
                "가입",
                "등급",
                "성명",
                "이름",
            )
        ):
            entity = 0.7

        centrality = 0.0  # Can be computed from FK statistics

        catalog_data.append(
            {
                "table": t["name"],
                "keywords": keywords,
                "entity": entity,
                "centrality": centrality,
                "columns": cols,
                "comment": t.get("comment", ""),
            }
        )

    with open(catalog_file, "w", encoding="utf-8") as f:
        json.dump(catalog_data, f, ensure_ascii=False, indent=2)

    print(f"Saved table catalog to {catalog_file}")
