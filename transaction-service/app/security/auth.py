import logging
from dataclasses import dataclass
from typing import Optional

from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.security.jwt_util import is_token_valid, extract_username, extract_role

logger = logging.getLogger(__name__)

# Public paths — no JWT required (mirrors shouldNotFilter)
PUBLIC_PATHS = {
    "/api/transactions/health",
    "/api/transactions/health/",
}

# Paths that require ADMIN or ANALYST role
ADMIN_ANALYST_PATHS = {
    "/api/transactions/fraudulent",
}


@dataclass
class AuthUser:
    username: str
    role: str


_bearer = HTTPBearer(auto_error=False)


async def get_current_user(request: Request) -> Optional[AuthUser]:
    """
    Extracts and validates JWT from Authorization header.
    Returns AuthUser if valid, raises 401 if invalid token present.
    Returns None for public paths.
    """
    path = request.url.path

    # Skip auth entirely for public paths
    if any(path.startswith(p) for p in PUBLIC_PATHS):
        return None

    auth_header: Optional[str] = request.headers.get("Authorization")

    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header[7:]

    if not is_token_valid(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired JWT token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username = extract_username(token)
    role = extract_role(token) or ""

    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token claims",
        )

    logger.debug("Authenticated user [%s] with role [%s]", username, role)
    return AuthUser(username=username, role=role)


async def require_admin_or_analyst(request: Request) -> AuthUser:
    """Use as dependency for ADMIN/ANALYST-only endpoints."""
    user = await get_current_user(request)
    if user is None or user.role.upper() not in ("ADMIN", "ANALYST"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    return user


async def require_authenticated(request: Request) -> AuthUser:
    """Use as dependency for any authenticated endpoint."""
    user = await get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user
