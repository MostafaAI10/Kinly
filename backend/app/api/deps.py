"""FastAPI dependencies for authentication, role guards, verified-caregiver checks, and rate limiting."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rate_limit import enforce_rate_limit, is_access_jti_revoked
from app.core.security import decode_access_token
from app.db.models.caregiver import CaregiverProfile
from app.db.models.user import User
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="missing_token",
            message="Authentication credentials were not provided.",
            message_ar="لم يتم توفير بيانات المصادقة.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="token_expired",
            message="Access token has expired.",
            message_ar="انتهت صلاحية رمز الدخول.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token",
            message="Invalid authentication token.",
            message_ar="رمز المصادقة غير صالح.",
        ) from exc

    jti = str(payload["jti"])
    if await is_access_jti_revoked(jti):
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="token_revoked",
            message="Access token has been revoked.",
            message_ar="تم إلغاء رمز الدخول.",
        )

    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token_subject",
            message="Invalid token subject.",
            message_ar="محتوى الرمز غير صالح.",
        ) from exc

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="user_inactive",
            message="User account does not exist or is inactive.",
            message_ar="حساب المستخدم غير موجود أو غير نشط.",
        )
    if user.is_suspended:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="account_suspended",
            message="Account is suspended. Contact Kinly support.",
            message_ar="تم إيقاف الحساب. يُرجى التواصل مع دعم كينلي.",
        )

    # Stash token metadata on user instance for logout JTI revocation
    user._token_jti = jti  # type: ignore[attr-defined]
    user._token_exp = int(payload["exp"])  # type: ignore[attr-defined]
    return user


def require_roles(*allowed_roles: str) -> Callable:
    async def _guard(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_roles:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="insufficient_role",
                message=f"Access restricted to roles: {', '.join(allowed_roles)}.",
                message_ar="ليست لديك الصلاحية المطلوبة لتنفيذ هذا الإجراء.",
            )
        return current_user

    return _guard


async def get_current_caregiver_profile(
    current_user: Annotated[User, Depends(require_roles("caregiver"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CaregiverProfile:
    stmt = select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id)
    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="caregiver_profile_not_found",
            message="Caregiver profile not found.",
            message_ar="ملف مقدم الرعاية غير موجود.",
        )
    return profile


async def get_verified_caregiver_profile(
    profile: Annotated[CaregiverProfile, Depends(get_current_caregiver_profile)],
) -> CaregiverProfile:
    if profile.verification_status != "verified":
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="caregiver_verification_required",
            message="Only admin-verified caregivers can browse care requests or submit offers.",
            message_ar="فقط مقدمو الرعاية الموثقون من الإدارة يمكنهم تصفح الطلبات أو تقديم العروض.",
        )
    return profile


def rate_limit_dependency(bucket: str, limit_attr: str) -> Callable:
    async def _limiter(request: Request) -> None:
        settings = get_settings()
        limit = int(getattr(settings, limit_attr))
        await enforce_rate_limit(request, bucket=bucket, limit=limit)

    return _limiter


DBSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
FamilyUser = Annotated[User, Depends(require_roles("family"))]
CaregiverUser = Annotated[User, Depends(require_roles("caregiver"))]
AdminUser = Annotated[User, Depends(require_roles("admin"))]
CurrentCaregiver = Annotated[CaregiverProfile, Depends(get_current_caregiver_profile)]
VerifiedCaregiver = Annotated[CaregiverProfile, Depends(get_verified_caregiver_profile)]
