#!/bin/bash

# MCP PostgreSQL 서버 테스트 스크립트

echo "=== MCP PostgreSQL 서버 테스트 ==="
echo ""

# 사용법 확인
if [ $# -lt 1 ]; then
    echo "사용법: $0 <postgresql-connection-string>"
    echo ""
    echo "예시:"
    echo "  $0 'postgresql://user:pass@localhost:5432/testdb'"
    echo ""
    exit 1
fi

CONN_STRING="$1"

echo "연결 문자열: $CONN_STRING"
echo ""
echo "MCP 서버 시작 테스트 중..."
echo "(Ctrl+C로 종료)"
echo ""

# MCP 서버 실행 (stdio 모드)
npx -y @modelcontextprotocol/server-postgres "$CONN_STRING"

# 종료 코드 확인
if [ $? -eq 0 ]; then
    echo ""
    echo "✓ MCP 서버가 정상적으로 종료되었습니다."
else
    echo ""
    echo "❌ MCP 서버 실행 중 오류가 발생했습니다."
    echo ""
    echo "다음 사항을 확인하세요:"
    echo "1. PostgreSQL 서버가 실행 중인지 확인"
    echo "2. 연결 문자열이 올바른지 확인"
    echo "3. 네트워크 연결 확인"
    echo "4. 방화벽 설정 확인"
fi
