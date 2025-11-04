import os
from typing import Optional, Tuple

from dotenv import load_dotenv
from fastapi import Header, HTTPException

load_dotenv()


def _load_keys():
    # 환경 변수 다시 로드
    load_dotenv()

    # 관리자 키 처리
    admin = os.environ.get("ADMIN_API_KEY")
    mapping = {}
    if admin:
        mapping[admin] = "admin"
        print(f"Admin key loaded: {admin}")
    else:
        print("Warning: ADMIN_API_KEY not found")

    # 추가 키 처리
    extra = os.environ.get("EXTRA_KEYS", "").strip()
    print(f"Raw EXTRA_KEYS: {extra}")

    if extra:
        for pair in extra.split(","):
            if ":" in pair:
                k, t = pair.split(":", 1)
                k = k.strip()
                t = t.strip()
                if k and t:  # 빈 문자열이 아닌 경우만 추가
                    mapping[k] = t
                    print(f"Added key mapping: {k} -> {t}")
                else:
                    print(f"Skipped invalid pair: {pair}")

    print(f"Final KEY_MAP: {mapping}")
    return mapping


KEY_MAP = _load_keys()


def tenant_from_key(x_api_key: Optional[str]) -> Tuple[str, str]:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key")
    print(f"Received API Key: {x_api_key}")
    print(f"Available keys: {list(KEY_MAP.keys())}")
    if x_api_key not in KEY_MAP:
        raise HTTPException(
            status_code=401,
            detail=f"Invalid X-API-Key. Available keys: {list(KEY_MAP.keys())}",
        )
    tenant = KEY_MAP[x_api_key]
    role = "admin" if tenant == "admin" else "user"
    return tenant, role
