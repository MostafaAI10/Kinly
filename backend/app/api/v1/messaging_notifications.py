"""In-app messaging, bilingual notifications, and user-submitted safety/dispute reports."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query, status
from sqlalchemy import and_, func, select, update

from app.api.deps import CurrentUser, DBSession
from app.core.exceptions import AppError
from app.db.models.caregiver import CaregiverProfile
from app.db.models.communication import Conversation, Message, Notification
from app.db.models.governance import ModerationReport
from app.db.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.communication import (
    ConversationCreate,
    ConversationOut,
    MessageCreate,
    MessageOut,
    ModerationReportCreate,
    ModerationReportOut,
    NotificationOut,
)
from app.services.notification_service import notify_user

router = APIRouter(tags=["Messaging, Notifications & Reports"])


async def _assert_conversation_participant(
    db: DBSession,
    *,
    conversation_id: uuid.UUID,
    user: User,
) -> tuple[Conversation, uuid.UUID]:
    """Ensure user is either the family or caregiver participant; returns (conversation, other_user_id)."""
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="conversation_not_found",
            message="Conversation not found.",
            message_ar="المحادثة غير موجودة.",
        )
    cg = await db.get(CaregiverProfile, conv.caregiver_id)
    cg_user_id = cg.user_id if cg else None

    if user.id == conv.family_id and cg_user_id is not None:
        return conv, cg_user_id
    if cg_user_id is not None and user.id == cg_user_id:
        return conv, conv.family_id

    raise AppError(
        status_code=status.HTTP_403_FORBIDDEN,
        code="conversation_forbidden",
        message="You are not a participant in this conversation.",
        message_ar="أنت لست طرفًا في هذه المحادثة.",
    )


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start or reuse a conversation between a family member and a verified caregiver",
)
async def create_conversation(
    payload: ConversationCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> ConversationOut:
    if current_user.role == "family":
        if payload.caregiver_id is None:
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="caregiver_id_required",
                message="caregiver_id is required when a family starts a conversation.",
            )
        cg = await db.get(CaregiverProfile, payload.caregiver_id)
        if cg is None or cg.verification_status != "verified":
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="caregiver_not_verified",
                message="Conversations can only be started with verified caregivers.",
                message_ar="يمكن بدء المحادثة مع مقدمي الرعاية الموثقين فقط.",
            )
        family_id = current_user.id
        caregiver_id = cg.id
    elif current_user.role == "caregiver":
        if payload.family_id is None:
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="family_id_required",
                message="family_id is required when a caregiver starts a conversation.",
            )
        cg = (
            await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if cg is None or cg.verification_status != "verified":
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="caregiver_verification_required",
                message="Only verified caregivers can initiate messaging.",
            )
        fam = await db.get(User, payload.family_id)
        if fam is None or fam.role != "family":
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="family_not_found", message="Family not found.")
        family_id = fam.id
        caregiver_id = cg.id
    else:
        raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Admins cannot open private chats.")

    existing = (
        await db.execute(
            select(Conversation).where(
                Conversation.family_id == family_id,
                Conversation.caregiver_id == caregiver_id,
                Conversation.request_id == payload.request_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return ConversationOut.model_validate(existing)

    conv = Conversation(
        family_id=family_id,
        caregiver_id=caregiver_id,
        request_id=payload.request_id,
        booking_id=payload.booking_id,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/conversations", response_model=list[ConversationOut], summary="List user's conversations")
async def list_conversations(current_user: CurrentUser, db: DBSession) -> list[ConversationOut]:
    if current_user.role == "family":
        stmt = select(Conversation).where(Conversation.family_id == current_user.id)
    elif current_user.role == "caregiver":
        cg = (
            await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if cg is None:
            return []
        stmt = select(Conversation).where(Conversation.caregiver_id == cg.id)
    else:
        return []

    rows = list(
        (await db.execute(stmt.order_by(Conversation.last_message_at.desc().nullslast(), Conversation.created_at.desc())))
        .scalars()
        .all()
    )
    return [ConversationOut.model_validate(c) for c in rows]


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=PaginatedResponse[MessageOut],
    summary="List paginated messages in a conversation",
)
async def list_messages(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[MessageOut]:
    await _assert_conversation_participant(db, conversation_id=conversation_id, user=current_user)
    total = int(
        (
            await db.execute(
                select(func.count(Message.id)).where(Message.conversation_id == conversation_id)
            )
        ).scalar_one()
    )
    rows = list(
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[MessageOut.model_validate(m) for m in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message in a conversation and notify the other participant",
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> MessageOut:
    conv, recipient_user_id = await _assert_conversation_participant(
        db,
        conversation_id=conversation_id,
        user=current_user,
    )
    now = datetime.now(UTC)
    msg = Message(
        conversation_id=conv.id,
        sender_id=current_user.id,
        content=payload.content.strip(),
    )
    conv.last_message_at = now
    db.add(msg)
    await db.flush()

    await notify_user(
        db,
        user_id=recipient_user_id,
        notification_type="new_message",
        title_en=f"New Message from {current_user.full_name}",
        title_ar=f"رسالة جديدة من {current_user.full_name}",
        body_en=payload.content.strip()[:140],
        body_ar=payload.content.strip()[:140],
        entity_type="conversation",
        entity_id=conv.id,
    )
    await db.commit()
    await db.refresh(msg)
    return MessageOut.model_validate(msg)


@router.post(
    "/conversations/{conversation_id}/read",
    response_model=MessageResponse,
    summary="Mark incoming messages in a conversation as read",
)
async def mark_conversation_read(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> MessageResponse:
    await _assert_conversation_participant(db, conversation_id=conversation_id, user=current_user)
    now = datetime.now(UTC)
    await db.execute(
        update(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.sender_id != current_user.id,
            Message.read_at.is_(None),
        )
        .values(read_at=now)
    )
    await db.commit()
    return MessageResponse(message="Messages marked as read.", message_ar="تم تحديد الرسائل كمقروءة.")


# --- Notifications ---
@router.get(
    "/notifications",
    response_model=PaginatedResponse[NotificationOut],
    summary="List in-app bilingual notifications",
)
async def list_notifications(
    current_user: CurrentUser,
    db: DBSession,
    unread_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[NotificationOut]:
    filters = [Notification.user_id == current_user.id]
    if unread_only:
        filters.append(Notification.is_read.is_(False))
    where_clause = and_(*filters)
    total = int(
        (await db.execute(select(func.count(Notification.id)).where(where_clause))).scalar_one()
    )
    rows = list(
        (
            await db.execute(
                select(Notification)
                .where(where_clause)
                .order_by(Notification.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[NotificationOut.model_validate(n) for n in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/notifications/{notification_id}/read",
    response_model=NotificationOut,
    summary="Mark a single notification as read",
)
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> NotificationOut:
    notif = await db.get(Notification, notification_id)
    if notif is None or notif.user_id != current_user.id:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="notification_not_found", message="Notification not found.")
    notif.is_read = True
    notif.read_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.post("/notifications/read-all", response_model=MessageResponse, summary="Mark all notifications read")
async def mark_all_notifications_read(current_user: CurrentUser, db: DBSession) -> MessageResponse:
    now = datetime.now(UTC)
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=now)
    )
    await db.commit()
    return MessageResponse(message="All notifications marked as read.", message_ar="تم تحديد جميع الإشعارات كمقروءة.")


# --- Moderation / Dispute Reporting (Section 4.4) ---
@router.post(
    "/reports",
    response_model=ModerationReportOut,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a safety or dispute report for administrator review",
)
async def submit_moderation_report(
    payload: ModerationReportCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> ModerationReportOut:
    if payload.target_user_id == current_user.id:
        raise AppError(status_code=status.HTTP_400_BAD_REQUEST, code="cannot_report_self", message="You cannot report yourself.")
    target = await db.get(User, payload.target_user_id)
    if target is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="target_user_not_found", message="Target user not found.")

    report = ModerationReport(
        reporter_user_id=current_user.id,
        target_user_id=payload.target_user_id,
        booking_id=payload.booking_id,
        category=payload.category,
        description=payload.description.strip(),
        status="open",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return ModerationReportOut.model_validate(report)
