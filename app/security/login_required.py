from typing import Dict, Any
from fastapi import Depends

from app.security.auth_deps import get_current_user

def login_required(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    # If token is missing/invalid, get_current_user already raises 401.
    return user
