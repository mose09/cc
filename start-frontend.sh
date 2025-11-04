#!/bin/bash

echo "=========================================="
echo "🎨 NLQ Frontend 시작"
echo "=========================================="

cd frontend

# node_modules 확인
if [ ! -d "node_modules" ]; then
    echo "📦 npm 패키지 설치 중..."
    npm install
else
    echo "✅ 패키지 이미 설치됨"
fi

echo ""
echo "✨ Frontend 서버 시작: http://localhost:5173"
echo "🛑 종료하려면 Ctrl+C를 누르세요"
echo ""

# 개발 서버 실행
npm run dev

