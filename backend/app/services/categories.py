"""
카테고리별 테이블 스키마 관리 서비스

카테고리를 정의하고 각 카테고리에 속하는 테이블들을 매핑합니다.
사용자는 특정 카테고리를 선택하여 해당 카테고리의 테이블만 사용하여 질의할 수 있습니다.
"""

import json
import os
from typing import Dict, List, Optional

from pydantic import BaseModel


class CategoryConfig(BaseModel):
    """카테고리 설정"""

    name: str  # 카테고리 표시명 (예: "사용자 관리", "주문 관리")
    description: Optional[str] = None  # 카테고리 설명
    tables: List[str]  # 이 카테고리에 속하는 테이블 목록


class CategoryRegistry:
    """카테고리 레지스트리 - 테넌트별, 소스별 카테고리 관리"""

    def __init__(self, persist_file: str = ".categories.json"):
        # tenant -> source_id -> category_id -> CategoryConfig
        self._data: Dict[str, Dict[str, Dict[str, CategoryConfig]]] = {}
        self._persist_file = persist_file
        self._load()

    def _load(self):
        """디스크에서 카테고리 로드"""
        if os.path.exists(self._persist_file):
            try:
                with open(self._persist_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                    for tenant, sources in raw.items():
                        self._data[tenant] = {}
                        for source_id, categories in sources.items():
                            self._data[tenant][source_id] = {
                                cat_id: CategoryConfig(**cat_data)
                                for cat_id, cat_data in categories.items()
                            }
                total = sum(
                    len(cats)
                    for sources in self._data.values()
                    for cats in sources.values()
                )
                print(f"Loaded {total} categories from {self._persist_file}")
            except Exception as e:
                print(f"Error loading categories: {e}")

    def _save(self):
        """카테고리를 디스크에 저장"""
        try:
            raw = {
                tenant: {
                    source_id: {
                        cat_id: cat.model_dump() for cat_id, cat in categories.items()
                    }
                    for source_id, categories in sources.items()
                }
                for tenant, sources in self._data.items()
            }
            with open(self._persist_file, "w", encoding="utf-8") as f:
                json.dump(raw, f, indent=2, ensure_ascii=False)
            total = sum(
                len(cats)
                for sources in self._data.values()
                for cats in sources.values()
            )
            print(f"Saved {total} categories to {self._persist_file}")
        except Exception as e:
            print(f"Error saving categories: {e}")

    def create_category(
        self, tenant: str, source_id: str, category_id: str, config: CategoryConfig
    ) -> None:
        """카테고리 생성"""
        self._data.setdefault(tenant, {}).setdefault(source_id, {})[
            category_id
        ] = config
        self._save()

    def update_category(
        self, tenant: str, source_id: str, category_id: str, config: CategoryConfig
    ) -> None:
        """카테고리 업데이트"""
        if (
            tenant not in self._data
            or source_id not in self._data[tenant]
            or category_id not in self._data[tenant][source_id]
        ):
            raise KeyError(f"Category not found: {tenant}/{source_id}/{category_id}")
        self._data[tenant][source_id][category_id] = config
        self._save()

    def delete_category(self, tenant: str, source_id: str, category_id: str) -> None:
        """카테고리 삭제"""
        if (
            tenant not in self._data
            or source_id not in self._data[tenant]
            or category_id not in self._data[tenant][source_id]
        ):
            raise KeyError(f"Category not found: {tenant}/{source_id}/{category_id}")
        del self._data[tenant][source_id][category_id]
        self._save()

    def get_category(
        self, tenant: str, source_id: str, category_id: str
    ) -> CategoryConfig:
        """특정 카테고리 조회"""
        if (
            tenant not in self._data
            or source_id not in self._data[tenant]
            or category_id not in self._data[tenant][source_id]
        ):
            raise KeyError(f"Category not found: {tenant}/{source_id}/{category_id}")
        return self._data[tenant][source_id][category_id]

    def list_categories(self, tenant: str, source_id: str) -> List[dict]:
        """특정 소스의 모든 카테고리 목록 조회"""
        if tenant not in self._data or source_id not in self._data[tenant]:
            return []
        return [
            {"id": cat_id, **cat.model_dump()}
            for cat_id, cat in self._data[tenant][source_id].items()
        ]

    def get_tables_for_category(
        self, tenant: str, source_id: str, category_id: str
    ) -> List[str]:
        """특정 카테고리에 속하는 테이블 목록 반환"""
        category = self.get_category(tenant, source_id, category_id)
        return category.tables

    def delete_source(self, tenant: str, source_id: str) -> None:
        """소스 삭제 시 관련 카테고리도 삭제"""
        if tenant in self._data and source_id in self._data[tenant]:
            del self._data[tenant][source_id]
            self._save()
