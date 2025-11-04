#!/bin/bash

echo "=========================================="
echo "🛑 NLQ 서비스 종료"
echo "=========================================="

# 백엔드 종료 (포트 8000)
BACKEND_PID=$(lsof -ti:8000)
if [ ! -z "$BACKEND_PID" ]; then
    echo "🛑 Backend 종료 중 (PID: $BACKEND_PID)..."
    kill -9 $BACKEND_PID 2>/dev/null
    echo "✅ Backend 종료됨"
else
    echo "ℹ️  Backend가 실행 중이지 않습니다"
fi

# 프론트엔드 종료 (포트 5173)
FRONTEND_PID=$(lsof -ti:5173)
if [ ! -z "$FRONTEND_PID" ]; then
    echo "🛑 Frontend 종료 중 (PID: $FRONTEND_PID)..."
    kill -9 $FRONTEND_PID 2>/dev/null
    echo "✅ Frontend 종료됨"
else
    echo "ℹ️  Frontend가 실행 중이지 않습니다"
fi

# uvicorn 프로세스도 정리
pkill -f "uvicorn app.main:app" 2>/dev/null
pkill -f "vite" 2>/dev/null

echo ""
echo "✅ 모든 서비스 종료 완료"
echo "=========================================="

