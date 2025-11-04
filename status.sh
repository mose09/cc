#!/bin/bash

echo "=========================================="
echo "📊 NLQ 서비스 상태"
echo "=========================================="

# 백엔드 상태
BACKEND_PID=$(lsof -ti:8000)
if [ ! -z "$BACKEND_PID" ]; then
    echo "✅ Backend:  실행 중 (PID: $BACKEND_PID)"
    echo "   URL: http://localhost:8000"
else
    echo "❌ Backend:  실행 중이지 않음"
fi

# 프론트엔드 상태
FRONTEND_PID=$(lsof -ti:5173)
if [ ! -z "$FRONTEND_PID" ]; then
    echo "✅ Frontend: 실행 중 (PID: $FRONTEND_PID)"
    echo "   URL: http://localhost:5173"
else
    echo "❌ Frontend: 실행 중이지 않음"
fi

echo "=========================================="

# 로그 파일 확인
if [ -f "logs/backend.log" ]; then
    echo ""
    echo "📋 Backend 최근 로그:"
    tail -n 5 logs/backend.log
fi

if [ -f "logs/frontend.log" ]; then
    echo ""
    echo "📋 Frontend 최근 로그:"
    tail -n 5 logs/frontend.log
fi

