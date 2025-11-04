import re
from typing import Dict, List, Optional, Set, Tuple

FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER|GRANT|REVOKE|CREATE|CALL|COPY)\b",
    re.I,
)
MULTI_STMT = re.compile(r";\s*\S", re.S)  # anything after a semicolon


def extract_tables_from_context(ctx: str) -> List[str]:
    """Extract table names from RAG context."""
    # context contains lines like: "TABLE t_po_po_m" or "FILE foo.csv as table source_name"
    tables = set()
    for line in ctx.splitlines():
        line = line.strip()
        if line.upper().startswith("TABLE "):
            parts = line.split()
            if len(parts) >= 2:
                tables.add(parts[1])
        elif " as table " in line.lower():
            # FILE ... as table source
            t = line.lower().split(" as table ")[-1].strip()
            if t:
                tables.add(t)
    return list(tables)


def extract_select_columns(sql: str) -> List[Tuple[str, str]]:
    """
    Extract (table, column) pairs from SELECT clause.
    Returns list of tuples: [("table_name", "column_name"), ...]
    Handles: SELECT a, b.c, table.*, *
    """
    # Find SELECT clause (between SELECT and FROM)
    select_match = re.search(r"\bSELECT\s+(.*?)\s+FROM\b", sql, re.I | re.S)
    if not select_match:
        return []

    select_clause = select_match.group(1)
    columns = []

    # Split by comma (but not inside parentheses)
    # Simple approach: split and handle basic cases
    parts = select_clause.split(",")

    for part in parts:
        part = part.strip()
        # Remove aliases (AS name or just name at the end)
        part = re.sub(r"\s+AS\s+\w+", "", part, flags=re.I)
        # Remove trailing alias without AS
        tokens = part.split()
        if len(tokens) > 1 and not any(
            op in part.lower() for op in ["(", ")", "case", "when"]
        ):
            part = tokens[0]

        # Check for table.column or table.*
        if "." in part:
            table_col = part.split(".", 1)
            if len(table_col) == 2:
                table = table_col[0].strip().strip('"')
                col = table_col[1].strip().strip('"')
                columns.append((table, col))
        elif part.strip() == "*":
            # SELECT * - will be validated separately
            columns.append(("*", "*"))
        else:
            # Plain column name (no table prefix)
            col = part.strip().strip('"')
            if col and not any(
                func in col.lower() for func in ["count", "sum", "avg", "max", "min"]
            ):
                columns.append(("", col))

    return columns


def validate_columns_against_schema(
    select_columns: List[Tuple[str, str]],
    used_tables: Set[str],
    allowed_schema: Dict[str, List[str]],
) -> None:
    """
    Validate that SELECT columns exist in allowed_schema.

    Args:
        select_columns: List of (table, column) tuples from SELECT clause
        used_tables: Set of tables used in FROM/JOIN
        allowed_schema: {"table_name": ["col1", "col2", ...]}

    Raises:
        ValueError: If column is not in allowed schema
    """
    # Normalize allowed_schema keys to lowercase
    schema_lower = {
        k.lower(): [c.lower() for c in v] for k, v in allowed_schema.items()
    }

    for table, col in select_columns:
        table_lc = table.lower() if table else ""
        col_lc = col.lower()

        # Handle SELECT *
        if col == "*":
            if table == "*":
                # SELECT * (no table prefix)
                # All tables in FROM/JOIN must be in allowed_schema
                for t in used_tables:
                    if t.lower() not in schema_lower:
                        raise ValueError(
                            f"SELECT * not allowed: table '{t}' not in allowed schema"
                        )
            else:
                # SELECT table.* - table must be in allowed_schema
                if table_lc not in schema_lower:
                    raise ValueError(
                        f"SELECT {table}.* not allowed: table not in allowed schema"
                    )
            continue

        # Handle table.column
        if table_lc:
            if table_lc not in schema_lower:
                raise ValueError(
                    f"Column '{table}.{col}' references table not in allowed schema"
                )
            if col_lc not in schema_lower[table_lc]:
                raise ValueError(
                    f"Column '{table}.{col}' not in allowed schema. "
                    f"Allowed columns for {table}: {schema_lower[table_lc]}"
                )
        else:
            # Plain column name - check against all used tables
            found = False
            for t in used_tables:
                t_lc = t.lower()
                if t_lc in schema_lower and col_lc in schema_lower[t_lc]:
                    found = True
                    break

            if not found:
                raise ValueError(
                    f"Column '{col}' not found in any allowed table. "
                    f"Used tables: {list(used_tables)}"
                )


def enforce(
    sql: str,
    allowed_tables: List[str],
    default_limit: int = 1000,
    allowed_schema: Optional[Dict[str, List[str]]] = None,
) -> str:
    """
    Enforce SQL safety rules and schema constraints.

    Args:
        sql: SQL query to validate
        allowed_tables: List of allowed table names (legacy support)
        default_limit: Default LIMIT value if not present
        allowed_schema: Optional dict of {"table": ["col1", "col2"]} for column-level validation

    Returns:
        str: Validated and potentially modified SQL

    Raises:
        ValueError: If SQL violates any safety rules
    """
    s = sql.strip()
    # Remove trailing semicolon if present
    if s.endswith(";"):
        s = s[:-1].strip()

    # Debug: log the first 100 characters
    print(f"[SQL Guard] Checking SQL (first 100 chars): {s[:100]}")
    print(f"[SQL Guard] Allowed tables: {allowed_tables}")
    if allowed_schema:
        print(
            f"[SQL Guard] Schema whitelist enabled for tables: {list(allowed_schema.keys())}"
        )

    # Basic safety checks
    if not re.match(r"^(WITH|SELECT)\b", s, re.I):
        raise ValueError(f"Only SELECT/WITH is allowed. SQL starts with: '{s[:50]}...'")
    if FORBIDDEN.search(s):
        raise ValueError("DML/DDL keywords are forbidden")
    if MULTI_STMT.search(s):
        raise ValueError("Multiple statements not allowed")

    # Determine effective allowed tables
    # If allowed_schema is provided, it takes priority
    if allowed_schema:
        effective_allowed = set(t.lower() for t in allowed_schema.keys())
    else:
        effective_allowed = set(t.lower() for t in allowed_tables)

    # Extract all tables used in the SQL
    used_tables_raw = []
    used_tables_set = set()

    for m in re.finditer(r"\bFROM\s+([a-zA-Z0-9_\.\"]+)", s, re.I):
        tbl = m.group(1).replace('"', "")
        base = tbl.split(".")[-1].lower()
        used_tables_raw.append(base)
        used_tables_set.add(base)
        if effective_allowed and base not in effective_allowed:
            print(f"[SQL Guard] ❌ FROM table '{tbl}' not in allowed list")
            raise ValueError(
                f"Table not allowed: {tbl}. Allowed: {sorted(effective_allowed)}"
            )

    for m in re.finditer(r"\bJOIN\s+([a-zA-Z0-9_\.\"]+)", s, re.I):
        tbl = m.group(1).replace('"', "")
        base = tbl.split(".")[-1].lower()
        used_tables_raw.append(base)
        used_tables_set.add(base)
        if effective_allowed and base not in effective_allowed:
            print(f"[SQL Guard] ❌ JOIN table '{tbl}' not in allowed list")
            raise ValueError(
                f"Join not allowed: {tbl}. Allowed: {sorted(effective_allowed)}"
            )

    print(f"[SQL Guard] ✅ All tables OK: {used_tables_raw}")

    # Column-level validation if allowed_schema is provided
    if allowed_schema:
        try:
            select_columns = extract_select_columns(s)
            if select_columns:
                print(
                    f"[SQL Guard] Validating {len(select_columns)} columns against schema"
                )
                validate_columns_against_schema(
                    select_columns, used_tables_set, allowed_schema
                )
                print(f"[SQL Guard] ✅ All columns validated against schema")
        except ValueError as e:
            print(f"[SQL Guard] ❌ Column validation failed: {e}")
            raise

    # Ensure LIMIT
    if not re.search(r"\bLIMIT\s+\d+\b", s, re.I):
        s += f" LIMIT {default_limit}"

    return s
