import json
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

import sqlalchemy as sa
from pydantic import BaseModel


class SourceConfig(BaseModel):
    name: str
    kind: str  # "mcp" | "file"
    db_type: Optional[str] = None
    conn_string: Optional[str] = None


class SourceRegistry:
    def __init__(self, persist_file: str = ".sources.json"):
        # tenant_id -> { source_id -> cfg }
        self._tenants: Dict[str, Dict[str, SourceConfig]] = {}
        self._persist_file = persist_file
        self._load()

    def _load(self):
        """Load sources from disk"""
        if os.path.exists(self._persist_file):
            try:
                with open(self._persist_file, "r") as f:
                    data = json.load(f)
                    for tenant, sources in data.items():
                        self._tenants[tenant] = {
                            sid: SourceConfig(**cfg) for sid, cfg in sources.items()
                        }
                print(
                    f"Loaded {sum(len(s) for s in self._tenants.values())} sources from {self._persist_file}"
                )
            except Exception as e:
                print(f"Error loading sources: {e}")

    def _save(self):
        """Save sources to disk"""
        try:
            data = {
                tenant: {sid: cfg.model_dump() for sid, cfg in sources.items()}
                for tenant, sources in self._tenants.items()
            }
            with open(self._persist_file, "w") as f:
                json.dump(data, f, indent=2)
            print(
                f"Saved {sum(len(s) for s in self._tenants.values())} sources to {self._persist_file}"
            )
        except Exception as e:
            print(f"Error saving sources: {e}")

    def add_source(self, tenant: str, cfg: SourceConfig) -> str:
        sid = str(uuid.uuid4())
        self._tenants.setdefault(tenant, {})[sid] = cfg
        self._save()
        return sid

    def update_source(self, tenant: str, source_id: str, cfg: SourceConfig):
        if tenant not in self._tenants or source_id not in self._tenants[tenant]:
            raise KeyError(f"Unknown source_id for tenant {tenant}: {source_id}")
        self._tenants[tenant][source_id] = cfg
        self._save()

    def delete_source(self, tenant: str, source_id: str):
        if tenant not in self._tenants or source_id not in self._tenants[tenant]:
            raise KeyError(f"Unknown source_id for tenant {tenant}: {source_id}")
        del self._tenants[tenant][source_id]
        self._save()

    def get(self, tenant: str, source_id: str) -> SourceConfig:
        if tenant not in self._tenants or source_id not in self._tenants[tenant]:
            raise KeyError(f"Unknown source_id for tenant {tenant}: {source_id}")
        return self._tenants[tenant][source_id]

    def list_sources(self, tenant: str) -> List[dict]:
        m = self._tenants.get(tenant, {})
        return [{"id": k, **v.model_dump()} for k, v in m.items()]


# Global registry instance for helper functions
_global_registry: Optional[SourceRegistry] = None


def set_global_registry(registry: SourceRegistry) -> None:
    """Set the global registry instance for helper functions."""
    global _global_registry
    _global_registry = registry


def get_sqlalchemy_engine_for_source(tenant: str, source_id: str) -> Any:
    """
    Helper function to get SQLAlchemy engine for a given tenant/source.
    Used by table_grounding.py for SQL probing.
    """
    if _global_registry is None:
        raise RuntimeError("Global registry not set. Call set_global_registry() first.")
    cfg = _global_registry.get(tenant, source_id)
    if not cfg.conn_string:
        raise ValueError(f"Source {source_id} has no connection string")
    return sa.create_engine(cfg.conn_string)
