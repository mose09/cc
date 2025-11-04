#!/bin/bash

# MCP PostgreSQL 서버 설정 스크립트

echo "=== MCP PostgreSQL 서버 설정 ==="
echo ""

# Node.js 및 npm 확인
if ! command -v node &> /dev/null; then
    echo "❌ Node.js가 설치되어 있지 않습니다."
    echo "Node.js를 먼저 설치해주세요: https://nodejs.org/"
    exit 1
fi

if ! command -v npm &> /dev/null; then
    echo "❌ npm이 설치되어 있지 않습니다."
    exit 1
fi

echo "✓ Node.js $(node --version) 감지됨"
echo "✓ npm $(npm --version) 감지됨"
echo ""

# npx 확인
if ! command -v npx &> /dev/null; then
    echo "❌ npx가 설치되어 있지 않습니다."
    echo "npm을 업데이트해주세요: npm install -g npm"
    exit 1
fi

echo "✓ npx 감지됨"
echo ""

# MCP PostgreSQL 서버 패키지 정보 확인
echo "📦 MCP PostgreSQL 서버 패키지 정보 확인 중..."
npm view @modelcontextprotocol/server-postgres version 2>/dev/null

if [ $? -eq 0 ]; then
    echo "✓ @modelcontextprotocol/server-postgres 패키지 사용 가능"
else
    echo "⚠️  패키지 정보를 가져올 수 없습니다. npm 레지스트리 연결을 확인하세요."
fi

echo ""
echo "=== 설정 완료 ==="
echo ""
echo "MCP를 사용하려면 다음 단계를 따르세요:"
echo ""
echo "1. backend/.env 파일에서 다음 설정을 추가:"
echo "   USE_MCP=true"
echo ""
echo "2. 데이터베이스 소스를 생성할 때 올바른 PostgreSQL 연결 문자열 제공"
echo "   형식: postgresql://username:password@hostname:port/database"
echo ""
echo "3. 백엔드 실행:"
echo "   cd backend"
echo "   uvicorn app.main:app --reload --port 8000"
echo ""
echo "MCP 서버는 백엔드가 데이터베이스에 접근할 때 자동으로 시작됩니다."
echo ""
