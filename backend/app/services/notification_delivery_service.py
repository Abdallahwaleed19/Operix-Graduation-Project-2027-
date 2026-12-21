"""
app/services/notification_delivery_service.py
Idempotent notification delivery engine with retry policy, SMTP/Resend email,
Telegram Bot API, Dashboard in-app channel, and failure/abandonment handling.
"""
from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import SessionLocal, set_tenant_context
from ..models.enums import AlertStatus, DeliveryStatus, NotificationChannel
from ..models.incidents import Alert, AlertDelivery, NotificationTarget
from .email_service import EmailService

logger = logging.getLogger(__name__)


class NotificationDeliveryService:
    """Processes queued/failed AlertDelivery rows idempotently with bounded retries."""

    @staticmethod
    def _send_telegram(chat_id: str, text: str) -> Tuple[bool, Optional[str], Optional[str]]:
        token = (settings.TELEGRAM_BOT_TOKEN or "").strip()
        if not token:
            return False, None, "Telegram bot token (TELEGRAM_BOT_TOKEN) is not configured."
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            resp = httpx.post(
                url,
                json={"chat_id": chat_id, "text": text},
                timeout=10.0,
            )
            if 200 <= resp.status_code < 300:
                data = resp.json()
                msg_id = str(data.get("result", {}).get("message_id", "ok"))
                return True, f"tg:{msg_id}", None
            safe_body = (resp.text or "")[:200].replace(token, "[REDACTED]")
            return False, None, f"Telegram API HTTP {resp.status_code}: {safe_body}"
        except Exception as exc:
            safe_err = str(exc).replace(token, "[REDACTED]")
            return False, None, f"Telegram transport error: {safe_err}"

    @staticmethod
    def _send_email(address: str, alert: Alert) -> Tuple[bool, Optional[str], Optional[str]]:
        if not EmailService.is_configured():
            return False, None, "Email delivery is not configured (set RESEND_API_KEY or SMTP settings)."
        subject = f"[Operix Alert · {alert.severity.value.upper()}] {alert.message[:80]}"
        body = (
            f"Operix Safety Alert\n\n"
            f"Severity: {alert.severity.value.upper()}\n"
            f"Message: {alert.message}\n"
            f"Alert ID: {alert.id}\n"
            f"Incident ID: {alert.incident_id}\n"
            f"Created At: {alert.created_at.isoformat()}\n"
        )
        ok = EmailService.send_email(to_email=address, subject=subject, text_body=body)
        if ok:
            return True, f"email:{alert.id.hex[:12]}", None
        return False, None, "EmailService failed to deliver notification."

    @classmethod
    def _dispatch_channel(
        cls,
        *,
        channel: NotificationChannel,
        address: str,
        alert: Alert,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        if channel == NotificationChannel.DASHBOARD:
            return True, f"ws_dashboard:{alert.id.hex[:12]}", None
        if channel == NotificationChannel.EMAIL:
            return cls._send_email(address, alert)
        if channel == NotificationChannel.TELEGRAM:
            msg = f"[Operix {alert.severity.value.upper()}] {alert.message} (Alert {str(alert.id)[:8]})"
            return cls._send_telegram(address, msg)
        return False, None, f"Channel '{channel.value}' external gateway is not configured."

    @classmethod
    def process_delivery(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        delivery: AlertDelivery,
        max_retries: Optional[int] = None,
    ) -> AlertDelivery:
        """Process a single AlertDelivery idempotently and update parent Alert.status."""
        if delivery.status in (DeliveryStatus.SENT, DeliveryStatus.ABANDONED):
            return delivery

        limit = max_retries if max_retries is not None else settings.NOTIFICATION_MAX_RETRIES
        now = datetime.now(timezone.utc)

        alert = db.execute(
            select(Alert).where(
                Alert.factory_id == factory_id,
                Alert.id == delivery.alert_id,
            )
        ).scalar_one_or_none()
        if alert is None:
            delivery.status = DeliveryStatus.ABANDONED
            delivery.error_detail = "Parent alert not found."
            delivery.last_attempt_at = now
            db.flush()
            return delivery

        address = ""
        if delivery.target_id is not None:
            target = db.execute(
                select(NotificationTarget).where(
                    NotificationTarget.factory_id == factory_id,
                    NotificationTarget.id == delivery.target_id,
                )
            ).scalar_one_or_none()
            if target is not None:
                address = target.address

        delivery.attempt_count = int(delivery.attempt_count or 0) + 1
        delivery.last_attempt_at = now

        ok, provider_ref, err = cls._dispatch_channel(
            channel=delivery.channel,
            address=address,
            alert=alert,
        )
        if ok:
            delivery.status = DeliveryStatus.SENT
            delivery.sent_at = now
            delivery.provider_ref = provider_ref
            delivery.error_detail = None
        else:
            delivery.error_detail = err
            if delivery.attempt_count >= limit:
                delivery.status = DeliveryStatus.ABANDONED
            else:
                delivery.status = DeliveryStatus.FAILED
        db.flush()

        # Recompute parent Alert delivery status cleanly
        siblings = (
            db.execute(
                select(AlertDelivery).where(
                    AlertDelivery.factory_id == factory_id,
                    AlertDelivery.alert_id == alert.id,
                )
            )
            .scalars()
            .all()
        )
        if siblings:
            statuses = {s.status for s in siblings}
            if DeliveryStatus.SENT in statuses and DeliveryStatus.QUEUED not in statuses:
                alert.status = AlertStatus.DISPATCHED
                if alert.dispatched_at is None:
                    alert.dispatched_at = now
            elif statuses.issubset({DeliveryStatus.FAILED, DeliveryStatus.ABANDONED}):
                alert.status = AlertStatus.FAILED
            db.flush()

        return delivery

    @classmethod
    def dispatch_pending_for_factory(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        alert_id: Optional[uuid.UUID] = None,
        max_retries: Optional[int] = None,
        limit: int = 50,
    ) -> Dict[str, int]:
        """Dispatch queued/retryable deliveries for one factory inside caller's RLS transaction."""
        filters = [
            AlertDelivery.factory_id == factory_id,
            AlertDelivery.status.in_([DeliveryStatus.QUEUED, DeliveryStatus.FAILED]),
        ]
        if alert_id is not None:
            filters.append(AlertDelivery.alert_id == alert_id)

        rows = (
            db.execute(
                select(AlertDelivery)
                .where(*filters)
                .order_by(AlertDelivery.created_at.asc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
        summary = {"processed": 0, "sent": 0, "failed": 0, "abandoned": 0}
        for row in rows:
            cls.process_delivery(db, factory_id=factory_id, delivery=row, max_retries=max_retries)
            summary["processed"] += 1
            if row.status == DeliveryStatus.SENT:
                summary["sent"] += 1
            elif row.status == DeliveryStatus.ABANDONED:
                summary["abandoned"] += 1
            elif row.status == DeliveryStatus.FAILED:
                summary["failed"] += 1
        return summary

    @classmethod
    def run_background_dispatch(
        cls,
        factory_id: uuid.UUID,
        alert_id: Optional[uuid.UUID] = None,
        session_factory: Optional[Callable[[], Session]] = None,
    ) -> Dict[str, int]:
        """Independent background worker entry point owning its own DB session and RLS context."""
        maker = session_factory or SessionLocal
        db = maker()
        try:
            set_tenant_context(db, factory_id=factory_id)
            summary = cls.dispatch_pending_for_factory(db, factory_id=factory_id, alert_id=alert_id)
            db.commit()
            return summary
        except Exception as exc:
            db.rollback()
            logger.error("Background notification dispatch failed for factory=%s: %s", factory_id, exc)
            return {"processed": 0, "sent": 0, "failed": 0, "abandoned": 0}
        finally:
            db.close()
