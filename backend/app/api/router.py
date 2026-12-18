"""Aggregated v1 API router combining all core platform and AI/ML modules."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    bookings_visits,
    care_files,
    caregivers,
    messaging_notifications,
    ml,
    privacy,
    requests_offers,
)

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(caregivers.router)
api_v1_router.include_router(care_files.router)
api_v1_router.include_router(requests_offers.router)
api_v1_router.include_router(bookings_visits.router)
api_v1_router.include_router(messaging_notifications.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(ml.router)
api_v1_router.include_router(privacy.router)
