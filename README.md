# NaturalSQL v3 (Auth + Guard + Charts)

이번 단계에서 추가된 기능:
- ✅ **API Key 기반 인증 & 멀티테넌시**
  - 요청 헤더 `X-API-Key` 필수
  - 테넌트 스코프에 따라 소스/벡터 컬렉션 분리 (`{tenant}:{source}`)
  - `.env`의 `ADMIN_API_KEY`, `EXTRA_KEYS`로 키/테넌트 매핑
- ✅ **SQL Guard**
  - SELECT/WITH만 허용, DML/DDL 금지, 다중 스테이트먼트 금지
  - RAG 컨텍스트에서 추출한 테이블만 **FROM/JOIN 허용**
  - **스키마 그라운딩 화이트리스트**: 컬럼 레벨 검증 지원 (그라운딩 결과 활용)
  - LIMIT 자동 부여
- ✅ **차트 시각화**
  - 결과 테이블에서 X/Y 컬럼 선택 → Bar/Line 차트 렌더
  - CSV 다운로드 버튼

## 실행

### 사전 요구사항
- Python 3.8+
- **Node.js 16+ 및 npm** (필수 - MCP 서버 실행용)

### Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# .env에서 API 키/벡터 스토어/LLM 설정
# 기본적으로 MCP를 통해 PostgreSQL에 연결 (USE_MCP=true)
uvicorn app.main:app --reload --port 8000
```

**참고**:
- 시스템은 기본적으로 MCP 서버를 통해 PostgreSQL에 연결합니다
- MCP 서버는 백엔드 시작 시 자동으로 실행됩니다
- 직접 연결을 사용하려면 `.env`에서 `USE_MCP=false` 설정

### Frontend
```bash
cd frontend
npm i
npm run dev
# http://localhost:5173
# 상단 우측에 API Key 입력 후 사용
```

### MCP (Model Context Protocol) 설정

**MCP는 기본적으로 활성화되어 있습니다** (`USE_MCP=true`)

Node.js 설치 후 MCP 설정 스크립트 실행:

```bash
# 1. Node.js 및 npm 설치 확인
node --version  # v16 이상 필요
npm --version

# 2. MCP 환경 확인
./scripts/setup-mcp.sh

# 3. 백엔드 실행 (MCP 서버 자동 시작)
cd backend
uvicorn app.main:app --reload --port 8000
```

**MCP 장점 (현재 기본 동작):**
- 표준화된 데이터베이스 접근 프로토콜 (Anthropic 제공)
- 향후 다양한 데이터 소스 통합 용이 (MySQL, BigQuery 등)
- 연결 풀링 및 보안 강화
- AI/LLM 친화적 인터페이스

**MCP 단독 테스트:**
```bash
./scripts/test-mcp.sh "postgresql://user:pass@localhost:5432/dbname"
```

**직접 연결로 전환하려면:**
```bash
# backend/.env에서 설정 변경
USE_MCP=false
```

## 주요 엔드포인트 (모두 X-API-Key 필요)
- `POST /sources` — 소스 등록 (테넌트 스코프)
- `POST /ingest/db/{source_id}` — DB 자동추출 → 벡터 인덱싱
- `POST /ingest/file` — 파일 업로드 → 스키마 인덱싱
- `POST /query` — 자연어 질의 → RAG → LLM → **SQL Guard** → (MCP면) 실행 & EXPLAIN

## 스키마 그라운딩 확인

스키마 그라운딩 기능이 올바르게 동작하는지 확인:

```bash
curl -X POST http://localhost:8000/query \
  -H "X-API-Key: <테넌트키>" \
  -H "Content-Type: application/json" \
  -d '{"source_id":"main","text":"사용자 정보에서 김씨 성을 가진 사람을 조회해줘"}'
```

**기대되는 응답 필드:**
- `schema_grounding.chosen_table` — 선택된 테이블명 (예: `"users"`)
- `schema_grounding.confidence` — 신뢰도 점수 (0.0~1.0, ≥0.6이면 confident)
- `schema_grounding.probe_count` — SQL 프로빙 결과 (김씨 데이터 건수)
- `schema_grounding.alternatives` — 대안 후보 테이블 목록

예시 응답:
```json
{
  "schema_grounding": {
    "chosen_table": "users",
    "confidence": 0.82,
    "probe_count": 15,
    "alternatives": [
      {"table": "customers", "confidence": 0.65}
    ]
  },
  "llm": { "sql": "SELECT * FROM users WHERE last_name = '김' LIMIT 1000" },
  "columns": ["id", "name", "email"],
  "rows": [...]
}
```

## 노트
- Guard는 경량 정규식 기반입니다. 프로덕션에서는 SQL 파서(JSQLParser/SQLGlot)와 조인 화이트리스트 정책을 권장합니다.
- 차트는 단일 시리즈 예시입니다. 다중 시리즈/집계는 LLM 프롬프트/후처리로 확장하세요.
- **MCP가 기본 연결 방식입니다** (USE_MCP=true):
  - Anthropic의 Model Context Protocol을 통해 PostgreSQL에 연결합니다.
  - Node.js 런타임이 필요하며, 백엔드가 stdio를 통해 MCP 서버 프로세스와 통신합니다.
  - 직접 연결(SQLAlchemy)을 사용하려면 `.env`에서 `USE_MCP=false`로 설정하세요.
