# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

NaturalSQL v3는 인증, SQL 보안 가드, 스키마 그라운딩, 시각화 기능을 갖춘 자연어-SQL 쿼리 시스템입니다. 한국어/영어 자연어 쿼리를 안전한 SQL로 변환하여 데이터베이스에 대해 실행하고, 선택적으로 차트 시각화와 함께 결과를 반환합니다.

**핵심 아키텍처:**
- **백엔드 (FastAPI)**: LLM 통합, 벡터 검색(RAG), SQL 가드, 멀티테넌시를 갖춘 Python REST API
- **프론트엔드 (React + Vite)**: 쿼리 인터페이스, 소스 관리, 가드 테이블, 차트 렌더링 기능을 갖춘 TypeScript SPA

## 개발 명령어

### 백엔드 설정 및 실행
```bash
cd backend
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env  # API 키 및 설정 구성
uvicorn app.main:app --reload --port 8000
```

### 프론트엔드 설정 및 실행
```bash
cd frontend
npm install
npm run dev  # http://localhost:5173 에서 실행
npm run build  # 프로덕션 빌드
```

### 테스트
별도의 공식 테스트 스위트는 없습니다. 수동 테스트 방법:
- 프론트엔드 UI: http://localhost:5173
- 백엔드 API 문서: http://localhost:8000/docs
- 직접 curl 명령어 (README 예시 참조)

### 코드 검증
```bash
# 백엔드: Python 문법 체크
cd backend
python -m py_compile app/main.py app/services/*.py

# 프론트엔드: TypeScript 체크
cd frontend
npm run build  # 타입 에러 시 실패
```

## 아키텍처

### 데이터베이스 연결 방식

시스템은 두 가지 PostgreSQL 연결 방식을 지원합니다:

**1. 직접 연결 (기본값, USE_MCP=false)**
```
[FastAPI Backend]
    ↓ (SQLAlchemy)
[PostgreSQL Database]
```
- `psycopg2` + `SQLAlchemy`를 사용한 직접 연결
- 간단하고 빠른 설정
- 단일 데이터베이스 소스에 적합

**2. MCP 서버를 통한 연결 (USE_MCP=true, 기본값)**
```
[FastAPI Backend (MCP Client)]
    ↓ (stdio/JSON-RPC)
[PostgreSQL MCP Server]
    ↓ (SQL)
[PostgreSQL Database]
```
- Anthropic의 Model Context Protocol 사용 (**현재 기본 연결 방식**)
- 표준화된 인터페이스로 다양한 데이터 소스 통합 가능
- 연결 풀링 및 보안 강화
- Node.js와 npm 필요 (MCP 서버 실행용)

**MCP 장점:**
- 보안: 연결 문자열을 백엔드에서 분리, 중앙화된 접근 제어
- 확장성: 향후 MySQL, BigQuery 등 다른 데이터 소스 추가 용이
- 표준화: AI/LLM 친화적인 프로토콜
- 관리: MCP 서버 레벨에서 쿼리 로깅/모니터링

**설정 방법:**
- 기본적으로 MCP가 활성화되어 있음 (`USE_MCP=true`)
- Node.js 설치 후 스크립트 실행: `./scripts/setup-mcp.sh`
- 백엔드는 필요 시 자동으로 MCP 서버 프로세스 시작
- 직접 연결 사용하려면 `.env`에서 `USE_MCP=false` 설정

### 요청 흐름: 자연어 → SQL → 결과

1. **인증** ([backend/app/security/auth.py](backend/app/security/auth.py))
   - 모든 요청에 `X-API-Key` 헤더 필요
   - 키는 `.env`의 `ADMIN_API_KEY`, `EXTRA_KEYS`를 통해 테넌트에 매핑
   - 테넌트 격리: 소스와 벡터 컬렉션은 `{tenant}_{source_id}` 형식으로 스코핑

2. **쿼리 처리** ([backend/app/services/query.py](backend/app/services/query.py))
   - `QueryService.nl_query()`가 전체 파이프라인 조율:
     - **스키마 그라운딩** (선택적, 카테고리 지정 시 스킵): `table_grounding.py`를 사용해 가장 관련성 높은 테이블 식별:
       - 하이브리드 검색 (BM25 + 의미 유사도)
       - 엔터티 스코어링 (USER 테이블 감지)
       - SQL 프로빙 (예: `SELECT COUNT(*) WHERE last_name = '김'`)
       - 반환값: `{"confident": bool, "chosen_table": str, "confidence": float, "schema_subset": {...}}`
     - **RAG 검색**: 벡터 스토어에서 상위 k개 스키마 청크 가져오기, 선택적 필터링:
       - 카테고리 테이블 (`category_id` 제공 시)
       - 가드 레지스트리 테이블 (기본 화이트리스트)
       - 스키마 그라운딩 결과 (신뢰도 높은 경우)
     - **LLM 생성**: 규칙, 예시, 스키마가 포함된 프롬프트를 LLM(OpenAI/Azure/mock)에 전송
       - 프롬프트에 엄격한 지침 포함: SELECT만 허용, 컬럼 존재 확인, YYYYMMDD 날짜 처리, 테이블 조인 준수
     - **SQL 가드** ([backend/app/services/sql_guard.py](backend/app/services/sql_guard.py)): 생성된 SQL 검증
       - DML/DDL 차단 (INSERT, UPDATE, DELETE, DROP 등)
       - 다중 문장 쿼리 차단 (`;` 구분자)
       - FROM/JOIN 테이블을 허용 목록과 대조 검증
       - SELECT 컬럼을 스키마와 대조 검증 (`allowed_schema` 제공 시)
       - LIMIT 자동 추가 (누락된 경우)
     - **실행** (소스가 "mcp" 타입인 경우): SQLAlchemy로 검증된 SQL 실행 (5초 타임아웃), EXPLAIN 포함

3. **벡터 스토어** ([backend/app/services/vector_store.py](backend/app/services/vector_store.py))
   - 세 가지 구현: `SimpleVectorStore` (인메모리), `ChromaVectorStore` (기본값), `PgVectorStore`
   - **중요**: 모든 벡터 스토어는 `query()` 메서드에서 `allowed_tables` 필터링 지원
   - ChromaDB는 메타데이터 필터링 사용: `{"table": {"$in": allowed_tables}}`
   - 컬렉션 명명: 테넌트별 격리를 위해 `{tenant}_{source_id}`

4. **가드 테이블 레지스트리** ([backend/app/services/guard_tables.py](backend/app/services/guard_tables.py))
   - (테넌트, 소스)별 허용 테이블 화이트리스트 유지
   - 인메모리 딕셔너리: `{(tenant, source_id): set([table1, table2, ...])}`
   - 카테고리가 지정되지 않은 경우 쿼리 파이프라인에서 기본 `allowed_tables`로 사용

5. **카테고리** ([backend/app/services/categories.py](backend/app/services/categories.py))
   - 사용자 정의 테이블 그룹핑 (예: "영업", "인사")
   - 각 카테고리 구성: `{category_id, name, description, tables: List[str]}`
   - 쿼리에서 `category_id` 지정 시, 해당 테이블만 사용 (가드 레지스트리 오버라이드)
   - `/categories/{source_id}/recommend` 엔드포인트는 LLM을 사용해 카테고리 설명에 맞는 테이블 제안

### 멀티테넌시 모델

- **테넌트 격리**: 각 API 키는 테넌트(또는 "admin")에 매핑
- **스코핑된 리소스**:
  - 소스: `SourceRegistry._sources[tenant][source_id]`
  - 벡터 컬렉션: `{tenant}_{source_id}`
  - 가드 테이블: `GuardTableRegistry._tables[(tenant, source_id)]`
  - 쿼리 로그: `tenant` 필드로 필터링

### LLM 통합 ([backend/app/services/llm.py](backend/app/services/llm.py))

- 세 가지 프로바이더 지원: `mock`, `openai`, `azure`
- `.env`로 구성: `LLM_PROVIDER`, `OPENAI_API_KEY`, `AZURE_OPENAI_API_KEY` 등
- JSON 응답 예상: `{"intent": str, "parameters": dict, "sql": str}`
- 마크다운 코드 블록 처리: `\`\`\`json...`\`\`\`` 또는 `\`\`\`...`\`\``에서 JSON 추출

### 인제스션 ([backend/app/services/ingest.py](backend/app/services/ingest.py))

- **DB 인제스션** (`/ingest/db/{source_id}`):
  - PostgreSQL `information_schema`에서 스키마 자동 추출
  - 스키마 청크 생성: `TABLE {table}\n- {column}: {type}\n...`
  - 메타데이터 추가: `{"kind": "schema", "table": table_name}`
  - 추출된 테이블로 가드 레지스트리 채우기
- **파일 인제스션** (`/ingest/file`):
  - CSV/TSV 파일 지원
  - 처음 100개 행에서 스키마 추론
  - 소스 타입은 "file"이어야 함

## 환경 설정 (.env)

**개발 필수 설정:**
```bash
# 인증
ADMIN_API_KEY=your-admin-key
EXTRA_KEYS=teamA-key:teamA,teamB-key:teamB

# MCP (Model Context Protocol) 설정 - 기본 활성화
USE_MCP=true  # 기본값: MCP 서버를 통해 PostgreSQL 연결
MCP_POSTGRES_SERVER_CMD=npx
MCP_POSTGRES_SERVER_ARGS=-y,@modelcontextprotocol/server-postgres

# LLM (하나 선택)
LLM_PROVIDER=openai  # or azure, mock
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini

# 벡터 스토어
VECTOR_STORE=chroma  # or simple, pgvector
VECTOR_DIR=.chroma
```

**참고**: Node.js 16+ 및 npm이 필요합니다 (MCP 서버 실행용)

**Azure OpenAI 사용 시:**
```bash
LLM_PROVIDER=azure
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o-mini
```

**MCP를 사용한 PostgreSQL 연결:**
```bash
# MCP 활성화
USE_MCP=true

# Node.js와 npm이 설치되어 있어야 함
# MCP 서버는 백엔드가 DB 접근 시 자동으로 시작됨
```

## 주요 구현 세부사항

### 스키마 그라운딩 로직 ([backend/app/services/table_grounding.py](backend/app/services/table_grounding.py))

**목적**: 사용자 쿼리에 가장 적합한 테이블 식별 (예: "김씨 성을 가진 사람" → `users` 테이블)

**스코어링 구성요소** (α=0.45, β=0.2, γ=0.2, δ=0.1, ε=0.15):
- 텍스트 유사도 (의미 임베딩 코사인)
- BM25 키워드 매칭
- 엔터티 스코어 (USER/NAME 엔터티 존재)
- 중앙성 (외래키 참조)
- 속성 적합도 (이름/이메일 컬럼 존재)

**프로빙**: `SELECT COUNT(*) FROM users WHERE last_name = '김'`과 같은 테스트 쿼리 실행하여 데이터 존재 확인

**출력**: 점수 ≥ 0.6이면 `confident=True` 반환, 컬럼 레벨 가드를 위한 `schema_subset` 포함

### SQL 가드 검증 흐름

1. 쿼리가 SELECT 또는 WITH로 시작하는지 확인
2. 금지된 키워드 차단 (INSERT, UPDATE, DELETE, DROP 등)
3. 다중 문장 차단 (세미콜론)
4. FROM/JOIN 테이블을 `allowed_tables` 또는 `allowed_schema.keys()`와 대조하여 추출 및 검증
5. `allowed_schema` 제공 시: SELECT 컬럼이 스키마에 존재하는지 검증
6. LIMIT 누락 시 `LIMIT {default_limit}` 추가

### 카테고리 기반 필터링

사용자가 프론트엔드에서 카테고리 선택 시:
1. 프론트엔드에서 `POST /query`에 `category_id` 필드 포함하여 전송
2. 백엔드에서 카테고리 테이블 확인: `CategoryRegistry.get_tables_for_category()`
3. 벡터 검색 및 SQL 가드를 위해 `allowed_tables` 파라미터 설정
4. **스키마 그라운딩 스킵** (카테고리에서 이미 테이블 지정됨)
5. LLM은 RAG 컨텍스트에서 카테고리 테이블의 스키마만 확인

### 프론트엔드 상태 관리

- **Redux/Context 없음**: React `useState` 및 props 사용
- **API 키**: 컴포넌트 상태에 저장, `X-API-Key` 헤더로 전달
- **라우터**: React Router v6, 라우트 구성:
  - `/` - 쿼리 페이지
  - `/sources` - 소스 관리
  - `/guard-tables` - 가드 테이블 설정
  - `/categories` - 카테고리 관리 (신규 기능)

## 일반적인 작업 흐름

### 새 LLM 프로바이더 추가

1. [backend/app/services/llm.py](backend/app/services/llm.py) 업데이트:
   - `__init__`에 환경 변수 추가
   - `_chat_<provider>()` 메서드 구현
   - `chat()` if/elif 체인에 추가
2. [backend/.env.example](backend/.env.example)에 새 설정 키 업데이트
3. README에 설정 지침 업데이트

### 새 벡터 스토어 추가

1. [backend/app/services/vector_store.py](backend/app/services/vector_store.py)에 클래스 생성, 다음 메서드 구현:
   - `add(name, ids, texts, metadatas)`
   - `query(name, text, top_k, allowed_tables)` - **`allowed_tables` 필터링 필수 지원**
2. `VectorStore` 타입 별칭 업데이트
3. [backend/app/main.py](backend/app/main.py)에서 `VECTOR_STORE` 환경 변수 기반 초기화 로직 추가

### SQL 가드 규칙 수정

[backend/app/services/sql_guard.py](backend/app/services/sql_guard.py) 수정:
- `FORBIDDEN` 정규식: 차단 키워드 추가/제거
- `enforce()`: 커스텀 검증 로직 추가
- 컬럼 검증: `validate_columns_against_schema()` 수정

**참고**: SQL 가드는 정규식 기반 파싱을 사용합니다. 프로덕션에서는 SQL 파서 라이브러리(JSQLParser, SQLGlot) 사용을 고려하세요.

### 쿼리 파이프라인 디버깅

콘솔 출력으로 상세 로깅 확인:
```python
# backend/app/services/query.py 출력:
[QueryService] 🎯 Schema grounding: {table} (confidence: {score})
[QueryService._retrieve] 📂 Filtering by allowed_tables: [...]
[SQL Guard] Checking SQL (first 100 chars): ...
[SQL Guard] ✅ All tables OK: [...]
[LLM] Raw response: ...
```

`/query` 응답 JSON 확인:
- `prompt`: 전체 LLM 프롬프트
- `retrieved`: RAG 청크 개수
- `llm`: LLM 출력 (intent, parameters, sql)
- `safe_sql`: 가드 검증된 SQL
- `guard_error`: 검증 실패 이유
- `grounding`: 스키마 그라운딩 결과
- `allowed_tables`: 필터링에 사용된 테이블
- `columns`, `rows`: 실행 결과 (MCP 소스인 경우)

### 일반적인 오류 해결

**"Column not in allowed schema"**:
- LLM이 존재하지 않는 컬럼으로 SQL 생성
- 응답의 `prompt` 필드를 확인하여 스키마가 포함되었는지 검증
- `/guard/tables/{source_id}`를 통해 가드 테이블이 올바르게 구성되었는지 확인
- `grounding` 필드에서 스키마 그라운딩 결과 확인

**"Table not allowed"**:
- LLM이 가드 레지스트리 또는 카테고리에 없는 테이블 사용
- `/guard/tables/{source_id}` 확인 - 예상 테이블 목록이 있어야 함
- 카테고리 사용 시: 카테고리에 해당 테이블이 포함되어 있는지 확인

**"Invalid X-API-Key"**:
- `.env`에 `ADMIN_API_KEY` 또는 `EXTRA_KEYS`에 일치하는 키가 있는지 확인
- 키 문자열에 공백이 없는지 확인
- 서버 로그에 "Added key mapping: {key} -> {tenant}" 출력 확인

**DATE 비교 오류 (예: "operator does not exist: character varying >= interval")**:
- VARCHAR(8) 날짜 컬럼(YYYYMMDD 형식)은 `TO_DATE()` 변환 필요
- LLM 프롬프트에 날짜 처리 예시가 포함되어 있는지 확인 (query.py 194-208줄)
- 다른 날짜 형식을 다루는 경우 예시 섹션 업데이트

## 데이터 영속성

**현재 상태:**
- 소스: 인메모리 (`SourceRegistry._sources`)
- 가드 테이블: 인메모리 (`GuardTableRegistry._tables`)
- 카테고리: 인메모리 (`CategoryRegistry._categories`)
- 쿼리 로그: 영구 JSON 파일 (`.query_logs.json`)
- 벡터 임베딩: ChromaDB persistent client (`.chroma/`)

**프로덕션 환경**: 다중 인스턴스 배포를 위해 레지스트리를 PostgreSQL/Redis로 마이그레이션 고려

## 보안 고려사항

- `.env`에 API 키를 평문으로 저장 - 프로덕션에서는 시크릿 관리 사용
- SQL 가드는 정규식 기반 - 모든 인젝션 벡터에 대해 완벽하지 않음
- API 엔드포인트에 레이트 리미팅 없음
- CORS가 모든 출처 허용 (`allow_origins=["*"]`) - 프로덕션에서 제한 필요
- SQL 실행 타임아웃 강제 없음 (DB 레벨 `statement_timeout`에 의존)

## 파일 구조

```
backend/app/
├── main.py              # FastAPI 앱, 라우트, 레지스트리, 쿼리 로깅
├── security/
│   └── auth.py          # API 키 → 테넌트 매핑
└── services/
    ├── query.py         # 쿼리 파이프라인 조율
    ├── llm.py           # LLM 클라이언트 (OpenAI/Azure/mock)
    ├── vector_store.py  # 벡터 스토리지 구현
    ├── sql_guard.py     # SQL 검증 및 보안
    ├── table_grounding.py  # 프로빙을 통한 스키마 그라운딩
    ├── guard_tables.py  # 테이블 화이트리스트 레지스트리
    ├── categories.py    # 카테고리 관리
    ├── sources.py       # 소스 구성 레지스트리
    └── ingest.py        # DB 및 파일 스키마 인제스션

frontend/src/
├── main.tsx            # 앱 진입점, 라우터 설정
└── pages/
    ├── Query.tsx       # 차트가 있는 메인 쿼리 인터페이스
    ├── Sources.tsx     # 소스 CRUD
    ├── GuardTables.tsx # 가드 테이블 관리
    └── Categories.tsx  # LLM 추천 기능이 있는 카테고리 CRUD
```

## 한영 혼용 코드베이스

- 주석과 변수명에 한글과 영어 혼용
- 사용자 대면 문자열은 한글 (UI 레이블, 에러 메시지)
- 코드/API는 영어 사용 (함수명, 엔드포인트)
- LLM 프롬프트에 한국어 예시 포함하여 한국어 쿼리 처리 향상
