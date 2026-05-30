import logging
from typing import Optional

from jose import JWTError, jwt, ExpiredSignatureError

from app.config import settings

logger = logging.getLogger(__name__)


def extract_all_claims(token: str) -> Optional[dict]:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except ExpiredSignatureError:
        logger.warning("JWT expired")
        return None
    except JWTError as e:
        logger.warning("JWT invalid: %s", e)
        return None


def extract_username(token: str) -> Optional[str]:
    claims = extract_all_claims(token)
    if claims:
        return claims.get("sub")
    return None


def extract_role(token: str) -> Optional[str]:
    claims = extract_all_claims(token)
    if claims:
        return claims.get("role")
    return None


def is_token_valid(token: str) -> bool:
    claims = extract_all_claims(token)
    return claims is not None
