"""Authentication, rotating refresh tokens, contact verification, and profile management."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, DBSession, rate_limit_dependency
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rate_limit import revoke_access_jti
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    generate_verification_code,
    hash_opaque_token,
    hash_password,
    needs_password_rehash,
    verify_password,
)
from app.db.models.caregiver import CaregiverProfile
from app.db.models.user import RefreshToken, User
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    UserMeUpdate,
    UserOut,
    VerifyContactRequest,
)
from app.schemas.common import MessageResponse
from app.services.audit_service import extract_request_context, record_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])
_auth_rate_limit = Depends(rate_limit_dependency("auth", "rate_limit_auth_per_minute"))


async def _issue_token_pair(
    db: AsyncSession,
    *,
    user: User,
    request: Request,
    token_family_id: uuid.UUID | None = None,
) -> tuple[str, str, int, RefreshToken]:
    settings = get_settings()
    access_token, _jti, expires_in = create_access_token(
        user_id=user.id,
        role=user.role,
        language=user.language,
    )
    raw_refresh = generate_opaque_token(48)
    ip_address, _ = extract_request_context(request)
    refresh_row = RefreshToken(
        user_id=user.id,
        token_family_id=token_family_id or uuid.uuid4(),
        token_hash=hash_opaque_token(raw_refresh),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
        user_agent=(request.headers.get("User-Agent") or "")[:255] or None,
        ip_address=ip_address,
    )
    db.add(refresh_row)
    await db.flush()
    return access_token, raw_refresh, expires_in, refresh_row


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_auth_rate_limit],
    summary="Register a new family member or caregiver account",
)
async def register(payload: RegisterRequest, request: Request, db: DBSession) -> AuthTokenResponse:
    settings = get_settings()
    email_norm = payload.email.lower().strip()
    existing = (
        await db.execute(
            select(User).where(or_(User.email == email_norm, User.phone == payload.phone))
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="account_already_exists",
            message="An account with this email or phone number already exists.",
            message_ar="يوجد حساب مسجل مسبقًا بهذا البريد الإلكتروني أو رقم الهاتف.",
        )

    verification_code = generate_verification_code()
    user = User(
        role=payload.role,
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        email=email_norm,
        password_hash=hash_password(payload.password),
        language=payload.language,
        verification_code_hash=hash_opaque_token(verification_code),
        verification_code_expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )
    db.add(user)
    await db.flush()

    if payload.role == "caregiver":
        profile = CaregiverProfile(
            user_id=user.id,
            area="Nasr City",
            governorate="Cairo",
            area_tier="A",
            languages=["Arabic"] if payload.language == "ar" else ["English"],
            verification_status="unsubmitted",
        )
        db.add(profile)
        await db.flush()

    access_token, raw_refresh, expires_in, _ = await _issue_token_pair(
        db,
        user=user,
        request=request,
    )
    await record_audit(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role,
        request=request,
    )
    await db.commit()
    await db.refresh(user)

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        dev_verification_code=verification_code if settings.app_env != "production" else None,
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[_auth_rate_limit],
    summary="Authenticate using email or phone and password",
)
async def login(payload: LoginRequest, request: Request, db: DBSession) -> AuthTokenResponse:
    ident = payload.identifier.strip()
    ident_lower = ident.lower()

    user = (
        await db.execute(select(User).where(or_(User.email == ident_lower, User.phone == ident)))
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        await record_audit(
            db,
            action="auth.login",
            resource_type="user",
            resource_id=user.id if user else None,
            actor_user_id=user.id if user else None,
            actor_role=user.role if user else None,
            outcome="denied",
            request=request,
            metadata={"reason": "invalid_credentials"},
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
            message="Invalid email/phone or password.",
            message_ar="البريد الإلكتروني/الهاتف أو كلمة المرور غير صحيحة.",
        )

    if not user.is_active or user.is_suspended:
        await record_audit(
            db,
            action="auth.login",
            resource_type="user",
            resource_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role,
            outcome="denied",
            request=request,
            metadata={"reason": "suspended_or_inactive"},
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="account_suspended",
            message="This account is suspended or inactive.",
            message_ar="هذا الحساب موقوف أو غير نشط.",
        )

    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    access_token, raw_refresh, expires_in, _ = await _issue_token_pair(
        db,
        user=user,
        request=request,
    )
    await record_audit(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role,
        request=request,
    )
    await db.commit()

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[_auth_rate_limit],
    summary="Rotate refresh token and issue a fresh JWT pair (with replay detection)",
)
async def refresh_tokens(
    payload: RefreshTokenRequest,
    request: Request,
    db: DBSession,
) -> AuthTokenResponse:
    token_hash = hash_opaque_token(payload.refresh_token)
    existing = (
        await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    ).scalar_one_or_none()

    if existing is None:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_refresh_token",
            message="Refresh token is invalid.",
            message_ar="رمز التحديث غير صالح.",
        )

    now = datetime.now(UTC)

    # Reuse / replay detection: if a previously rotated token is replayed, revoke entire family!
    if existing.revoked_at is not None:
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_family_id == existing.token_family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await record_audit(
            db,
            action="auth.refresh_replay_detected",
            resource_type="refresh_token",
            resource_id=existing.id,
            actor_user_id=existing.user_id,
            outcome="denied",
            request=request,
            metadata={"token_family_id": str(existing.token_family_id)},
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="refresh_token_reuse_detected",
            message="Refresh token reuse detected. All sessions in this token family have been revoked.",
            message_ar="تم رصد إعادة استخدام غير مصرح بها لرمز التحديث. تم إلغاء الجلسة لأغراض الأمان.",
        )

    if existing.expires_at < now:
        existing.revoked_at = now
        await db.commit()
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="refresh_token_expired",
            message="Refresh token has expired.",
            message_ar="انتهت صلاحية رمز التحديث.",
        )

    user = await db.get(User, existing.user_id)
    if user is None or not user.is_active or user.is_suspended:
        existing.revoked_at = now
        await db.commit()
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="account_suspended",
            message="Account is inactive or suspended.",
            message_ar="الحساب غير نشط أو موقوف.",
        )

    access_token, new_raw_refresh, expires_in, new_row = await _issue_token_pair(
        db,
        user=user,
        request=request,
        token_family_id=existing.token_family_id,
    )
    existing.revoked_at = now
    existing.replaced_by_id = new_row.id
    await db.commit()

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=new_raw_refresh,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse, summary="Revoke active session tokens")
async def logout(
    payload: LogoutRequest,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> MessageResponse:
    now = datetime.now(UTC)
    jti = getattr(current_user, "_token_jti", None)
    exp = getattr(current_user, "_token_exp", None)
    if jti and exp:
        ttl = max(1, int(exp - now.timestamp()))
        await revoke_access_jti(jti, ttl)

    if payload.refresh_token:
        token_hash = hash_opaque_token(payload.refresh_token)
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == current_user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    await record_audit(
        db,
        action="auth.logout",
        resource_type="user",
        resource_id=current_user.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role,
        request=request,
    )
    await db.commit()
    return MessageResponse(message="Signed out successfully.", message_ar="تم تسجيل الخروج بنجاح.")


@router.post("/verify-contact", response_model=UserOut, summary="Verify email or phone with 6-digit code")
async def verify_contact(
    payload: VerifyContactRequest,
    current_user: CurrentUser,
    db: DBSession,
) -> UserOut:
    now = datetime.now(UTC)
    if (
        not current_user.verification_code_hash
        or not current_user.verification_code_expires_at
        or current_user.verification_code_expires_at < now
        or current_user.verification_code_hash != hash_opaque_token(payload.code)
    ):
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_verification_code",
            message="Verification code is invalid or expired.",
            message_ar="رمز التحقق غير صالح أو منتهي الصلاحية.",
        )

    if payload.channel == "email":
        current_user.email_verified = True
    else:
        current_user.phone_verified = True

    if current_user.email_verified and current_user.phone_verified:
        current_user.verification_code_hash = None
        current_user.verification_code_expires_at = None

    await db.commit()
    await db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.get("/me", response_model=UserOut, summary="Get authenticated user profile")
async def get_me(current_user: CurrentUser) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch("/me", response_model=UserOut, summary="Update name or preferred language (ar/en)")
async def update_me(payload: UserMeUpdate, current_user: CurrentUser, db: DBSession) -> UserOut:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.language is not None:
        current_user.language = payload.language
    await db.commit()
    await db.refresh(current_user)
    return UserOut.model_validate(current_user)
