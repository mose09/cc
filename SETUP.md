# 프로젝트 설정 가이드

## 🚀 빠른 시작

### 1. 백엔드 설정

```bash
cd backend

# 가상환경 생성 및 활성화
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 패키지 설치
pip install -r requirements.txt

# 환경 변수 설정
cp .env.example .env
# .env 파일을 편집하여 API 키 설정

# 서버 실행
uvicorn app.main:app --reload --port 8000
```

### 2. 프론트엔드 설정

```bash
cd frontend

# 패키지 설치
npm install

# 개발 서버 실행
npm run dev
```

브라우저에서 http://localhost:5173 접속 후 우측 상단에 API Key를 입력하세요.

---

## 🔐 인증 설정

### .env 파일 설정 예시

```bash
# 관리자 키
ADMIN_API_KEY=my-admin-secret-key

# 테넌트별 키 (쉼표로 구분)
EXTRA_KEYS=teamA-key:teamA,teamB-key:teamB

# LLM 프로바이더 (mock, openai, azure)
LLM_PROVIDER=mock

# 벡터 스토어 (simple, chroma, pgvector)
VECTOR_STORE=chroma
VECTOR_DIR=.chroma
```

### API 키 테스트

```bash
# 헬스 체크 (인증 불필요)
curl http://localhost:8000/health

# 소스 목록 조회 (인증 필요)
curl -H "X-API-Key: teamA-key" http://localhost:8000/sources
```

---

## 📊 기능 체크리스트

### ✅ 인증/멀티테넌시
- [x] X-API-Key 기반 테넌트 분리
- [x] 키→테넌트 매핑 (`backend/app/security/auth.py`)
- [x] 소스/벡터 컬렉션 네임스페이스 분리 (`tenant:sourceId`)
- [x] 모든 엔드포인트에 `get_tenant` 적용

### ✅ SQL 가드레일
- [x] SELECT/WITH만 허용, DML/DDL 금지
- [x] 다중 스테이트먼트 금지
- [x] LIMIT 자동 추가
- [x] RAG 컨텍스트 테이블만 FROM/JOIN 허용
- [x] **스키마 그라운딩 화이트리스트**: 컬럼 레벨 검증 지원
  - 테이블별 허용 컬럼 리스트 적용 (`{"table": ["col1", "col2"]}`)
  - SELECT 절의 모든 컬럼이 허용 스키마에 포함되는지 검증
  - 그라운딩 결과가 confident일 경우 자동 적용
- [x] 파일: `backend/app/services/sql_guard.py`

### ✅ 차트 시각화
- [x] 결과 테이블 표시
- [x] X/Y 컬럼 선택
- [x] Bar/Line 차트 렌더링
- [x] CSV 다운로드 버튼
- [x] 파일: `frontend/src/pages/Query.tsx`
- [x] 의존성: chart.js, react-chartjs-2

### ✅ Vector 스토어 테넌트 스코프
- [x] Simple/Chroma/pgvector 모두 지원
- [x] 컬렉션 이름에 테넌트 반영 (`{tenant}:{source_id}`)
- [x] 파일: `backend/app/services/vector_store.py`

---

## 🧪 테스트 시나리오

### 1. DB 소스 등록 및 인덱싱

1. 프론트엔드에서 **DB 관리** 메뉴로 이동
2. 소스 등록:
   - 이름: `my-postgres`
   - 종류: `MCP(DB)`
   - DB 타입: `postgres`
   - 연결문자열: `postgresql+psycopg2://user:password@localhost:5432/mydb`
3. **DB정보 자동추출 → 벡터 저장** 버튼 클릭
4. 스키마가 벡터 스토어에 인덱싱됨

### 2. 파일 업로드

1. **파일 업로드** 메뉴로 이동
2. 소스 이름 입력 (예: `sales_data`)
3. CSV, Excel, JSON 파일 선택
4. **업로드 & 스키마 인덱싱** 버튼 클릭

### 3. 자연어 질의

1. **자연어 질의** 메뉴로 이동
2. 소스 선택
3. 질문 입력 (예: "협력업체별 최근 1개월 발주금액 TOP 10")
4. **실행** 버튼 클릭
5. 결과 확인:
   - LLM SQL (Guarded) - SQL 가드 적용된 쿼리
   - EXPLAIN - 실행 계획
   - 결과 테이블
   - 차트 (X/Y 축 선택 가능)
   - CSV 다운로드

---

## 🔧 고급 설정

### OpenAI 사용

```bash
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

### Azure OpenAI 사용

```bash
LLM_PROVIDER=azure
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_DEPLOYMENT=gpt-4o-mini
```

### pgvector 사용

```bash
VECTOR_STORE=pgvector
PGVECTOR_CONN=postgresql+psycopg2://user:password@localhost:5432/nlq
PGVECTOR_TABLE=nlq_embeddings
```

pgvector 사용 시 PostgreSQL에 pgvector 확장 설치 필요:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

---

## 📝 주의사항

1. **SQL Guard는 경량 정규식 기반**입니다. 프로덕션 환경에서는 SQL 파서(JSQLParser/SQLGlot) 사용을 권장합니다.

2. **LLM Provider를 mock으로 설정**하면 샘플 SQL만 반환합니다. 실제 사용 시 OpenAI 또는 Azure 설정이 필요합니다.

3. **벡터 스토어 데이터**는 `.chroma` 디렉토리에 저장됩니다. 삭제하면 모든 인덱싱 데이터가 손실됩니다.

4. **API Key는 환경 변수**로 관리하며, 각 테넌트는 자신의 키로만 자신의 소스에 접근할 수 있습니다.

---

## 🐛 트러블슈팅

### 백엔드 실행 오류

```bash
# 가상환경 활성화 확인
which python
# 출력: .../nlq-generic-project-v3/backend/.venv/bin/python

# 패키지 재설치
pip install -r requirements.txt --upgrade
```

### 프론트엔드 실행 오류

```bash
# node_modules 삭제 후 재설치
rm -rf node_modules package-lock.json
npm install
```

### CORS 오류

- 백엔드 `main.py`에서 CORS 설정 확인
- 프론트엔드 `api.ts`에서 `API_BASE` URL 확인

### 401 Unauthorized

- API Key가 올바르게 입력되었는지 확인
- `.env` 파일에 해당 키가 등록되어 있는지 확인

---

## 📚 다음 단계

- [ ] 질의 로그 기록 및 모니터링
- [ ] 테넌트별 사용량 제한
- [ ] 다중 시리즈 차트 지원
- [ ] SQL 파서 기반 정교한 가드레일
- [ ] 캐싱 레이어 추가

