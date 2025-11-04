# 자연어 질의 테이블명 자동 감지 기능 추가

## 변경 날짜
2025-10-28

## 문제점
사용자가 자연어 질의에 테이블명을 명시했는데도 LLM이 다른 테이블을 사용하는 문제가 있었습니다.

## 해결 방법

### 1. 테이블명 자동 감지 함수 추가 (`_detect_table_names_in_query`)
- **영문 테이블명 감지**: `t_`로 시작하는 테이블명 패턴을 정규식으로 추출
- **한글 키워드 매핑**: 한글 키워드를 테이블명으로 자동 변환
  - 예: "협력업체", "협력사", "파트너" → `t_md_ptnr_m`
  - 예: "세금계산서", "계산서" → `t_iv_txbl_m`
  - 예: "발주", "구매", "발주서" → `t_po_po_m`
  - 총 22개 한글 키워드 매핑 지원

### 2. 강제 테이블 포함 기능 (`_retrieve` 함수 개선)
- `force_include_tables` 파라미터 추가
- 감지된 테이블의 스키마를 검색 결과에 반드시 포함
- 중복 제거 로직으로 효율성 유지

### 3. LLM 프롬프트 개선
- 감지된 테이블이 있을 경우 "PRIORITY TABLES" 섹션 추가
- LLM에게 사용자가 명시한 테이블을 우선적으로 사용하도록 명시적 지시

## 사용 예시

### 영문 테이블명 명시
```
사용자: "t_po_po_m 테이블에서 최근 발주 10건 조회"
→ 자동 감지: ['t_po_po_m']
→ LLM은 t_po_po_m 테이블 우선 사용
```

### 한글 키워드 사용
```
사용자: "협력업체별 최근 1개월 발주금액 TOP 10"
→ 자동 감지: ['t_md_ptnr_m', 't_po_po_m']
→ 해당 테이블들의 스키마가 검색에 포함됨
```

### 영문 + 한글 혼합
```
사용자: "t_md_ptnr_m 테이블에서 협력업체 목록 조회"
→ 자동 감지: ['t_md_ptnr_m']
→ 중복 제거 후 정확한 테이블 사용
```

## 로그 메시지
- `[QueryService] 🔍 Detected Korean keyword 'XXX' -> table 'YYY'`
- `[QueryService] 🔍 Auto-detected tables in user query: [...]`
- `[QueryService._retrieve] ⭐ Force including tables: [...]`
- `[QueryService._retrieve] ✅ Total chunks after force inclusion: N`

## 영향 범위
- `backend/app/services/query.py` 파일 수정
- 기존 기능에는 영향 없음 (하위 호환성 유지)
- 카테고리 지정 기능과 함께 동작 가능

## 향후 개선 사항
- 벡터 스토어의 메타데이터에서 동적으로 한글 매핑 학습
- 동의어 사전 확장
- 사용자 정의 테이블 별칭 지원

