"""
Oracle DB 테이블 메타데이터 → LLM 임베딩용 마크다운 변환 도구

사용법:
    python oracle_to_embeddings.py --host HOST --port 1521 --service ORCL \
        --user USER --password PASS --schema HR --output ./output

출력: 테이블별 .md 파일 + 전체 요약 _all_tables.md
"""

import argparse
import os
import sys
from dataclasses import dataclass, field

import oracledb


# ── 데이터 모델 ──────────────────────────────────────────────

@dataclass
class ColumnInfo:
    name: str
    data_type: str
    nullable: bool
    default: str | None
    comment: str | None
    is_pk: bool = False
    fk_ref: str | None = None  # "SCHEMA.TABLE(COLUMN)" 형식


@dataclass
class IndexInfo:
    name: str
    columns: list[str]
    is_unique: bool


@dataclass
class TableInfo:
    schema: str
    name: str
    comment: str | None
    columns: list[ColumnInfo] = field(default_factory=list)
    indexes: list[IndexInfo] = field(default_factory=list)
    row_count: int | None = None


# ── Oracle 메타데이터 추출 ───────────────────────────────────

class OracleMetadataExtractor:
    def __init__(self, connection: oracledb.Connection, schema: str):
        self.conn = connection
        self.schema = schema.upper()

    def get_tables(self) -> list[str]:
        """스키마의 모든 테이블 목록 조회"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT table_name FROM all_tables WHERE owner = :owner ORDER BY table_name",
            {"owner": self.schema},
        )
        return [row[0] for row in cur.fetchall()]

    def get_table_comment(self, table: str) -> str | None:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT comments FROM all_tab_comments "
            "WHERE owner = :owner AND table_name = :tbl AND comments IS NOT NULL",
            {"owner": self.schema, "tbl": table},
        )
        row = cur.fetchone()
        return row[0] if row else None

    def get_columns(self, table: str) -> list[ColumnInfo]:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT c.column_name, c.data_type, c.data_length, c.data_precision,
                   c.data_scale, c.nullable, c.data_default,
                   cc.comments
            FROM all_tab_columns c
            LEFT JOIN all_col_comments cc
                ON cc.owner = c.owner AND cc.table_name = c.table_name
                AND cc.column_name = c.column_name
            WHERE c.owner = :owner AND c.table_name = :tbl
            ORDER BY c.column_id
            """,
            {"owner": self.schema, "tbl": table},
        )
        columns = []
        for row in cur.fetchall():
            col_name, dtype, dlen, prec, scale, nullable, default, comment = row
            type_str = self._format_type(dtype, dlen, prec, scale)
            columns.append(ColumnInfo(
                name=col_name,
                data_type=type_str,
                nullable=(nullable == "Y"),
                default=default.strip() if default else None,
                comment=comment,
            ))
        return columns

    def _format_type(self, dtype: str, length: int | None, precision: int | None, scale: int | None) -> str:
        """Oracle 타입을 읽기 좋은 문자열로 변환"""
        if dtype in ("VARCHAR2", "CHAR", "NVARCHAR2", "NCHAR", "RAW"):
            return f"{dtype}({length})"
        if dtype == "NUMBER":
            if precision and scale:
                return f"NUMBER({precision},{scale})"
            if precision:
                return f"NUMBER({precision})"
            return "NUMBER"
        return dtype

    def get_primary_keys(self, table: str) -> set[str]:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT cc.column_name
            FROM all_constraints c
            JOIN all_cons_columns cc
                ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
            WHERE c.owner = :owner AND c.table_name = :tbl AND c.constraint_type = 'P'
            """,
            {"owner": self.schema, "tbl": table},
        )
        return {row[0] for row in cur.fetchall()}

    def get_foreign_keys(self, table: str) -> dict[str, str]:
        """컬럼 → 'REF_SCHEMA.REF_TABLE(REF_COLUMN)' 매핑 반환"""
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT cc.column_name,
                   rc.owner || '.' || rc.table_name || '(' || rcc.column_name || ')'
            FROM all_constraints c
            JOIN all_cons_columns cc
                ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
            JOIN all_constraints rc
                ON rc.owner = c.r_owner AND rc.constraint_name = c.r_constraint_name
            JOIN all_cons_columns rcc
                ON rcc.owner = rc.owner AND rcc.constraint_name = rc.constraint_name
                AND rcc.position = cc.position
            WHERE c.owner = :owner AND c.table_name = :tbl AND c.constraint_type = 'R'
            """,
            {"owner": self.schema, "tbl": table},
        )
        return {row[0]: row[1] for row in cur.fetchall()}

    def get_indexes(self, table: str) -> list[IndexInfo]:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT i.index_name, i.uniqueness,
                   LISTAGG(ic.column_name, ', ') WITHIN GROUP (ORDER BY ic.column_position)
            FROM all_indexes i
            JOIN all_ind_columns ic
                ON ic.index_owner = i.owner AND ic.index_name = i.index_name
            WHERE i.owner = :owner AND i.table_name = :tbl
            GROUP BY i.index_name, i.uniqueness
            ORDER BY i.index_name
            """,
            {"owner": self.schema, "tbl": table},
        )
        return [
            IndexInfo(name=row[0], is_unique=(row[1] == "UNIQUE"), columns=row[2].split(", "))
            for row in cur.fetchall()
        ]

    def get_row_count(self, table: str) -> int | None:
        """통계 기반 행 수 조회 (빠름, 근사치)"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT num_rows FROM all_tables WHERE owner = :owner AND table_name = :tbl",
            {"owner": self.schema, "tbl": table},
        )
        row = cur.fetchone()
        return row[0] if row else None

    def extract_table(self, table: str) -> TableInfo:
        info = TableInfo(
            schema=self.schema,
            name=table,
            comment=self.get_table_comment(table),
            row_count=self.get_row_count(table),
        )
        pk_cols = self.get_primary_keys(table)
        fk_map = self.get_foreign_keys(table)
        info.columns = self.get_columns(table)
        for col in info.columns:
            col.is_pk = col.name in pk_cols
            col.fk_ref = fk_map.get(col.name)
        info.indexes = self.get_indexes(table)
        return info


# ── 마크다운 생성 ────────────────────────────────────────────

def table_to_markdown(t: TableInfo) -> str:
    """단일 테이블 정보를 임베딩 최적화 마크다운으로 변환"""
    lines: list[str] = []

    # 헤더 + 테이블 설명
    lines.append(f"# {t.schema}.{t.name}")
    if t.comment:
        lines.append(f"\n{t.comment}")
    if t.row_count is not None:
        lines.append(f"\n약 {t.row_count:,}건의 데이터 보유.")

    # 컬럼 목록 (자연어 서술형 → 임베딩 품질 향상)
    lines.append("\n## 컬럼 목록\n")
    for col in t.columns:
        parts = [f"- **{col.name}** (`{col.data_type}`)"]
        tags: list[str] = []
        if col.is_pk:
            tags.append("PK")
        if not col.nullable:
            tags.append("NOT NULL")
        if col.fk_ref:
            tags.append(f"FK → {col.fk_ref}")
        if col.default:
            tags.append(f"기본값: {col.default}")
        if tags:
            parts.append(f"[{', '.join(tags)}]")
        if col.comment:
            parts.append(f"— {col.comment}")
        lines.append(" ".join(parts))

    # 인덱스
    if t.indexes:
        lines.append("\n## 인덱스\n")
        for idx in t.indexes:
            unique = "UNIQUE " if idx.is_unique else ""
            lines.append(f"- {unique}**{idx.name}**: ({', '.join(idx.columns)})")

    # 관계 요약 (임베딩에서 테이블 간 관계 파악에 도움)
    fk_cols = [col for col in t.columns if col.fk_ref]
    if fk_cols:
        lines.append("\n## 관계\n")
        for col in fk_cols:
            lines.append(f"- `{col.name}` → {col.fk_ref}")

    lines.append("")
    return "\n".join(lines)


def generate_summary(tables: list[TableInfo]) -> str:
    """전체 스키마 요약 마크다운 생성"""
    lines = [
        f"# 스키마 요약: {tables[0].schema}",
        f"\n총 {len(tables)}개 테이블\n",
    ]

    # 테이블 목록
    lines.append("## 테이블 목록\n")
    for t in tables:
        desc = f" — {t.comment}" if t.comment else ""
        cols = len(t.columns)
        lines.append(f"- **{t.name}** ({cols}개 컬럼){desc}")

    # 관계 맵
    rels = []
    for t in tables:
        for col in t.columns:
            if col.fk_ref:
                rels.append(f"- {t.name}.{col.name} → {col.fk_ref}")
    if rels:
        lines.append("\n## 테이블 간 관계\n")
        lines.extend(rels)

    lines.append("")
    return "\n".join(lines)


# ── 메인 ────────────────────────────────────────────────────

def build_dsn(args) -> str:
    if args.dsn:
        return args.dsn
    return f"{args.host}:{args.port}/{args.service}"


def main():
    parser = argparse.ArgumentParser(
        description="Oracle DB 테이블 메타데이터를 LLM 임베딩용 마크다운으로 변환"
    )
    # 연결 정보
    parser.add_argument("--host", default="localhost", help="Oracle DB 호스트")
    parser.add_argument("--port", type=int, default=1521, help="Oracle DB 포트")
    parser.add_argument("--service", default="ORCL", help="서비스명 (SID)")
    parser.add_argument("--dsn", help="직접 DSN 지정 (host/port/service 대신)")
    parser.add_argument("--user", required=True, help="DB 사용자")
    parser.add_argument("--password", required=True, help="DB 비밀번호")
    parser.add_argument("--schema", required=True, help="추출할 스키마명")

    # 필터링
    parser.add_argument("--tables", nargs="*", help="특정 테이블만 추출 (미지정 시 전체)")
    parser.add_argument("--exclude", nargs="*", default=[], help="제외할 테이블 (접두사 매칭)")

    # 출력
    parser.add_argument("--output", default="./output", help="출력 디렉토리")
    parser.add_argument("--single-file", action="store_true", help="모든 테이블을 하나의 파일로 출력")

    args = parser.parse_args()

    # Oracle 연결
    dsn = build_dsn(args)
    print(f"[*] Oracle 연결: {args.user}@{dsn}")
    try:
        conn = oracledb.connect(user=args.user, password=args.password, dsn=dsn)
    except oracledb.Error as e:
        print(f"[ERROR] 연결 실패: {e}", file=sys.stderr)
        sys.exit(1)

    extractor = OracleMetadataExtractor(conn, args.schema)

    # 테이블 목록
    if args.tables:
        table_names = [t.upper() for t in args.tables]
    else:
        table_names = extractor.get_tables()

    # 제외 필터
    if args.exclude:
        exclude_prefixes = [e.upper() for e in args.exclude]
        table_names = [
            t for t in table_names
            if not any(t.startswith(p) for p in exclude_prefixes)
        ]

    print(f"[*] 스키마: {args.schema.upper()}, 대상 테이블: {len(table_names)}개")

    # 메타데이터 추출
    tables: list[TableInfo] = []
    for i, tbl in enumerate(table_names, 1):
        print(f"  [{i}/{len(table_names)}] {tbl} ...", end=" ")
        info = extractor.extract_table(tbl)
        tables.append(info)
        print(f"{len(info.columns)}개 컬럼")

    conn.close()

    if not tables:
        print("[!] 추출된 테이블이 없습니다.")
        sys.exit(0)

    # 출력 디렉토리 생성
    os.makedirs(args.output, exist_ok=True)

    if args.single_file:
        # 단일 파일 모드
        all_md = generate_summary(tables) + "\n---\n\n"
        all_md += "\n---\n\n".join(table_to_markdown(t) for t in tables)
        out_path = os.path.join(args.output, f"{args.schema.upper()}_all_tables.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(all_md)
        print(f"\n[✓] 단일 파일 생성: {out_path}")
    else:
        # 테이블별 개별 파일
        for t in tables:
            md = table_to_markdown(t)
            out_path = os.path.join(args.output, f"{t.name}.md")
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(md)

        # 전체 요약 파일
        summary_path = os.path.join(args.output, "_all_tables.md")
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write(generate_summary(tables))

        print(f"\n[✓] {len(tables)}개 파일 + 요약 생성 → {args.output}/")


if __name__ == "__main__":
    main()
