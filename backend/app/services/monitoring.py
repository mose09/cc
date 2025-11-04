"""
모니터링 서비스: 시스템 리소스, API 통계, 로그 읽기 기능 제공
"""
import logging
import os
import re
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import psutil

logger = logging.getLogger(__name__)


class MonitoringService:
    """백엔드 모니터링 서비스"""

    def __init__(self):
        self.log_file = Path("logs/backend.log")

    def get_system_resources(self) -> Dict:
        """시스템 리소스 사용률 조회"""
        try:
            # CPU 사용률 (1초 간격으로 측정)
            cpu_percent = psutil.cpu_percent(interval=0.5)
            
            # 메모리 사용률
            memory = psutil.virtual_memory()
            memory_used_gb = memory.used / (1024**3)
            memory_total_gb = memory.total / (1024**3)
            # percent를 used/total로 직접 계산하여 표시 값과 일치시킴
            memory_percent = (memory.used / memory.total) * 100
            
            # 디스크 사용률 (현재 작업 디렉토리)
            disk = psutil.disk_usage(os.getcwd())
            disk_percent = disk.percent
            disk_used_gb = disk.used / (1024**3)
            disk_total_gb = disk.total / (1024**3)
            
            return {
                "cpu": {
                    "percent": round(cpu_percent, 1),
                    "cores": psutil.cpu_count()
                },
                "memory": {
                    "percent": round(memory_percent, 1),
                    "used_gb": round(memory_used_gb, 2),
                    "total_gb": round(memory_total_gb, 2)
                },
                "disk": {
                    "percent": round(disk_percent, 1),
                    "used_gb": round(disk_used_gb, 2),
                    "total_gb": round(disk_total_gb, 2)
                }
            }
        except Exception as e:
            logger.error(f"Failed to get system resources: {e}")
            return {
                "cpu": {"percent": 0, "cores": 0},
                "memory": {"percent": 0, "used_gb": 0, "total_gb": 0},
                "disk": {"percent": 0, "used_gb": 0, "total_gb": 0}
            }

    def get_api_statistics(self, query_logs: List[Dict]) -> Dict:
        """API 호출 통계 계산"""
        try:
            now = datetime.now()
            one_hour_ago = now - timedelta(hours=1)
            twenty_four_hours_ago = now - timedelta(hours=24)
            
            # 최근 1시간 통계
            recent_1h = [
                log for log in query_logs
                if datetime.fromisoformat(log["timestamp"]) > one_hour_ago
            ]
            
            # 최근 24시간 통계
            recent_24h = [
                log for log in query_logs
                if datetime.fromisoformat(log["timestamp"]) > twenty_four_hours_ago
            ]
            
            def calculate_stats(logs):
                if not logs:
                    return {
                        "total_requests": 0,
                        "success_count": 0,
                        "error_count": 0,
                        "success_rate": 0.0,
                        "avg_response_time_ms": 0.0
                    }
                
                success_count = sum(1 for log in logs if log.get("success", False))
                error_count = len(logs) - success_count
                success_rate = (success_count / len(logs)) * 100 if logs else 0
                
                # 응답 시간 계산 (execution_time_ms가 있는 경우)
                response_times = [
                    log.get("execution_time_ms", 0) for log in logs
                    if "execution_time_ms" in log
                ]
                avg_response_time = sum(response_times) / len(response_times) if response_times else 0
                
                return {
                    "total_requests": len(logs),
                    "success_count": success_count,
                    "error_count": error_count,
                    "success_rate": round(success_rate, 1),
                    "avg_response_time_ms": round(avg_response_time, 2)
                }
            
            return {
                "last_1h": calculate_stats(recent_1h),
                "last_24h": calculate_stats(recent_24h),
                "total": calculate_stats(query_logs)
            }
        except Exception as e:
            logger.error(f"Failed to calculate API statistics: {e}")
            return {
                "last_1h": {"total_requests": 0, "success_count": 0, "error_count": 0, "success_rate": 0.0, "avg_response_time_ms": 0.0},
                "last_24h": {"total_requests": 0, "success_count": 0, "error_count": 0, "success_rate": 0.0, "avg_response_time_ms": 0.0},
                "total": {"total_requests": 0, "success_count": 0, "error_count": 0, "success_rate": 0.0, "avg_response_time_ms": 0.0}
            }

    def get_database_status(self) -> Dict:
        """데이터베이스/벡터스토어 연결 상태 확인"""
        status = {
            "vector_store": {"status": "unknown", "message": ""},
            "postgresql": {"status": "unknown", "message": ""}
        }
        
        try:
            # ChromaDB 상태 확인
            chroma_path = Path(".chroma")
            if chroma_path.exists():
                status["vector_store"]["status"] = "connected"
                status["vector_store"]["message"] = "ChromaDB initialized"
            else:
                status["vector_store"]["status"] = "disconnected"
                status["vector_store"]["message"] = "ChromaDB directory not found"
        except Exception as e:
            status["vector_store"]["status"] = "error"
            status["vector_store"]["message"] = str(e)
        
        try:
            # PostgreSQL 상태는 환경 변수 확인으로 추정
            use_mcp = os.getenv("USE_MCP", "false").lower() == "true"
            if use_mcp:
                status["postgresql"]["status"] = "connected"
                status["postgresql"]["message"] = "MCP enabled"
            else:
                status["postgresql"]["status"] = "not_configured"
                status["postgresql"]["message"] = "MCP not enabled"
        except Exception as e:
            status["postgresql"]["status"] = "error"
            status["postgresql"]["message"] = str(e)
        
        return status

    def read_logs(
        self,
        limit: int = 100,
        level: Optional[str] = None,
        search: Optional[str] = None
    ) -> List[Dict]:
        """로그 파일 읽기 및 필터링"""
        try:
            if not self.log_file.exists():
                return []
            
            # 로그 파일을 역순으로 읽기 (최신 로그가 먼저)
            with open(self.log_file, 'r', encoding='utf-8') as f:
                lines = deque(f, maxlen=limit * 10)  # 충분한 양을 읽어서 필터링
            
            # 로그 파싱
            log_pattern = re.compile(
                r'^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2},\d{3})\s+-\s+(\S+)\s+-\s+(\w+)\s+-\s+(.+)$'
            )
            
            parsed_logs = []
            for line in reversed(lines):  # 최신 로그가 먼저 오도록
                line = line.strip()
                if not line:
                    continue
                
                match = log_pattern.match(line)
                if match:
                    timestamp, module, log_level, message = match.groups()
                    
                    # 레벨 필터링
                    if level and level != "ALL" and log_level != level:
                        continue
                    
                    # 검색어 필터링
                    if search and search.lower() not in message.lower():
                        continue
                    
                    parsed_logs.append({
                        "timestamp": timestamp,
                        "module": module,
                        "level": log_level,
                        "message": message
                    })
                    
                    if len(parsed_logs) >= limit:
                        break
                else:
                    # 멀티라인 로그인 경우 마지막 로그에 추가
                    if parsed_logs:
                        parsed_logs[-1]["message"] += "\n" + line
            
            return parsed_logs
        except Exception as e:
            logger.error(f"Failed to read logs: {e}")
            return []


# LLM 호출 통계 전역 저장소
class LLMStats:
    """LLM 호출 통계"""
    
    def __init__(self):
        self.total_calls = 0
        self.total_tokens = 0
        self.total_cost_usd = 0.0
        self.last_reset = datetime.now()
    
    def record_call(self, tokens: int, cost: float = 0.0):
        """LLM 호출 기록"""
        self.total_calls += 1
        self.total_tokens += tokens
        self.total_cost_usd += cost
    
    def get_stats(self) -> Dict:
        """통계 조회"""
        return {
            "total_calls": self.total_calls,
            "total_tokens": self.total_tokens,
            "total_cost_usd": round(self.total_cost_usd, 4),
            "avg_tokens_per_call": round(self.total_tokens / self.total_calls, 2) if self.total_calls > 0 else 0,
            "last_reset": self.last_reset.isoformat()
        }
    
    def reset(self):
        """통계 초기화"""
        self.total_calls = 0
        self.total_tokens = 0
        self.total_cost_usd = 0.0
        self.last_reset = datetime.now()


# 전역 LLM 통계 인스턴스
llm_stats = LLMStats()

