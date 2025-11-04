"""
MCP (Model Context Protocol) 클라이언트 서비스
PostgreSQL MCP 서버와 통신하여 스키마 조회 및 쿼리 실행
"""
import asyncio
import json
import logging
import os
from typing import Any, Dict, List, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger(__name__)


class MCPClient:
    """
    MCP 프로토콜을 통해 PostgreSQL에 접근하는 클라이언트
    """

    def __init__(self, source_id: str, conn_string: str):
        """
        Args:
            source_id: 소스 식별자
            conn_string: PostgreSQL 연결 문자열
        """
        self.source_id = source_id
        self.conn_string = conn_string
        self.session: Optional[ClientSession] = None
        self._context = None

    async def connect(self):
        """MCP 서버에 연결"""
        if self.session:
            return  # Already connected

        # MCP 서버 경로 (환경 변수 또는 npx 사용)
        mcp_server_cmd = os.environ.get(
            "MCP_POSTGRES_SERVER_CMD", "npx"
        )
        mcp_server_args = os.environ.get(
            "MCP_POSTGRES_SERVER_ARGS",
            "-y,@modelcontextprotocol/server-postgres"
        ).split(",")

        # PostgreSQL 연결 문자열을 인자로 추가
        mcp_server_args.append(self.conn_string)

        logger.info(f"Connecting to MCP server: {mcp_server_cmd} {' '.join(mcp_server_args)}")

        try:
            # stdio 전송을 통한 MCP 서버 연결
            server_params = StdioServerParameters(
                command=mcp_server_cmd,
                args=mcp_server_args,
                env=None
            )

            # Context manager를 사용하여 연결
            self._context = stdio_client(server_params)
            read, write = await self._context.__aenter__()

            self.session = ClientSession(read, write)
            await self.session.__aenter__()

            # 서버 초기화
            await self.session.initialize()

            logger.info(f"Successfully connected to MCP server for source: {self.source_id}")

        except Exception as e:
            logger.error(f"Failed to connect to MCP server: {e}")
            raise

    async def disconnect(self):
        """MCP 서버 연결 종료"""
        if self.session:
            try:
                await self.session.__aexit__(None, None, None)
                if self._context:
                    await self._context.__aexit__(None, None, None)
                self.session = None
                self._context = None
                logger.info(f"Disconnected from MCP server for source: {self.source_id}")
            except Exception as e:
                logger.error(f"Error disconnecting from MCP server: {e}")

    async def get_schema(self) -> Dict[str, Any]:
        """
        데이터베이스 스키마 조회

        PostgreSQL MCP 서버의 'list_tables' 도구를 사용하여 스키마 정보를 가져옵니다.

        Returns:
            Dict containing:
            - tables: List[Dict] with table metadata
            - foreign_keys: List[Dict] with FK relationships
        """
        if not self.session:
            await self.connect()

        try:
            tables = []
            foreign_keys = []

            # 1. list_tables 도구로 테이블 목록 가져오기
            logger.info("Calling list_tables tool...")
            list_result = await self.session.call_tool("list_tables", arguments={})

            if list_result.content:
                # 결과 파싱
                result_text = list_result.content[0].text if list_result.content else "[]"
                table_list = json.loads(result_text)

                # table_list가 리스트인지 확인
                if not isinstance(table_list, list):
                    logger.error(f"Unexpected table_list type: {type(table_list)}")
                    table_list = []

                logger.info(f"Found {len(table_list)} tables")

                # 2. 각 테이블의 상세 스키마 가져오기
                for table_item in table_list:
                    # table_item이 문자열인지 딕셔너리인지 확인
                    if isinstance(table_item, str):
                        table_name = table_item
                        table_description = ""
                    elif isinstance(table_item, dict):
                        table_name = table_item.get("table_name") or table_item.get("name") or table_item.get("tablename")
                        table_description = table_item.get("description", "")
                    else:
                        logger.warning(f"Unexpected table_item type: {type(table_item)}")
                        continue

                    if not table_name:
                        logger.warning(f"Skipping table with no name: {table_item}")
                        continue

                    logger.info(f"Getting schema for table: {table_name}")

                    try:
                        # describe_table 도구 호출
                        describe_result = await self.session.call_tool(
                            "describe_table",
                            arguments={"table_name": table_name}
                        )

                        if describe_result.content:
                            table_schema_text = describe_result.content[0].text
                            table_schema = json.loads(table_schema_text)

                            # 테이블 정보 구성
                            table_data = {
                                "table_name": table_name,
                                "columns": [],
                                "comment": table_description
                            }

                            # 컬럼 정보 추출
                            columns = table_schema.get("columns", [])
                            for col in columns:
                                table_data["columns"].append({
                                    "column_name": col.get("name") or col.get("column_name"),
                                    "data_type": col.get("type") or col.get("data_type"),
                                    "is_nullable": col.get("nullable", True),
                                    "comment": col.get("comment", "")
                                })

                            tables.append(table_data)

                            # 외래 키 정보 추출 (있는 경우)
                            fks = table_schema.get("foreign_keys", [])
                            for fk in fks:
                                foreign_keys.append({
                                    "table": table_name,
                                    "constrained_columns": fk.get("columns", []),
                                    "referred_table": fk.get("referenced_table"),
                                    "referred_columns": fk.get("referenced_columns", [])
                                })
                    except Exception as e:
                        logger.error(f"Failed to get schema for table {table_name}: {e}", exc_info=True)
                        continue

            logger.info(f"Retrieved schema with {len(tables)} tables and {len(foreign_keys)} FKs")

            return {
                "tables": tables,
                "foreign_keys": foreign_keys
            }

        except Exception as e:
            logger.error(f"Failed to get schema: {e}", exc_info=True)
            raise

    async def execute_query(self, sql: str) -> Dict[str, Any]:
        """
        SQL 쿼리 실행

        Args:
            sql: 실행할 SQL 쿼리

        Returns:
            Dict containing:
            - columns: List[str] - 컬럼명
            - rows: List[Dict] - 결과 행
            - row_count: int - 행 개수
        """
        if not self.session:
            await self.connect()

        try:
            # MCP 도구를 통해 쿼리 실행
            tools = await self.session.list_tools()

            # 'query' 도구 찾기
            query_tool = None
            for tool in tools.tools:
                if tool.name == "query":
                    query_tool = tool
                    break

            if not query_tool:
                raise ValueError("MCP server does not provide 'query' tool")

            # 쿼리 실행
            logger.info(f"Executing query via MCP: {sql[:100]}...")
            result = await self.session.call_tool(
                "query",
                arguments={"sql": sql}
            )

            # 결과 파싱
            if result.content:
                result_text = result.content[0].text
                result_data = json.loads(result_text)

                # MCP 응답 형식 디버깅
                logger.info(f"MCP query response type: {type(result_data)}")
                logger.info(f"MCP query response: {result_text[:500]}")

                # result_data가 리스트인 경우 (PostgreSQL MCP 서버의 실제 형식)
                if isinstance(result_data, list):
                    # 컬럼명 추출 (첫 번째 행의 키들)
                    columns = list(result_data[0].keys()) if result_data else []
                    rows = result_data

                    logger.info(f"Query executed successfully, returned {len(rows)} rows")

                    return {
                        "columns": columns,
                        "rows": rows,
                        "row_count": len(rows)
                    }
                # result_data가 딕셔너리인 경우
                elif isinstance(result_data, dict):
                    logger.info(f"Query executed successfully, returned {len(result_data.get('rows', []))} rows")

                    return {
                        "columns": result_data.get("columns", []),
                        "rows": result_data.get("rows", []),
                        "row_count": len(result_data.get("rows", []))
                    }
                else:
                    logger.error(f"Unexpected MCP response format: {type(result_data)}")
                    return {
                        "columns": [],
                        "rows": [],
                        "row_count": 0
                    }
            else:
                return {
                    "columns": [],
                    "rows": [],
                    "row_count": 0
                }

        except Exception as e:
            logger.error(f"Failed to execute query: {e}")
            raise

    async def execute_explain(self, sql: str) -> str:
        """
        EXPLAIN 쿼리 실행

        Args:
            sql: EXPLAIN할 SQL 쿼리

        Returns:
            str: EXPLAIN 결과 텍스트
        """
        explain_sql = f"EXPLAIN {sql}"
        result = await self.execute_query(explain_sql)

        # EXPLAIN 결과를 텍스트로 변환
        explain_lines = []
        for row in result["rows"]:
            # PostgreSQL EXPLAIN은 일반적으로 단일 컬럼 반환
            explain_lines.append(str(list(row.values())[0]))

        return "\n".join(explain_lines)

    async def get_table_info(self, table_name: str) -> Dict[str, Any]:
        """
        특정 테이블의 상세 정보 조회

        Args:
            table_name: 테이블명

        Returns:
            Dict with table columns, types, and metadata
        """
        if not self.session:
            await self.connect()

        try:
            # information_schema를 통해 테이블 정보 조회
            sql = f"""
            SELECT
                column_name,
                data_type,
                is_nullable,
                column_default
            FROM information_schema.columns
            WHERE table_name = '{table_name}'
            ORDER BY ordinal_position
            """

            result = await self.execute_query(sql)

            return {
                "table_name": table_name,
                "columns": result["rows"]
            }

        except Exception as e:
            logger.error(f"Failed to get table info for {table_name}: {e}")
            raise


class MCPClientPool:
    """
    MCP 클라이언트 풀 - 여러 소스에 대한 연결 관리
    """

    def __init__(self):
        self.clients: Dict[str, MCPClient] = {}

    async def get_client(self, source_id: str, conn_string: str) -> MCPClient:
        """
        소스에 대한 MCP 클라이언트 가져오기 (없으면 생성)

        Args:
            source_id: 소스 식별자
            conn_string: PostgreSQL 연결 문자열

        Returns:
            MCPClient 인스턴스
        """
        if source_id not in self.clients:
            client = MCPClient(source_id, conn_string)
            await client.connect()
            self.clients[source_id] = client
            logger.info(f"Created new MCP client for source: {source_id}")

        return self.clients[source_id]

    async def close_all(self):
        """모든 MCP 클라이언트 연결 종료"""
        for source_id, client in self.clients.items():
            try:
                await client.disconnect()
            except Exception as e:
                logger.error(f"Error closing client for {source_id}: {e}")

        self.clients.clear()
        logger.info("Closed all MCP client connections")

    async def close_client(self, source_id: str):
        """특정 소스의 MCP 클라이언트 연결 종료"""
        if source_id in self.clients:
            try:
                await self.clients[source_id].disconnect()
                del self.clients[source_id]
                logger.info(f"Closed MCP client for source: {source_id}")
            except Exception as e:
                logger.error(f"Error closing client for {source_id}: {e}")
