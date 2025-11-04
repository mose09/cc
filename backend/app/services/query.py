import asyncio
import json
import os
import re
from typing import Any, Dict, List, Optional

import sqlalchemy as sa
from sqlalchemy import text as sqltext

from .guard_tables import GuardTableRegistry
from .llm import LLMClient
from .mcp_client import MCPClient
from .sources import SourceRegistry
from .sql_guard import enforce, extract_tables_from_context
from .table_grounding import resolve_user_table
from .vector_store import ChromaVectorStore, PgVectorStore, SimpleVectorStore

# MCP 사용 여부 환경 변수
USE_MCP = os.getenv("USE_MCP", "false").lower() == "true"


class QueryService:
    def __init__(
        self,
        registry: SourceRegistry,
        vector,
        guard_registry: GuardTableRegistry = None,
    ):
        self.registry = registry
        self.vector = vector
        self.llm = LLMClient()
        self.guard_registry = guard_registry or GuardTableRegistry()

    def _coll(self, tenant: str, source_id: str) -> str:
        # ChromaDB requires collection names to match [a-zA-Z0-9._-]
        # Replace colon with underscore for compatibility
        return f"{tenant}_{source_id}"
    
    def _load_custom_keywords(self) -> Dict[str, List[str]]:
        """
        외부 설정 파일에서 커스텀 키워드 로드
        
        Returns:
            Dict[table_name, List[synonyms]]
        """
        custom_keywords = {}
        config_file = os.path.join(os.path.dirname(__file__), "..", "..", "table_keywords.json")
        
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    custom_defs = config.get("custom_keywords", {})
                    
                    for table_name, table_config in custom_defs.items():
                        if table_name.startswith("_"):  # 코멘트 스킵
                            continue
                        synonyms = table_config.get("synonyms", [])
                        if synonyms:
                            custom_keywords[table_name] = synonyms
                            
                print(f"[QueryService] Loaded custom keywords for {len(custom_keywords)} tables")
            except Exception as e:
                print(f"[QueryService] Warning: Could not load custom keywords: {e}")
        
        return custom_keywords

    def _build_table_metadata_cache(self, tenant: str, source_id: str) -> Dict[str, Dict]:
        """
        벡터 스토어에서 모든 테이블의 메타데이터를 가져와서 캐싱
        + 외부 설정 파일의 커스텀 키워드 병합
        
        Returns:
            Dict[table_name, Dict]: {
                "korean_name": str,
                "keywords": List[str],  # 자동 추출 + 커스텀 키워드
                "doc": str
            }
        """
        table_metadata = {}
        
        # 1. 외부 설정 파일에서 커스텀 키워드 로드
        custom_keywords = self._load_custom_keywords()
        
        try:
            coll_name = self._coll(tenant, source_id)
            
            # ChromaDB에서 모든 문서 조회
            import chromadb
            client = chromadb.PersistentClient(path=os.environ.get("VECTOR_DIR", ".chroma"))
            
            try:
                coll = client.get_collection(coll_name)
                results = coll.get(include=["documents", "metadatas"])
                
                # 각 문서에서 테이블 메타데이터 추출
                for doc, meta in zip(results.get("documents", []), results.get("metadatas", [])):
                    if not meta or not meta.get("table"):
                        continue
                    
                    table_name = meta.get("table")
                    
                    # 이미 처리된 테이블이면 스킵
                    if table_name in table_metadata:
                        continue
                    
                    korean_name = ""
                    # 문서에서 "# 테이블 설명:" 부분 추출
                    for line in doc.split('\n'):
                        if '테이블 설명:' in line:
                            korean_name = line.split('테이블 설명:')[1].strip()
                            break
                    
                    # 2. 자동 키워드 추출: 테이블명과 한글명에서
                    keywords = []
                    
                    # 영문 테이블명에서 키워드 추출 (언더스코어로 분리)
                    table_parts = table_name.lower().replace('t_', '').split('_')
                    keywords.extend([p for p in table_parts if len(p) > 1])
                    
                    # 한글명에서 키워드 추출 (언더스코어로 분리)
                    if korean_name:
                        korean_parts = korean_name.split('_')
                        keywords.extend(korean_parts)
                        # 전체 한글명도 키워드로 추가
                        keywords.append(korean_name)
                        # 공백 버전도 추가
                        keywords.append(korean_name.replace('_', ' '))
                    
                    # 3. 커스텀 키워드 병합 (동의어, 별칭 등)
                    if table_name in custom_keywords:
                        keywords.extend(custom_keywords[table_name])
                    
                    table_metadata[table_name] = {
                        "korean_name": korean_name,
                        "keywords": keywords,
                        "doc": doc
                    }
                    
            except Exception as e:
                print(f"[QueryService] Warning: Could not load table metadata: {e}")
                
        except Exception as e:
            print(f"[QueryService] Warning: Error accessing vector store: {e}")
        
        return table_metadata

    def _detect_table_names_in_query(self, tenant: str, source_id: str, user_text: str) -> List[str]:
        """
        사용자 질의에서 테이블명 감지 - 동적 키워드 매칭 방식
        하드코딩 없이 벡터 스토어의 메타데이터를 활용하여 자동으로 테이블 감지
        
        Returns:
            List[str]: 감지된 테이블명 리스트
        """
        detected_tables = []
        detected_info = []  # 디버깅용: (table, keyword, match_type)
        
        # 1. 영문 테이블명 직접 명시 (t_로 시작하는 패턴)
        table_pattern = r'\b(t_[a-z_]+)\b'
        english_tables = re.findall(table_pattern, user_text.lower())
        for table in english_tables:
            if table not in detected_tables:
                detected_tables.append(table)
                detected_info.append((table, table, "직접명시"))
        
        # 2. 테이블 메타데이터 캐시 빌드
        table_metadata = self._build_table_metadata_cache(tenant, source_id)
        
        # 3. 키워드 기반 동적 매칭
        # 사용자 질의를 토큰화 (간단한 공백 분리)
        user_tokens = set(user_text.lower().split())
        
        # 각 테이블에 대해 키워드 매칭 수행
        for table_name, metadata in table_metadata.items():
            if table_name in detected_tables:
                continue  # 이미 감지된 테이블은 스킵
            
            keywords = metadata.get("keywords", [])
            
            # 키워드 매칭: 사용자 질의에 테이블의 키워드가 포함되는지 확인
            for keyword in keywords:
                keyword_lower = keyword.lower()
                
                # 방법 1: 완전 일치 (토큰 단위)
                if keyword_lower in user_tokens:
                    detected_tables.append(table_name)
                    detected_info.append((table_name, keyword, "토큰완전일치"))
                    break
                
                # 방법 2: 부분 문자열 일치 (2글자 이상 키워드만)
                if len(keyword) >= 2 and keyword in user_text:
                    detected_tables.append(table_name)
                    detected_info.append((table_name, keyword, "부분일치"))
                    break
        
        # 4. 디버깅 로그 출력
        if detected_info:
            print(f"[QueryService] 🔍 Auto-detected tables from query:")
            for table, keyword, match_type in detected_info:
                korean_name = table_metadata.get(table, {}).get("korean_name", "")
                print(f"  - {table} ({korean_name})")
                print(f"    매칭: '{keyword}' via {match_type}")
        
        return detected_tables

    def _retrieve(
        self,
        tenant: str,
        source_id: str,
        text: str,
        top_k: int = 5,
        allowed_tables: Optional[List[str]] = None,
        force_include_tables: Optional[List[str]] = None,
    ):
        """
        스키마 검색 with 강제 포함 테이블 지원
        
        Args:
            force_include_tables: 검색 결과에 반드시 포함할 테이블들
        """
        name = self._coll(tenant, source_id)
        if allowed_tables is not None:
            print(f"[QueryService._retrieve] 📂 Filtering by allowed_tables: {allowed_tables}")
        else:
            print(f"[QueryService._retrieve] 🔓 No table filtering applied")

        results = self.vector.query(
            name=name, text=text, top_k=top_k, allowed_tables=allowed_tables
        )

        # 강제 포함 테이블이 있으면 해당 테이블의 스키마를 추가로 검색
        if force_include_tables:
            print(f"[QueryService._retrieve] ⭐ Force including tables: {force_include_tables}")
            for table in force_include_tables:
                # 해당 테이블의 스키마를 직접 검색
                table_results = self.vector.query(
                    name=name, text=f"table {table}", top_k=3, allowed_tables=[table]
                )
                # 중복 제거하면서 추가
                for tr in table_results:
                    if tr not in results:
                        results.append(tr)
            print(f"[QueryService._retrieve] ✅ Total chunks after force inclusion: {len(results)}")

        if allowed_tables is not None:
            # Verify that results only contain allowed tables
            # results is a list of tuples: (score, id, doc, metadata)
            retrieved_tables = set()
            for chunk in results:
                if isinstance(chunk, tuple) and len(chunk) >= 4:
                    meta = chunk[3]  # metadata is the 4th element
                    if meta and "table" in meta:
                        retrieved_tables.add(meta["table"])
            print(f"[QueryService._retrieve] ✓ Retrieved chunks from tables: {retrieved_tables}")

            # Check if any retrieved tables are not in allowed list
            unexpected = retrieved_tables - set(allowed_tables)
            if unexpected:
                print(f"[QueryService._retrieve] ⚠️ WARNING: Found chunks from unexpected tables: {unexpected}")

        return results

    def _execute_sql(self, conn_str: str, sql: str, source_id: str = None) -> Dict[str, Any]:
        """
        SQL 실행 - USE_MCP 설정에 따라 MCP 또는 직접 연결 사용
        """
        if USE_MCP and source_id:
            # MCP를 통한 비동기 실행
            return asyncio.run(self._execute_sql_mcp(source_id, conn_str, sql))
        else:
            # 기존 SQLAlchemy 직접 연결
            return self._execute_sql_direct(conn_str, sql)

    async def _execute_sql_mcp(self, source_id: str, conn_str: str, sql: str) -> Dict[str, Any]:
        """MCP 클라이언트를 통한 SQL 실행"""
        mcp_client = MCPClient(source_id, conn_str)
        try:
            await mcp_client.connect()

            # EXPLAIN 쿼리 실행
            explain = ""
            try:
                explain = await mcp_client.execute_explain(sql)
            except Exception as e:
                explain = f"EXPLAIN error: {e}"

            # 실제 쿼리 실행
            result = await mcp_client.execute_query(sql)

            return {
                "columns": result["columns"],
                "rows": result["rows"],
                "explain": explain
            }

        finally:
            await mcp_client.disconnect()

    def _execute_sql_direct(self, conn_str: str, sql: str) -> Dict[str, Any]:
        """SQLAlchemy를 통한 직접 SQL 실행 (기존 코드)"""
        engine = sa.create_engine(conn_str)
        with engine.begin() as con:
            try:
                con.execute(sqltext("SET LOCAL statement_timeout = 5000"))
            except Exception:
                pass
            explain = []
            try:
                rows = con.execute(sqltext("EXPLAIN " + sql)).fetchall()
                explain = [str(r[0]) for r in rows]
            except Exception as e:
                explain = [f"EXPLAIN error: {e}"]
            res = con.execute(sqltext(sql)).mappings().all()
            cols = list(res[0].keys()) if res else []
            rows = [dict(r) for r in res]
        return {"columns": cols, "rows": rows, "explain": "\n".join(explain)}

    def nl_query(
        self,
        tenant: str,
        source_id: str,
        user_text: str,
        top_k: int = 10,
        allowed_tables: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        # Determine if category is specified (allowed_tables provided from outside)
        category_specified = allowed_tables is not None

        # 0) 사용자 질의에서 테이블명 자동 감지 (영문 + 한글)
        detected_tables = self._detect_table_names_in_query(tenant, source_id, user_text)
        if detected_tables:
            print(f"[QueryService] 🔍 Auto-detected tables in user query: {detected_tables}")

        # 1) Schema grounding: Resolve user table with entity scoring and SQL probing
        # Skip grounding if category is specified (we already know which tables to use)
        grounding_result: Optional[Dict[str, Any]] = None
        if not category_specified:
            try:
                grounding_result = resolve_user_table(
                    self.vector, tenant, source_id, user_text
                )
                if grounding_result.get("confident"):
                    print(
                        f"[QueryService] 🎯 Schema grounding: {grounding_result.get('chosen_table')} "
                        f"(confidence: {grounding_result.get('confidence'):.2f}, "
                        f"probe_count: {grounding_result.get('probe_count')})"
                    )
                else:
                    print(
                        f"[QueryService] ⚠️  Schema grounding: low confidence, using fallback retrieval"
                    )
            except Exception as e:
                print(
                    f"[QueryService] ⚠️  Schema grounding failed: {e}, using fallback retrieval"
                )
                grounding_result = None
        else:
            print(
                f"[QueryService] 📂 Category specified with {len(allowed_tables)} tables, skipping schema grounding"
            )

        # 2) Determine allowed tables first
        # 카테고리가 지정된 경우 카테고리 테이블 사용, 아니면 guard registry 테이블 사용
        if allowed_tables is None:
            allowed_tables = self.guard_registry.get_tables(tenant, source_id)

        # Retrieve relevant schemas with table filtering
        # 카테고리가 지정된 경우 해당 테이블의 스키마만 검색
        # 감지된 테이블이 있으면 force_include_tables로 전달하여 반드시 포함
        chunks = self._retrieve(
            tenant, source_id, user_text, top_k=top_k, 
            allowed_tables=allowed_tables,
            force_include_tables=detected_tables if detected_tables else None
        )
        ctx = "\n".join([c[2] for c in chunks]) if chunks else ""
        allowed_schema: Optional[Dict[str, list]] = None

        # If grounding provided a confident schema subset, use it (only when category not specified)
        if (
            not category_specified
            and grounding_result
            and grounding_result.get("confident")
            and grounding_result.get("schema_subset")
        ):
            allowed_schema = grounding_result["schema_subset"]
            # Override allowed_tables with grounded tables
            allowed_tables = list(allowed_schema.keys())
            print(f"[QueryService] ✅ Using grounded schema: {allowed_tables}")
        elif category_specified and allowed_tables:
            print(
                f"[QueryService] 📂 Using category tables: {len(allowed_tables)} tables: {allowed_tables[:10]}"
            )
        elif allowed_tables:
            print(
                f"[QueryService] Guard registry tables for {tenant}/{source_id}: {len(allowed_tables)} tables"
            )
            print(
                f"[QueryService] ✅ Using guard registry: {allowed_tables[:10]}... (showing first 10)"
            )
        else:
            # Fallback to extracting from context if guard registry is empty
            print(
                f"[QueryService] ⚠️  Guard registry empty, falling back to context extraction"
            )
            allowed_tables = extract_tables_from_context(ctx)
            print(
                f"[QueryService] Extracted {len(allowed_tables)} tables from context: {allowed_tables[:10]}"
            )

        rules = "\n".join(
            [
                "You are a PostgreSQL SQL assistant.",
                "Only generate SELECT statements; DML/DDL not allowed.",
                "CRITICAL: You MUST ONLY use columns that are explicitly listed in the [SCHEMA] section below.",
                "- Before using ANY column, verify it exists in the table schema.",
                "- Do NOT assume or guess column names.",
                "- Do NOT use columns from similar tables.",
                "- If a column doesn't exist, find the closest matching column from the schema or inform the user.",
                "Add LIMIT if not present (default: 10).",
                "Do NOT end SQL with semicolon.",
            ]
        )

        # 사용자가 명시한 테이블이 있으면 우선순위 규칙 추가
        priority_tables_note = ""
        if detected_tables:
            priority_tables_note = f"\n\n⚠️ PRIORITY TABLES: The user explicitly mentioned these tables: {', '.join(detected_tables)}\n" + \
                                   "You MUST use these tables as the primary tables for the query.\n" + \
                                   "Do NOT use other similar tables unless absolutely necessary for JOIN relationships."

        # Few-shot examples for column validation, date handling and table joins
        examples = "\n".join(
            [
                "IMPORTANT: Column Validation",
                "- Always check the schema before using any column.",
                "- Example: If schema shows 't_md_ptnr_m has columns: ptnr_id, ptnr_nm, bizno'",
                "  Good: SELECT ptnr_nm FROM t_md_ptnr_m WHERE ptnr_nm LIKE '%엘씨씨%'",
                "  Bad:  SELECT ptnr_chrgr_nm FROM t_md_ptnr_m WHERE ptnr_chrgr_nm LIKE '%엘씨씨%'  -- ptnr_chrgr_nm doesn't exist!",
                "",
                "IMPORTANT: Date Format Handling",
                "- If a date column is VARCHAR(8) or VARCHAR2(8) with format 'YYYYMMDD' (e.g., '20250101'),",
                "  you MUST use TO_DATE(column_name, 'YYYYMMDD') to convert it before date comparison.",
                "",
                "Example 1: Recent 1 month data",
                "Bad:  WHERE tr_dt >= CURRENT_DATE - INTERVAL '1 month'",
                "Good: WHERE TO_DATE(tr_dt, 'YYYYMMDD') >= CURRENT_DATE - INTERVAL '1 month'",
                "",
                "Example 2: Specific date range",
                "Bad:  WHERE tr_dt BETWEEN '20250101' AND '20250131'",
                "Good: WHERE tr_dt BETWEEN '20250101' AND '20250131'  -- String comparison is OK for BETWEEN with YYYYMMDD",
                "",
                "Example 3: Date comparison",
                "If tr_dt is VARCHAR(8) storing '20250115':",
                "Good: WHERE TO_DATE(tr_dt, 'YYYYMMDD') >= CURRENT_DATE - INTERVAL '1 month'",
                "Good: WHERE tr_dt >= TO_CHAR(CURRENT_DATE - INTERVAL '1 month', 'YYYYMMDD')",
                "",
                "IMPORTANT: Table Join Relationships",
                "- t_iv_txbl_item_d (세금계산서품목) → t_iv_txbl_m (세금계산서) : JOIN ON txblno",
                "- t_iv_txbl_m (세금계산서) → t_md_ptnr_m (협력사) : JOIN ON spler_bizno = bizno",
                "- t_iv_txbl_item_d does NOT have ptnr_id column. Use t_iv_txbl_m.spler_bizno instead.",
                "",
                "Example: Query for partner order amounts",
                "SELECT p.ptnr_id, p.ptnr_nm, SUM(i.sply_vamt) AS total",
                "FROM t_iv_txbl_item_d i",
                "JOIN t_iv_txbl_m m ON i.txblno = m.txblno",
                "JOIN t_md_ptnr_m p ON m.spler_bizno = p.bizno",
                "WHERE TO_DATE(i.tr_dt, 'YYYYMMDD') >= CURRENT_DATE - INTERVAL '1 month'",
                "GROUP BY p.ptnr_id, p.ptnr_nm",
            ]
        )

        prompt = f"[RULES]\n{rules}{priority_tables_note}\n\n[EXAMPLES]\n{examples}\n\n[SCHEMA]\n{ctx}\n\n[USER]\n{user_text}\nReturn JSON: {{intent, parameters, sql}}"
        out = self.llm.chat(prompt)

        # Guard with optional schema-level validation
        sql = out.get("sql", "SELECT 1")
        try:
            safe_sql = enforce(
                sql, allowed_tables, default_limit=1000, allowed_schema=allowed_schema
            )
        except Exception as e:
            return {
                "prompt": prompt,
                "retrieved": len(chunks),
                "llm": out,
                "guard_error": str(e),
                "allowed_tables": allowed_tables,
                "grounding": grounding_result,
                "retrieved_chunks": [
                    {"table": c[3].get("table", "N/A"), "score": c[0]} for c in chunks
                ],
            }

        result = {
            "prompt": prompt,
            "retrieved": len(chunks),
            "llm": out,
            "safe_sql": safe_sql,
            "allowed_tables": allowed_tables,
            "grounding": grounding_result,
            "allowed_schema": allowed_schema,
        }

        # Execute if MCP
        try:
            cfg = self.registry.get(tenant, source_id)
            if cfg.kind == "mcp":
                if not cfg.conn_string:
                    result["execution_error"] = (
                        "연결문자열이 설정되지 않았습니다. DB 관리 페이지에서 연결문자열을 설정해주세요."
                    )
                else:
                    # source_id를 전달하여 MCP 사용 시 활용
                    exec_res = self._execute_sql(cfg.conn_string, safe_sql, source_id=source_id)
                    result.update(exec_res)
        except Exception as e:
            result["execution_error"] = str(e)

        return result
