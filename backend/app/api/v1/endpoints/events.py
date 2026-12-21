"""
app/api/v1/endpoints/events.py
REST API endpoints for Computer Vision event ingestion and historical queries.
"""
from typing import List, Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ....core.database import set_tenant_context

from ....core.errors import ResourceNotFoundException
from ....models.enums import EventType
from ....models.incidents import Event
from ....schemas.common import APIResponse, APIResponseMeta
from ....schemas.events import (
    CVEventIngest,
    CVFrameResultIngest,
    EventBatchIngestResponse,
    EventIngestResponse,
    EventResponse,
)
from ....services.event_service import EventService
from ...deps import AuthenticatedUser, get_current_user_context, get_db, require_cv_producer_auth

router = APIRouter(prefix="/events", tags=["Events & CV Ingestion"])


@router.post(
    "/ingest",
    response_model=APIResponse[EventIngestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a single Computer Vision safety event",
    description="Receives an event from authenticated CV detection modules and broadcasts to WebSockets.",
)
async def ingest_single_event(
    event_in: CVEventIngest,
    background_tasks: BackgroundTasks,
    factory_id: uuid.UUID = Depends(require_cv_producer_auth),
    db: Session = Depends(get_db),
) -> APIResponse[EventIngestResponse]:
    """Ingest, validate, persist, and broadcast a single CV event."""
    set_tenant_context(db, factory_id=factory_id)
    result = await EventService.ingest_event(
        event_in=event_in,
        factory_id=factory_id,
        db=db,
        broadcast=True,
        background_tasks=background_tasks,
    )

    meta = APIResponseMeta(factory_id=factory_id, api_version="v1")
    return APIResponse[EventIngestResponse](
        status="success",
        data=result,
        meta=meta,
    )


@router.post(
    "/batch",
    response_model=APIResponse[EventBatchIngestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest batch of events from a single frame",
    description="Receives a FrameResult container containing multiple detections and safety events from an authenticated camera.",
)
async def ingest_frame_result(
    frame_result: CVFrameResultIngest,
    background_tasks: BackgroundTasks,
    factory_id: uuid.UUID = Depends(require_cv_producer_auth),
    db: Session = Depends(get_db),
) -> APIResponse[EventBatchIngestResponse]:
    """Process all events emitted from a single processed frame."""
    set_tenant_context(db, factory_id=factory_id)
    result = await EventService.ingest_batch(
        frame_result=frame_result,
        factory_id=factory_id,
        db=db,
        background_tasks=background_tasks,
    )

    meta = APIResponseMeta(factory_id=factory_id, api_version="v1")
    return APIResponse[EventBatchIngestResponse](
        status="success",
        data=result,
        meta=meta,
    )


@router.get(
    "",
    response_model=APIResponse[List[EventResponse]],
    summary="List historical safety events",
    description="Query logged safety events for the current tenant factory with optional filters.",
)
def list_events(
    camera_id: Optional[uuid.UUID] = Query(None, description="Filter by camera UUID"),
    event_type: Optional[EventType] = Query(None, description="Filter by event type"),
    limit: int = Query(50, ge=1, le=200, description="Max records to return"),
    offset: int = Query(0, ge=0, description="Records offset"),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> APIResponse[List[EventResponse]]:
    """Retrieve filtered events for dashboard history views."""
    set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)
    stmt = (
        select(Event)
        .where(Event.factory_id == user.factory_id)
        .order_by(desc(Event.detected_at))
        .offset(offset)
        .limit(limit)
    )

    if camera_id is not None:
        stmt = stmt.where(Event.camera_id == camera_id)
    if event_type is not None:
        stmt = stmt.where(Event.event_type == event_type)

    events = db.execute(stmt).scalars().all()
    data = [EventResponse.model_validate(e) for e in events]

    meta = APIResponseMeta(factory_id=user.factory_id, api_version="v1")
    return APIResponse[List[EventResponse]](
        status="success",
        data=data,
        meta=meta,
    )


@router.get(
    "/{event_id}",
    response_model=APIResponse[EventResponse],
    summary="Get single event by ID",
)
def get_event(
    event_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> APIResponse[EventResponse]:
    """Retrieve single event details by UUID."""
    set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)
    stmt = select(Event).where(
        Event.factory_id == user.factory_id,
        Event.id == event_id,
    )

    event = db.execute(stmt).scalars().first()

    if not event:
        raise ResourceNotFoundException("Event", event_id)

    meta = APIResponseMeta(factory_id=user.factory_id, api_version="v1")
    return APIResponse[EventResponse](
        status="success",
        data=EventResponse.model_validate(event),
        meta=meta,
    )
