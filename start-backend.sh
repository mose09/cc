#!/bin/bash

echo "=========================================="
echo "🚀 NLQ Backend 시작"
echo "=========================================="

cd backend

# 가상환경 확인 및 생성
if [ ! -d ".venv" ]; then
    echo "📦 가상환경 생성 중..."
    python3 -m venv .venv
fi

# 가상환경 활성화
echo "🔧 가상환경 활성화 중..."
source .venv/bin/activate

# 패키지 설치 확인
if [ ! -f ".venv/installed" ]; then
    echo "📥 패키지 설치 중..."
    pip install -r requirements.txt
    touch .venv/installed
else
    echo "✅ 패키지 이미 설치됨"
fi

# .env 파일 확인
if [ ! -f ".env" ]; then
    echo "⚠️  .env 파일이 없습니다. .env.example을 복사합니다."
    cp .env.example .env
    echo "⚠️  .env 파일을 수정한 후 다시 실행하세요."
    exit 1
fi

# uploads 디렉토리 생성
mkdir -p uploads

echo ""
echo "✨ Backend 서버 시작: http://localhost:8000"
echo "📚 API Docs: http://localhost:8000/docs"
echo "🛑 종료하려면 Ctrl+C를 누르세요"
echo ""

# 패키지 재설치
pip install -r requirements.txt

# psycopg2 확인 및 설치
if ! pip show psycopg2-binary > /dev/null; then
    echo "📦 psycopg2-binary 설치 중..."
    pip install psycopg2-binary
fi

# 서버 실행
python -m uvicorn app.main:app --reload --port 8000

