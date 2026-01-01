from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Any, Dict
import jwt
from app.config.settings import get_settings

def create_access_token(payload: Dict[str, Any]) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=int(settings.jwt_access_token_minutes))
    
    to_encode = dict(payload)
    to_encode.update({
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "session_id": payload.get("session_id")  # NEW: include session_id
    })
    
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
