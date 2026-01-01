"""
Redis-backed session store for HR auth.
- Creates sessions on login
- Validates on each request (revocation check)
- Deletes on logout
"""
import json
import time
from typing import Dict, Any, Optional
from datetime import datetime

import redis
from loguru import logger

from app.config.settings import get_settings

class RedisSessionStore:
    def __init__(self):
        settings = get_settings()
        self.redis = redis.from_url(settings.redis_url)
        self.prefix = settings.redis_session_prefix
        self.ttl = settings.redis_session_ttl_seconds
        
    def _key(self, session_id: str) -> str:
        return f"{self.prefix}{session_id}"
    
    def create_session(self, user_data: Dict[str, Any]) -> str:
        """Create new session and return session_id."""
        session_id = str(int(time.time() * 1000000))  # microsecond timestamp
        session_data = {
            "user_id": user_data["user_id"],
            "email": user_data["email"],
            "role": user_data["role"],
            "tenant_id": user_data["tenant_id"],
            "created_at": datetime.utcnow().isoformat(),
            "last_active": datetime.utcnow().isoformat()
        }
        
        key = self._key(session_id)
        self.redis.set(key, json.dumps(session_data), ex=self.ttl)
        logger.info(f"Created session {session_id} for user {user_data['email']}")
        return session_id
    
    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get active session data or None if expired/revoked."""
        key = self._key(session_id)
        data = self.redis.get(key)
        if not data:
            return None
        session = json.loads(data)
        # Update last_active
        self.redis.expire(key, self.ttl)  # Extend TTL on access
        session["last_active"] = datetime.utcnow().isoformat()
        self.redis.set(key, json.dumps(session), ex=self.ttl)
        return session
    
    def revoke_session(self, session_id: str) -> bool:
        """Delete/revoke session."""
        key = self._key(session_id)
        deleted = self.redis.delete(key) > 0
        if deleted:
            logger.info(f"Revoked session {session_id}")
        return bool(deleted)

# Global singleton (lazy init)
_session_store: Optional[RedisSessionStore] = None

def get_session_store() -> RedisSessionStore:
    global _session_store
    if _session_store is None:
        _session_store = RedisSessionStore()
    return _session_store


def login_rate_limit(redis_client, ip: str, max_attempts: int = 5, window: int = 60):
    """IP-based login rate limit. Raises 429 if exceeded."""
    from fastapi import HTTPException
    key = f"login_attempts:{ip}"
    attempts = redis_client.incr(key)
    if attempts == 1:
        redis_client.expire(key, window)
    if attempts > max_attempts:
        raise HTTPException(429, f"Too many login attempts. Try again in {window}s.")
    return True
