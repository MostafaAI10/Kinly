"""Bilingual (Arabic/English) in-app notification creation helper."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.communication import Notification


async def notify_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    notification_type: str,
    title_en: str,
    title_ar: str,
    body_en: str,
    body_ar: str,
    entity_type: str | None = None,
    entity_id: str | uuid.UUID | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title_en=title_en,
        title_ar=title_ar,
        body_en=body_en,
        body_ar=body_ar,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
    )
    db.add(notification)
    return notification
