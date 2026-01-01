from typing import Dict, Any
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from app.security.jwt import decode_access_token
from app.security.redis_sessions import get_session_store

bearer = HTTPBearer(auto_error=False)

def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
) -> Dict[str, Any]:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    
    try:
        payload = decode_access_token(creds.credentials)
        session_id = payload.get("session_id")
        if not session_id:
            raise HTTPException(status_code=401, detail="Invalid token (no session)")
        
        # NEW: Redis session validation
        store = get_session_store()
        session = store.get_session(session_id)
        if not session:
            raise HTTPException(status_code=401, detail="Session expired or revoked")
        
        # Merge session data (in case token lacks freshness)
        payload.update(session)
        return payload
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception:
        raise HTTPException(status_code=401, detail="Token validation failed")

def require_hr(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") not in ["hr", "admin"]:
        raise HTTPException(status_code=403, detail="HR or Admin required")
    return user

def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin required")
    return user
