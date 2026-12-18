"""Authentication, password hashing (bcrypt), JWT handling, and RBAC."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable

import bcrypt
import jwt
from fastapi import Depends, Header, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.database.session import get_db
from app.models.entities import User, UserRole


def hash_password(password: str) -> str:
    pw_bytes = password.encode("utf-8")[:72]
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(pw_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8")[:72], hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: User, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    ttl = expires_minutes or settings.access_token_expire_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "org_id": user.organization_id,
        "email": user.email,
        "role": user.role,
        "full_name": user.full_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token.") from exc


def get_current_user(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> User:
    raw_token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization[7:].strip()
    elif token:
        raw_token = token.strip()
    if not raw_token:
        raise AuthenticationError("Authentication credentials were not provided.")

    payload = decode_access_token(raw_token)
    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token subject.")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise AuthenticationError("User account not found or inactive.")
    return user


def require_roles(allowed_roles: Iterable[UserRole | str]):
    normalized = {r.value if isinstance(r, UserRole) else str(r) for r in allowed_roles}

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in normalized:
            raise PermissionDeniedError(
                f"Role '{user.role}' is not authorized for this operation. Required: {sorted(normalized)}."
            )
        return user

    return _checker


def assert_org_access(user: User, organization_id: str) -> None:
    if user.organization_id != organization_id:
        raise PermissionDeniedError("Cross-organization access is forbidden.")


def assert_workflow_access(user: User, workflow_org_id: str, workflow_user_id: str) -> None:
    assert_org_access(user, workflow_org_id)
    if user.role == UserRole.ANALYST.value and workflow_user_id != user.id:
        # Analysts can inspect org workflows or own workflows; mutating/cancelling checked separately
        return
