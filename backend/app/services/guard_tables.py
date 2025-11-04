import json
import os
from typing import Dict, List, Set

from pydantic import BaseModel


class GuardTableConfig(BaseModel):
    source_id: str
    tables: List[str]


class GuardTableRegistry:
    """가드 허용 테이블 관리"""

    def __init__(self, persist_file: str = ".guard_tables.json"):
        self._persist_file = persist_file
        # tenant -> source_id -> Set[table_name]
        self._guard_tables: Dict[str, Dict[str, Set[str]]] = {}
        self._load()

    def _load(self):
        """디스크에서 가드 테이블 로드"""
        if os.path.exists(self._persist_file):
            try:
                with open(self._persist_file, "r") as f:
                    data = json.load(f)
                    for tenant, sources in data.items():
                        self._guard_tables[tenant] = {
                            sid: set(tables) for sid, tables in sources.items()
                        }
                print(
                    f"Loaded guard tables for {len(self._guard_tables)} tenants from {self._persist_file}"
                )
            except Exception as e:
                print(f"Error loading guard tables: {e}")

    def _save(self):
        """디스크에 가드 테이블 저장"""
        try:
            data = {
                tenant: {sid: list(tables) for sid, tables in sources.items()}
                for tenant, sources in self._guard_tables.items()
            }
            with open(self._persist_file, "w") as f:
                json.dump(data, f, indent=2)
            print(f"Saved guard tables to {self._persist_file}")
        except Exception as e:
            print(f"Error saving guard tables: {e}")

    def add_tables(self, tenant: str, source_id: str, tables: List[str]):
        """테이블 추가"""
        if tenant not in self._guard_tables:
            self._guard_tables[tenant] = {}
        if source_id not in self._guard_tables[tenant]:
            self._guard_tables[tenant][source_id] = set()

        self._guard_tables[tenant][source_id].update(tables)
        self._save()
        print(
            f"Added {len(tables)} tables to guard for tenant={tenant}, source_id={source_id}"
        )

    def remove_tables(self, tenant: str, source_id: str, tables: List[str]):
        """특정 테이블 제거"""
        if tenant in self._guard_tables and source_id in self._guard_tables[tenant]:
            self._guard_tables[tenant][source_id].difference_update(tables)
            self._save()

    def delete_source(self, tenant: str, source_id: str):
        """소스 삭제 시 모든 가드 테이블 제거"""
        if tenant in self._guard_tables and source_id in self._guard_tables[tenant]:
            del self._guard_tables[tenant][source_id]
            self._save()
            print(
                f"Deleted all guard tables for tenant={tenant}, source_id={source_id}"
            )

    def get_tables(self, tenant: str, source_id: str) -> List[str]:
        """특정 소스의 허용 테이블 조회"""
        if tenant in self._guard_tables and source_id in self._guard_tables[tenant]:
            return sorted(list(self._guard_tables[tenant][source_id]))
        return []

    def get_all_tables(self, tenant: str) -> Dict[str, List[str]]:
        """테넌트의 모든 가드 테이블 조회"""
        if tenant in self._guard_tables:
            return {
                sid: sorted(list(tables))
                for sid, tables in self._guard_tables[tenant].items()
            }
        return {}

    def list_by_source(self, tenant: str, source_id: str) -> List[str]:
        """소스별 테이블 목록 (별칭)"""
        return self.get_tables(tenant, source_id)
