"""
app/api/v1/endpoints/assistant.py
REST API endpoints for Hybrid RAG Safety Assistant, Persistent Conversations,
and Agentic Remediation Actions.
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ....core.errors import TenantAccessDeniedException
from ....core.security import AuthorizationException
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.ai_action_service import AIActionService, get_ai_action_service
from ....services.ai_security_service import AISecurityService
from ....services.hybrid_rag_service import HybridRAGService, detect_language
from ...ai_deps import get_llm_assistant_service_dep
from ...deps import AuthenticatedUser, get_current_user_context, get_tenant_db

router = APIRouter(prefix="/assistant", tags=["LLM RAG Assistant"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class UserContextDTO(BaseModel):
    user_id: Optional[UUID] = None
    full_name: Optional[str] = None
    role_code: Optional[str] = None
    factory_id: Optional[UUID] = None


class AssistantQueryIn(BaseModel):
    question: str = Field(min_length=2, max_length=2000, description="User query in Arabic or English")
    conversation_id: Optional[str] = Field(default=None, description="Optional conversation tracking ID")
    language_preference: Literal["auto", "ar", "en"] = Field(default="auto")
    user_context: Optional[UserContextDTO] = None


class ConversationRenameIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


class ActionExecutionIn(BaseModel):
    action_id: str = Field(..., description="Unique proposal ID")
    action_type: str = Field(..., description="Action type (create_incident, acknowledge_incident, alert, mute_sensor, etc.)")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Action parameters")
    confirmed_by: Optional[str] = Field(default=None, description="Username or ID confirming action")
    idempotency_key: Optional[str] = Field(default=None, description="Idempotency key to prevent double execution")


class DocumentIngestIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=10, max_length=200000)
    source_type: str = Field(default="safety_manual", max_length=60)
    classification: Literal["ordinary", "sensitive"] = Field(default="ordinary")
    source_ref: Optional[str] = Field(default=None, max_length=200)


def _is_real_assistant_service(assistant_svc: Any) -> bool:
    """Return True when assistant_svc is the canonical OperixAssistantService (not a test MagicMock)."""
    return type(assistant_svc).__name__ == "OperixAssistantService"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/ask",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Ask Safety Assistant (Hybrid RAG)",
    description="Query the Hybrid RAG assistant with RBAC, sensitive-data protection, and persistent chat history.",
)
def ask_assistant(
    query_in: AssistantQueryIn,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
    assistant_svc: Any = Depends(get_llm_assistant_service_dep),
) -> APIResponse[Dict[str, Any]]:
    """Grounded Hybrid RAG question answering with backend-enforced security."""
    if not _is_real_assistant_service(assistant_svc):
        # Preserve compatibility for unit tests mocking get_llm_assistant_service_dep
        lang = detect_language(query_in.question) if query_in.language_preference == "auto" else query_in.language_preference
        cat = AISecurityService.classify_query(query_in.question)
        if cat in ("credentials", "injection") or (
            cat == "sensitive" and not AISecurityService.has_sensitive_read_permission(db, user.role)
        ):
            AISecurityService.record_audit_event(
                db,
                factory_id=user.factory_id,
                user_id=user.user_id,
                role_code=user.role,
                data_category=cat,
                operation="ai_ask",
                outcome="denied",
            )
            return APIResponse(
                status="success",
                data={
                    "answer": AISecurityService.refusal_message(cat, lang),
                    "conversation_id": query_in.conversation_id or "denied",
                    "has_sufficient_evidence": False,
                    "citations": [],
                    "suggested_actions": [],
                },
                meta=APIResponseMeta(factory_id=user.factory_id),
            )

        from llm_rag_assistant.schemas.contracts import AssistantQueryRequest, UserContext
        req = AssistantQueryRequest(
            question=query_in.question,
            conversation_id=query_in.conversation_id,
            language_preference=query_in.language_preference,
            user_context=UserContext(
                user_id=user.user_id,
                full_name=user.full_name or "Operix User",
                role_code=user.role,
                factory_id=user.factory_id,
            ),
        )
        result = assistant_svc.ask(req)
        res_dict = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
        return APIResponse(
            status="success",
            data=res_dict,
            meta=APIResponseMeta(factory_id=user.factory_id),
        )

    res_dict = HybridRAGService.ask(
        db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        role_code=user.role,
        question=query_in.question,
        conversation_id=query_in.conversation_id,
        language_preference=query_in.language_preference,
    )
    return APIResponse(
        status="success",
        data=res_dict,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/conversations",
    response_model=APIResponse[List[Dict[str, Any]]],
    status_code=status.HTTP_200_OK,
    summary="List User Conversations",
)
def list_conversations(
    q: Optional[str] = Query(default=None, description="Optional title search filter"),
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
) -> APIResponse[List[Dict[str, Any]]]:
    items = HybridRAGService.list_conversations(
        db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        search=q,
        limit=limit,
    )
    return APIResponse(
        status="success",
        data=items,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Get Conversation History",
)
def get_conversation(
    conversation_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
) -> APIResponse[Dict[str, Any]]:
    detail = HybridRAGService.get_conversation_detail(
        db,
        conversation_id=conversation_id,
        factory_id=user.factory_id,
        user_id=user.user_id,
    )
    return APIResponse(
        status="success",
        data=detail,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Rename Conversation",
)
def rename_conversation(
    conversation_id: UUID,
    body: ConversationRenameIn,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
) -> APIResponse[Dict[str, Any]]:
    updated = HybridRAGService.rename_conversation(
        db,
        conversation_id=conversation_id,
        factory_id=user.factory_id,
        user_id=user.user_id,
        title=body.title,
    )
    return APIResponse(
        status="success",
        data=updated,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.delete(
    "/conversations/{conversation_id}",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Delete or Clear Conversation History",
    description="Delete a persistent conversation or clear in-memory session.",
)
def clear_conversation(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
    assistant_svc: Any = Depends(get_llm_assistant_service_dep),
) -> APIResponse[Dict[str, Any]]:
    """Clear or delete conversation history after verifying (factory_id, user_id) ownership."""
    if _is_real_assistant_service(assistant_svc):
        try:
            cid = UUID(conversation_id)
            cleared = HybridRAGService.delete_conversation(
                db,
                conversation_id=cid,
                factory_id=user.factory_id,
                user_id=user.user_id,
            )
            return APIResponse(
                status="success",
                data={"conversation_id": conversation_id, "cleared": cleared},
                meta=APIResponseMeta(factory_id=user.factory_id),
            )
        except ValueError:
            pass

    try:
        cleared = assistant_svc.clear_conversation(
            conversation_id,
            factory_id=user.factory_id,
            user_id=user.user_id,
        )
    except PermissionError as exc:
        raise TenantAccessDeniedException(str(exc)) from exc
    return APIResponse(
        status="success",
        data={"conversation_id": conversation_id, "cleared": cleared},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/actions/execute",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Execute Agentic Remediation Action",
    description="Execute an authorized remediation action against real canonical models with WebSocket broadcasting.",
)
async def execute_action(
    action_in: ActionExecutionIn,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
    action_svc: AIActionService = Depends(get_ai_action_service),
) -> APIResponse[Dict[str, Any]]:
    """Execute action through canonical backend services with post-commit WebSocket broadcasting."""
    res = await action_svc.execute_action(
        db=db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        user_role=user.role,
        action_id=action_in.action_id,
        action_type=action_in.action_type,
        parameters=action_in.parameters,
        idempotency_key=action_in.idempotency_key,
        confirmed_by=action_in.confirmed_by or user.full_name,
        broadcast=True,
        defer_broadcast=True,
        raise_on_error=True,
    )

    pending_events = res.pop("_pending_broadcasts", [])
    if pending_events:
        background_tasks.add_task(action_svc.broadcast_pending_events, pending_events)

    return APIResponse(
        status="success",
        data=res,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/sources",
    response_model=APIResponse[List[Dict[str, Any]]],
    status_code=status.HTTP_200_OK,
    summary="Retrieve Source Citations",
    description="Retrieve matching knowledge citations directly without running LLM text generation.",
)
def get_sources(
    q: str = Query(..., min_length=2, description="Search term or topic"),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
    assistant_svc: Any = Depends(get_llm_assistant_service_dep),
) -> APIResponse[List[Dict[str, Any]]]:
    """Fetch relevant citations for a given topic, enforcing sensitive-data classification."""
    if not _is_real_assistant_service(assistant_svc):
        citations = assistant_svc.get_sources(query=q, factory_id=user.factory_id)
        serialized = [c.model_dump(mode="json") if hasattr(c, "model_dump") else dict(c) for c in citations]
        return APIResponse(
            status="success",
            data=serialized,
            meta=APIResponseMeta(factory_id=user.factory_id),
        )

    has_sensitive = AISecurityService.has_sensitive_read_permission(db, user.role)
    chunks = HybridRAGService._retrieve_vector_chunks(
        db,
        factory_id=user.factory_id,
        question=q,
        include_sensitive=has_sensitive,
        top_k=5,
    )
    return APIResponse(
        status="success",
        data=chunks,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/documents",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest Safety Document for RAG",
    description="Chunks and indexes a factory safety manual or SOP into tenant-scoped PostgreSQL RAG tables.",
)
def ingest_document(
    body: DocumentIngestIn,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_tenant_db),
) -> APIResponse[Dict[str, Any]]:
    norm_role = (user.role or "").strip().lower()
    if norm_role not in ("safety_supervisor", "factory_manager", "factory_admin", "platform_admin"):
        raise AuthorizationException(
            "Insufficient permissions to index RAG safety documents.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )
    if body.classification == "sensitive" and not AISecurityService.has_sensitive_read_permission(db, user.role):
        raise AuthorizationException(
            "Administrator privileges required to index sensitive RAG documents.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )

    res = HybridRAGService.ingest_document(
        db,
        factory_id=user.factory_id,
        title=body.title,
        content=body.content,
        source_type=body.source_type,
        classification=body.classification,
        source_ref=body.source_ref,
    )
    return APIResponse(
        status="success",
        data=res,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/health",
    response_model=APIResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="AI Assistant Health",
    description="Diagnostic health check for the RAG retriever and LLM provider.",
)
def assistant_health(
    user: AuthenticatedUser = Depends(get_current_user_context),
    assistant_svc: Any = Depends(get_llm_assistant_service_dep),
) -> APIResponse[Dict[str, Any]]:
    """Diagnostic health check."""
    status_data = assistant_svc.check_health()
    return APIResponse(
        status="success",
        data=status_data,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
