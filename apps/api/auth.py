"""Authentication helpers: password hashing, opaque session tokens, guards.

Tokens are opaque random strings (``secrets.token_urlsafe``) stored in the
``sessions`` table with an expiry. The same token works as the bearer token
for the REST API here and for the MCP server in Phase 5.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Generator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from apps.api.models import SessionLocal, User
from apps.api.models import Session as SessionToken

TOKEN_TTL_DAYS = 30

_password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# auto_error=False so optional-auth endpoints can treat a missing/invalid
# header as "anonymous" instead of failing with 403.
_bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: yield a DB session, always closing it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    return _password_context.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    return _password_context.verify(password, password_hash)


def create_token(db: Session, user_id: int) -> str:
    """Create, persist, and return a new opaque bearer token for a user."""
    token = secrets.token_urlsafe(32)
    db.add(
        SessionToken(
            token=token,
            user_id=user_id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=TOKEN_TTL_DAYS),
        )
    )
    db.commit()
    return token


def _user_from_token(db: Session, token: str) -> User | None:
    """Resolve a bearer token to its user, or None if invalid/expired."""
    session_token = db.get(SessionToken, token)
    if session_token is None:
        return None
    expires_at = session_token.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at is not None and expires_at <= datetime.now(timezone.utc):
        return None
    return db.get(User, session_token.user_id)


def get_user_by_token(db: Session, token: str | None) -> User | None:
    """Public token resolution (used by the MCP server bearer middleware)."""
    if not token:
        return None
    return _user_from_token(db, token)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Dependency: require a valid bearer token; 401 otherwise."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = _user_from_token(db, credentials.credentials)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Dependency: return the user if a valid token was sent, else None."""
    if credentials is None:
        return None
    return _user_from_token(db, credentials.credentials)
