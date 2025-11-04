import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .security.auth import tenant_from_key
from .services.categories import CategoryConfig, CategoryRegistry
from .services.guard_tables import GuardTableRegistry
from .services.ingest import IngestService
from .services.query import QueryService
from .services.sources import SourceConfig, SourceRegistry, set_global_registry
from .services.table_grounding import AliasGlossary

load_dotenv()

# Configure logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(log_dir / "backend.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# Query log storage (persistent JSON file)
QUERY_LOGS_FILE = ".query_logs.json"
query_logs: list = []


def _load_query_logs():
    """Load query logs from disk"""
    global query_logs
    if os.path.exists(QUERY_LOGS_FILE):
        try:
            with open(QUERY_LOGS_FILE, "r", encoding="utf-8") as f:
                query_logs = json.load(f)
            print(f"Loaded {len(query_logs)} query logs from {QUERY_LOGS_FILE}")
        except Exception as e:
            print(f"Error loading query logs: {e}")
            query_logs = []
    else:
        query_logs = []


def _save_query_logs():
    """Save query logs to disk"""
    try:
        with open(QUERY_LOGS_FILE, "w", encoding="utf-8") as f:
            json.dump(query_logs, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving query logs: {e}")


# Load existing query logs on startup
_load_query_logs()

# Print loaded environment variables
print("\nLoaded environment variables in main.py:")
print(f"ADMIN_API_KEY: {os.environ.get('ADMIN_API_KEY')}")
print(f"EXTRA_KEYS: {os.environ.get('EXTRA_KEYS')}\n")

app = FastAPI(title="NaturalSQL Backend", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

registry = SourceRegistry()
guard_registry = GuardTableRegistry()
category_registry = CategoryRegistry()
ingest = IngestService(registry, guard_registry)
query_svc = QueryService(registry, ingest.vector, guard_registry)

# Set global registry for helper functions (used by table_grounding.py)
set_global_registry(registry)

# Global glossary instance (in-memory PoC, will be persisted to VectorStore/DB later)
_GLOSSARY = AliasGlossary()


class CreateSource(BaseModel):
    name: str
    kind: str  # "mcp" | "file"
    db_type: Optional[str] = None  # "postgres", etc
    conn_string: Optional[str] = None


class QueryReq(BaseModel):
    source_id: str
    text: str
    top_k: int = 5
    category_id: Optional[str] = None  # 카테고리 선택 시 해당 카테고리의 테이블만 사용


def get_tenant(x_api_key: Optional[str] = Header(default=None)):
    return tenant_from_key(x_api_key)


@app.get("/health")
def health():
    return {"ok": True, "version": "0.3.0"}


@app.get("/stats")
def get_stats(ctx=Depends(get_tenant)):
    tenant, _ = ctx
    sources = registry.list_sources(tenant)

    # Count total indexed chunks for this tenant
    total_chunks = 0
    try:
        import chromadb

        client = chromadb.PersistentClient(path=os.environ.get("VECTOR_DIR", ".chroma"))
        collections = client.list_collections()

        # Count chunks for collections belonging to this tenant
        for coll in collections:
            if coll.name.startswith(f"{tenant}_"):
                total_chunks += coll.count()
    except Exception as e:
        print(f"Error counting chunks: {e}")

    return {
        "source_count": len(sources),
        "indexed_chunks": total_chunks,
        "tenant": tenant,
    }


@app.get("/sources")
def list_sources(ctx=Depends(get_tenant)):
    tenant, _ = ctx
    return registry.list_sources(tenant)


@app.post("/sources")
def create_source(req: CreateSource, ctx=Depends(get_tenant)):
    tenant, role = ctx
    cfg = SourceConfig(
        name=req.name, kind=req.kind, db_type=req.db_type, conn_string=req.conn_string
    )
    sid = registry.add_source(tenant, cfg)
    return {"source_id": sid, "config": cfg.model_dump()}


@app.put("/sources/{source_id}")
def update_source(source_id: str, req: CreateSource, ctx=Depends(get_tenant)):
    tenant, role = ctx
    try:
        cfg = SourceConfig(
            name=req.name,
            kind=req.kind,
            db_type=req.db_type,
            conn_string=req.conn_string,
        )
        registry.update_source(tenant, source_id, cfg)
        return {"source_id": source_id, "config": cfg.model_dump()}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/sources/{source_id}/chunks")
def get_source_chunks(source_id: str, ctx=Depends(get_tenant)):
    tenant, _ = ctx
    try:
        import chromadb

        client = chromadb.PersistentClient(path=os.environ.get("VECTOR_DIR", ".chroma"))
        coll_name = f"{tenant}_{source_id}"

        collections = client.list_collections()
        coll = None
        for c in collections:
            if c.name == coll_name:
                coll = c
                break

        if not coll:
            return {"chunks": [], "total": 0}

        # Get all chunks
        results = coll.get(include=["documents", "metadatas"])
        chunks = []
        for doc, meta in zip(results["documents"], results["metadatas"]):
            chunks.append(
                {
                    "document": doc,  # Return full document without truncation
                    "metadata": meta,
                }
            )

        return {"chunks": chunks, "total": len(chunks)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/sources/{source_id}")
def delete_source(source_id: str, ctx=Depends(get_tenant)):
    tenant, role = ctx
    try:
        # Delete from registry
        registry.delete_source(tenant, source_id)

        # Delete from guard registry
        guard_registry.delete_source(tenant, source_id)

        # Delete from vector store
        import chromadb

        client = chromadb.PersistentClient(path=os.environ.get("VECTOR_DIR", ".chroma"))
        coll_name = f"{tenant}_{source_id}"

        try:
            client.delete_collection(coll_name)
        except Exception as e:
            print(f"Warning: Could not delete collection {coll_name}: {e}")

        return {"ok": True, "message": "Source deleted successfully"}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/ingest/db/{source_id}")
def ingest_db(source_id: str, ctx=Depends(get_tenant)):
    tenant, _ = ctx
    try:
        count = ingest.ingest_from_db(tenant, source_id)
        return {"ok": True, "chunks_indexed": count}
    except Exception as e:
        print(f"Error in ingest_db: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/ingest/file")
async def ingest_file(
    source_name: str = Form(...), file: UploadFile = File(...), ctx=Depends(get_tenant)
):
    tenant, _ = ctx
    try:
        info = await ingest.ingest_from_file(tenant, source_name, file)
        return {"ok": True, **info}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/query")
def query(req: QueryReq, ctx=Depends(get_tenant)):
    tenant, _ = ctx
    try:
        # 카테고리가 지정된 경우 해당 카테고리의 테이블만 필터링
        category_tables = None
        if req.category_id:
            try:
                category_tables = category_registry.get_tables_for_category(
                    tenant, req.source_id, req.category_id
                )
                logger.info(
                    f"Using category '{req.category_id}' with tables: {category_tables}"
                )
            except KeyError:
                logger.warning(f"Category not found: {req.category_id}")

        result = query_svc.nl_query(
            tenant,
            req.source_id,
            req.text,
            top_k=req.top_k,
            allowed_tables=category_tables,
        )

        # Extract grounding information for response and logging
        grounding = result.get("grounding")
        schema_grounding = None
        if grounding:
            schema_grounding = {
                "chosen_table": grounding.get("chosen_table"),
                "confidence": grounding.get("confidence"),
                "alternatives": grounding.get("alternatives", []),
                "probe_count": grounding.get("probe_count"),
            }

            # Log grounding information
            logger.info(
                f"Schema grounding - Tenant: {tenant}, Source: {req.source_id}, "
                f"Query: '{req.text[:50]}...', "
                f"Chosen: {schema_grounding.get('chosen_table')}, "
                f"Confidence: {schema_grounding.get('confidence'):.2f if schema_grounding.get('confidence') else 'N/A'}, "
                f"Probe count: {schema_grounding.get('probe_count')}, "
                f"Alternatives: {len(schema_grounding.get('alternatives', []))}"
            )

        # Add schema_grounding to response if available
        if schema_grounding:
            result["schema_grounding"] = schema_grounding

        # Log query execution
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "tenant": tenant,
            "source_id": req.source_id,
            "query_text": req.text,
            "sql": result.get("safe_sql") or result.get("llm", {}).get("sql"),
            "success": "columns" in result and result["columns"],
            "error": result.get("guard_error") or result.get("execution_error"),
            "grounding": schema_grounding,
        }
        query_logs.append(log_entry)
        # Keep only last 100 logs
        if len(query_logs) > 100:
            query_logs.pop(0)
        # Save to disk
        _save_query_logs()

        logger.info(
            f"Query executed - Tenant: {tenant}, Source: {req.source_id}, "
            f"Success: {log_entry['success']}, "
            f"SQL: {log_entry['sql'][:100] if log_entry['sql'] else 'N/A'}..."
        )

        return result
    except Exception as e:
        logger.error(
            f"Query failed - Tenant: {tenant}, Source: {req.source_id}, "
            f"Query: '{req.text[:50]}...', Error: {str(e)}"
        )
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/query-logs")
def get_query_logs(ctx=Depends(get_tenant), limit: int = 10):
    tenant, _ = ctx
    # Filter logs by tenant and return most recent
    tenant_logs = [log for log in query_logs if log["tenant"] == tenant]
    return {"logs": tenant_logs[-limit:][::-1]}


# Admin: Glossary Management (PoC - in-memory)
admin_router = APIRouter(prefix="/admin", tags=["admin"])


@admin_router.post("/glossary/pin")
def pin_glossary(term: str, table: str, ctx=Depends(get_tenant)):
    """
    관리자가 특정 용어를 테이블에 고정(핀).
    예: term="사용자", table="users" -> 향후 "사용자" 쿼리 시 users 테이블 우선 선택

    현재는 프로세스 메모리에만 저장. 추후 VectorStore나 DB로 영구 저장 예정.
    """
    tenant, _ = ctx
    _GLOSSARY.pin(term, table)
    logger.info(
        f"Glossary pin added - Tenant: {tenant}, Term: '{term}', Table: '{table}'"
    )
    return {"ok": True, "pinned": {term: table}}


@admin_router.get("/glossary/pins")
def get_pins(ctx=Depends(get_tenant)):
    """
    현재 고정된 용어-테이블 매핑 조회
    """
    tenant, _ = ctx
    return {"ok": True, "pins": _GLOSSARY.pinned}


@admin_router.delete("/glossary/pin")
def unpin_glossary(term: str, ctx=Depends(get_tenant)):
    """
    특정 용어의 고정(핀) 해제
    """
    tenant, _ = ctx
    if term in _GLOSSARY.pinned:
        del _GLOSSARY.pinned[term]
        logger.info(f"Glossary pin removed - Tenant: {tenant}, Term: '{term}'")
        return {"ok": True, "message": f"Pin removed for term: {term}"}
    else:
        raise HTTPException(status_code=404, detail=f"No pin found for term: {term}")


# Include admin router
app.include_router(admin_router)


# Guard Tables Management
@app.get("/guard/tables")
def list_guard_tables(ctx=Depends(get_tenant)):
    """모든 소스의 가드 허용 테이블 조회"""
    tenant, _ = ctx
    return guard_registry.get_all_tables(tenant)


@app.get("/guard/tables/{source_id}")
def get_guard_tables(source_id: str, ctx=Depends(get_tenant)):
    """특정 소스의 가드 허용 테이블 조회 (테이블 설명 포함)"""
    tenant, _ = ctx
    tables = guard_registry.get_tables(tenant, source_id)

    # Get table descriptions from vector store
    table_info = {}
    try:
        # Retrieve schema chunks for this source
        collection_name = f"{tenant}_{source_id}"
        chunks = query_svc.vector.query(
            name=collection_name,
            text="테이블",  # Generic query to get all schemas
            top_k=min(len(tables) * 2, 500)  # Get enough chunks
        )

        # Extract table descriptions from schema documents
        for score, _id, doc, meta in chunks:
            table_name = meta.get("table", "")
            kind = meta.get("kind", "")

            if table_name and table_name not in table_info and kind == "schema":
                # Parse description from schema document
                description = ""
                lines = doc.split('\n')
                for line in lines:
                    # Look for table description line
                    if '테이블:' in line or 'Table:' in line:
                        if '-' in line:
                            description = line.split('-', 1)[1].strip()
                            break
                    elif line.startswith('- ') and not description:
                        # Sometimes description is in bullet point format
                        description = line.strip('- ').strip()
                        break

                table_info[table_name] = description

    except Exception as e:
        logger.warning(f"Failed to load table descriptions: {e}")

    # Build response with table info
    tables_with_info = []
    for table in tables:
        tables_with_info.append({
            "name": table,
            "description": table_info.get(table, ""),
        })

    return {
        "source_id": source_id,
        "tables": tables,  # Keep backward compatibility
        "tables_with_info": tables_with_info,
        "count": len(tables)
    }


class GuardTablesRequest(BaseModel):
    tables: list[str]


@app.post("/guard/tables/{source_id}")
def add_guard_tables(source_id: str, req: GuardTablesRequest, ctx=Depends(get_tenant)):
    """가드 허용 테이블 추가"""
    tenant, _ = ctx
    guard_registry.add_tables(tenant, source_id, req.tables)
    return {
        "ok": True,
        "message": f"Added {len(req.tables)} tables to guard",
        "tables": req.tables,
    }


@app.delete("/guard/tables/{source_id}")
def remove_guard_tables(
    source_id: str, req: GuardTablesRequest, ctx=Depends(get_tenant)
):
    """가드 허용 테이블 제거"""
    tenant, _ = ctx
    guard_registry.remove_tables(tenant, source_id, req.tables)
    return {
        "ok": True,
        "message": f"Removed {len(req.tables)} tables from guard",
        "tables": req.tables,
    }


# Category Management
class CreateCategoryRequest(BaseModel):
    category_id: str
    name: str
    description: Optional[str] = None
    tables: List[str]


class RecommendTablesRequest(BaseModel):
    category_name: str
    description: str


@app.get("/categories/{source_id}")
def list_categories(source_id: str, ctx=Depends(get_tenant)):
    """특정 소스의 모든 카테고리 조회"""
    tenant, _ = ctx
    categories = category_registry.list_categories(tenant, source_id)
    return {"source_id": source_id, "categories": categories, "count": len(categories)}


@app.post("/categories/{source_id}")
def create_category(
    source_id: str, req: CreateCategoryRequest, ctx=Depends(get_tenant)
):
    """카테고리 생성"""
    tenant, _ = ctx
    config = CategoryConfig(
        name=req.name, description=req.description, tables=req.tables
    )
    category_registry.create_category(tenant, source_id, req.category_id, config)
    return {
        "ok": True,
        "message": f"Category '{req.name}' created",
        "category_id": req.category_id,
    }


@app.put("/categories/{source_id}/{category_id}")
def update_category(
    source_id: str,
    category_id: str,
    req: CreateCategoryRequest,
    ctx=Depends(get_tenant),
):
    """카테고리 업데이트"""
    tenant, _ = ctx
    config = CategoryConfig(
        name=req.name, description=req.description, tables=req.tables
    )
    try:
        category_registry.update_category(tenant, source_id, category_id, config)
        return {
            "ok": True,
            "message": f"Category '{category_id}' updated",
        }
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.delete("/categories/{source_id}/{category_id}")
def delete_category(source_id: str, category_id: str, ctx=Depends(get_tenant)):
    """카테고리 삭제"""
    tenant, _ = ctx
    try:
        category_registry.delete_category(tenant, source_id, category_id)
        return {"ok": True, "message": f"Category '{category_id}' deleted"}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/categories/{source_id}/recommend")
def recommend_tables(
    source_id: str, req: RecommendTablesRequest, ctx=Depends(get_tenant)
):
    """LLM을 사용하여 카테고리 설명에 맞는 테이블 추천"""
    tenant, _ = ctx

    # Get all available tables from guard registry
    available_tables = guard_registry.get_tables(tenant, source_id)
    if not available_tables:
        return {"recommended_tables": [], "reasoning": "사용 가능한 테이블이 없습니다."}

    # Get table schemas from vector store
    try:
        # Retrieve all table schemas
        chunks = query_svc._retrieve(tenant, source_id, req.description, top_k=30)

        # Extract unique table information with their schemas
        table_info = {}
        for score, _id, doc, meta in chunks:
            table_name = meta.get("table", "")
            if table_name and table_name in available_tables:
                if table_name not in table_info:
                    table_info[table_name] = {
                        "schema": doc,
                        "score": score
                    }

        # Build prompt for LLM
        table_schemas = "\n\n".join([
            f"테이블명: {name}\n스키마:\n{info['schema']}"
            for name, info in sorted(table_info.items(), key=lambda x: x[1]['score'], reverse=True)[:20]
        ])

        prompt = f"""다음은 데이터베이스의 테이블 스키마 정보입니다.

[사용 가능한 테이블 스키마]
{table_schemas}

[카테고리 정보]
카테고리명: {req.category_name}
카테고리 설명: {req.description}

위 카테고리 설명에 가장 적합한 테이블들을 추천해주세요.
추천할 때는 테이블의 용도, 컬럼 정보, 카테고리와의 관련성을 고려하세요.

다음 JSON 형식으로 응답해주세요:
{{
    "recommended_tables": ["table1", "table2", ...],
    "reasoning": "추천 이유에 대한 간단한 설명"
}}

추천하는 테이블은 최대 10개까지만 선택하세요."""

        # Call LLM
        from .services.llm import LLMClient
        llm = LLMClient()
        result = llm.chat(prompt)

        # Extract recommended tables
        recommended = result.get("recommended_tables", [])
        reasoning = result.get("reasoning", "")

        # Validate recommended tables exist in available tables
        valid_recommendations = [t for t in recommended if t in available_tables]

        logger.info(
            f"Table recommendation for category '{req.category_name}': "
            f"{len(valid_recommendations)} tables recommended"
        )

        return {
            "recommended_tables": valid_recommendations,
            "reasoning": reasoning,
            "total_available": len(available_tables),
            "total_analyzed": len(table_info),
        }

    except Exception as e:
        logger.error(f"Error recommending tables: {e}")
        raise HTTPException(status_code=500, detail=f"추천 중 오류 발생: {str(e)}")


# ============================================================
# Monitoring Endpoints
# ============================================================

@app.get("/metrics")
def get_metrics(x_api_key: Optional[str] = Header(None)):
    """
    백엔드 시스템 지표 조회
    - 시스템 리소스 (CPU, 메모리, 디스크)
    - API 호출 통계
    - LLM 사용 통계
    - 데이터베이스/벡터스토어 연결 상태
    
    참고: API Key는 선택사항 (모니터링 목적)
    """
    try:
        from .services.monitoring import MonitoringService, llm_stats
        
        monitoring = MonitoringService()
        
        # 시스템 리소스
        system_resources = monitoring.get_system_resources()
        
        # API 통계
        api_stats = monitoring.get_api_statistics(query_logs)
        
        # LLM 통계
        llm_statistics = llm_stats.get_stats()
        
        # DB 상태
        db_status = monitoring.get_database_status()
        
        return {
            "system": system_resources,
            "api": api_stats,
            "llm": llm_statistics,
            "database": db_status,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error getting metrics: {e}")
        raise HTTPException(status_code=500, detail=f"지표 조회 중 오류 발생: {str(e)}")


@app.get("/logs")
def get_logs(
    limit: int = 100,
    level: Optional[str] = None,
    search: Optional[str] = None,
    x_api_key: Optional[str] = Header(None)
):
    """
    백엔드 로그 조회
    - limit: 조회할 로그 라인 수 (기본 100, 최대 500)
    - level: 로그 레벨 필터 (ALL, INFO, WARNING, ERROR)
    - search: 검색 키워드
    
    참고: API Key는 선택사항 (모니터링 목적)
    """
    try:
        from .services.monitoring import MonitoringService
        
        # Limit 제한
        limit = min(limit, 500)
        
        monitoring = MonitoringService()
        logs = monitoring.read_logs(limit=limit, level=level, search=search)
        
        return {
            "logs": logs,
            "count": len(logs),
            "filters": {
                "limit": limit,
                "level": level or "ALL",
                "search": search or ""
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error getting logs: {e}")
        raise HTTPException(status_code=500, detail=f"로그 조회 중 오류 발생: {str(e)}")
