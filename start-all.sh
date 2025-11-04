#!/bin/bash

echo "=========================================="
echo "🚀 NLQ 전체 서비스 시작"
echo "=========================================="

# 로그 디렉토리 생성
mkdir -p logs

# 이미 실행 중인 프로세스 확인 및 종료
echo "🔍 기존 프로세스 확인 중..."

# 기존 백엔드 프로세스 종료
BACKEND_PID=$(lsof -ti:8000)
if [ ! -z "$BACKEND_PID" ]; then
    echo "⚠️  포트 8000에서 실행 중인 프로세스 종료: PID $BACKEND_PID"
    kill -9 $BACKEND_PID 2>/dev/null
fi

# 기존 프론트엔드 프로세스 종료
FRONTEND_PID=$(lsof -ti:5173)
if [ ! -z "$FRONTEND_PID" ]; then
    echo "⚠️  포트 5173에서 실행 중인 프로세스 종료: PID $FRONTEND_PID"
    kill -9 $FRONTEND_PID 2>/dev/null
fi

sleep 1

# 백엔드 시작 (백그라운드)
echo ""
echo "🚀 Backend 시작 중..."
cd backend

if [ ! -d ".venv" ]; then
    echo "📦 가상환경 생성 중..."
    python3 -m venv .venv
fi

source .venv/bin/activate

if [ ! -f ".venv/installed" ]; then
    echo "📥 패키지 설치 중..."
    pip install -r requirements.txt
    touch .venv/installed
fi

if [ ! -f ".env" ]; then
    echo "⚠️  .env 파일이 없습니다. .env.example을 복사합니다."
    cp .env.example .env
fi

mkdir -p uploads

nohup uvicorn app.main:app --reload --port 8000 > ../logs/backend.log 2>&1 &
BACKEND_PID=$!
echo "✅ Backend 시작됨 (PID: $BACKEND_PID) - 로그: logs/backend.log"

cd ..

# 프론트엔드 시작 (백그라운드)
echo ""
echo "🎨 Frontend 시작 중..."
cd frontend

if [ ! -d "node_modules" ]; then
    echo "📦 npm 패키지 설치 중..."
    npm install
fi

nohup npm run dev > ../logs/frontend.log 2>&1 &
FRONTEND_PID=$!
echo "✅ Frontend 시작됨 (PID: $FRONTEND_PID) - 로그: logs/frontend.log"

cd ..

# 서비스 시작 대기
echo ""
echo "⏳ 서비스 시작 대기 중..."
sleep 3

# 상태 확인
echo ""
echo "=========================================="
echo "✨ 서비스 시작 완료!"
echo "=========================================="
echo "📡 Backend:  http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo "🎨 Frontend: http://localhost:5173"
echo ""
echo "📋 로그 확인:"
echo "   Backend:  tail -f logs/backend.log"
echo "   Frontend: tail -f logs/frontend.log"
echo ""
echo "🛑 서비스 종료: ./stop-all.sh"
echo "=========================================="

