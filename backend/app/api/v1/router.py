"""
app/api/v1/router.py
Unified v1 API router assembling endpoint subrouters.
"""
from fastapi import APIRouter
from .endpoints import (
    ai_models,
    alerts,
    analytics,
    assistant,
    audit_logs,
    auth,
    calibration,
    devices,
    edge_agents,
    events,
    evidence,
    factories,
    health,
    incidents,
    onboarding,
    reports,
    roles,
    rules,
    users,
    websockets,
    zones,
)

api_router = APIRouter()

# Register core endpoints
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(events.router)
api_router.include_router(devices.router)
api_router.include_router(edge_agents.router)
api_router.include_router(incidents.router)
api_router.include_router(alerts.router)
api_router.include_router(audit_logs.router)
api_router.include_router(users.router)
api_router.include_router(roles.router)
api_router.include_router(factories.router)
api_router.include_router(rules.router)
api_router.include_router(zones.router)
api_router.include_router(websockets.router)

# Register AI service endpoints (Phase 4.2)
api_router.include_router(analytics.router)
api_router.include_router(assistant.router)
api_router.include_router(reports.router)
api_router.include_router(evidence.router)

# Register Global Multi-Tenant SaaS & Custom AI Platform endpoints
api_router.include_router(ai_models.router)
api_router.include_router(calibration.router)
api_router.include_router(onboarding.router)
