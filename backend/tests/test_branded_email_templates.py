"""Verify branded Operix HTML email templates and full registration -> admin approval -> activation email lifecycle."""
from datetime import datetime, timezone
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient

from app.core.database import SessionLocal, set_tenant_context
from app.core.security import create_access_token, hash_password
from app.models.enums import FactoryStatus, UserStatus
from app.models.tenant import Factory, FactoryMembership, Role, User
from app.services.email_service import EmailService


def _seed_factory_and_admin():
    db = SessionLocal()
    try:
        fid = uuid.uuid4()
        uid = uuid.uuid4()
        set_tenant_context(db, factory_id=fid, user_id=uid)

        role = db.query(Role).filter(Role.code == "factory_admin").first()
        if not role:
            role = Role(code="factory_admin", name="Factory Administrator")
            db.add(role)
            db.flush()
        sup_role = db.query(Role).filter(Role.code == "safety_supervisor").first()
        if not sup_role:
            sup_role = Role(code="safety_supervisor", name="Safety Supervisor")
            db.add(sup_role)
            db.flush()

        factory = Factory(
            id=fid,
            name="Plant 1 - Menoufia",
            slug=f"email-test-{uuid.uuid4().hex[:6]}",
            status=FactoryStatus.ACTIVE,
        )
        db.add(factory)
        admin = User(
            id=uid,
            email=f"admin_{uuid.uuid4().hex[:6]}@operix.test",
            password_hash=hash_password("AdminPass123!"),
            full_name="Abdallah Waleed",
            status=UserStatus.ACTIVE,
            activated_at=datetime.now(timezone.utc),
        )
        db.add(admin)
        db.flush()
        db.add(FactoryMembership(factory_id=fid, user_id=uid, role_id=role.id, is_active=True))
        db.commit()
        token = create_access_token({"sub": str(uid), "factory_id": str(fid), "role": "factory_admin", "email": admin.email})
        return fid, admin.email, {"Authorization": f"Bearer {token}", "X-Factory-Id": str(fid)}
    finally:
        db.close()


def test_branded_email_html_contains_logo_palette_and_escapes_xss():
    pending_html = EmailService.build_registration_pending_html(
        full_name="Ahmed <script>alert(1)</script>",
        user_email="ahmed@plant.com",
        role_name="Safety Supervisor",
        factory_name="Plant 1 - Menoufia",
    )
    assert "operix-email-logo.png" in pending_html
    assert "Congratulations" in pending_html
    assert "Pending Administrator Approval" in pending_html
    assert "<script>" not in pending_html
    assert "&lt;script&gt;" in pending_html

    admin_html = EmailService.build_admin_approval_html(
        applicant_name="Ahmed Hassan",
        applicant_email="ahmed@plant.com",
        role_name="Safety Supervisor",
        factory_name="Plant 1 - Menoufia",
    )
    assert "operix-email-logo.png" in admin_html
    assert "/settings/users" in admin_html
    assert "Review &amp; Approve User" in admin_html

    active_html = EmailService.build_account_approved_html(
        full_name="Ahmed Hassan",
        role_name="Safety Supervisor",
        factory_name="Plant 1 - Menoufia",
    )
    assert "operix-email-logo.png" in active_html
    assert "Now Active" in active_html
    assert "/login" in active_html
    assert "Sign In to Operix Platform" in active_html

    alert_html = EmailService.build_safety_alert_html(
        severity="critical",
        message="fall detected (severity=critical)",
        alert_id="alert-1234567890",
        incident_id="inc-1234567890",
        created_at="2026-12-30T01:17:26Z",
    )
    assert "operix-email-logo.png" in alert_html
    assert "CRITICAL" in alert_html
    assert "/alerts" in alert_html


def test_register_and_admin_approve_triggers_all_three_branded_emails(client: TestClient):
    factory_id, admin_email, admin_headers = _seed_factory_and_admin()
    new_email = f"worker_{uuid.uuid4().hex[:8]}@factory.com"
    sent_calls = []

    def _fake_send(to_email, subject, text_body, html_body=None):
        sent_calls.append({"to": to_email, "subject": subject, "text": text_body, "html": html_body or ""})
        return True

    with patch.object(EmailService, "send_email", side_effect=_fake_send):
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Omar Khaled",
                "email": new_email,
                "password": "StrongPassword123!",
                "role_code": "safety_supervisor",
                "factory_id": str(factory_id),
            },
        )
        assert reg.status_code == 201, reg.text
        user_id = reg.json()["data"]["user_id"]

        # Both Admin Approval Request AND User Congratulations Pending email must fire
        assert len(sent_calls) == 2
        admin_mail = next(c for c in sent_calls if isinstance(c["to"], list) and admin_email in c["to"])
        user_pending = next(c for c in sent_calls if c["to"] == new_email)

        assert "approval request" in admin_mail["subject"].lower()
        assert "operix-email-logo.png" in admin_mail["html"]
        assert "pending approval" in user_pending["subject"].lower()
        assert "Congratulations" in user_pending["html"]
        assert "operix-email-logo.png" in user_pending["html"]

        sent_calls.clear()

        # Admin approves the user -> triggers Account Active email with direct login button
        upd = client.patch(
            f"/api/v1/users/{user_id}",
            headers=admin_headers,
            json={"status": "active", "membership_active": True},
        )
        assert upd.status_code == 200, upd.text
        assert len(sent_calls) == 1
        active_mail = sent_calls[0]
        assert active_mail["to"] == new_email
        assert "active" in active_mail["subject"].lower()
        assert "Sign In to Operix Platform" in active_mail["html"]
        assert "/login" in active_mail["html"]


def test_email_webhook_transport_delivers_and_rejects_html_login_pages(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "EMAIL_WEBHOOK_URL", "https://script.google.com/macros/s/demo/exec")
    monkeypatch.setattr(settings, "EMAIL_WEBHOOK_SECRET", "super-secret-token")
    monkeypatch.setattr(settings, "RESEND_API_KEY", None)
    monkeypatch.setattr(settings, "SMTP_USER", None)
    monkeypatch.setattr(settings, "SMTP_PASSWORD", None)

    captured = {}

    class _FakeResp:
        def __init__(self, status_code, payload=None, text=""):
            self.status_code = status_code
            self._payload = payload
            self.text = text

        def json(self):
            if self._payload is None:
                raise ValueError("not json")
            return self._payload

    class _FakeClient:
        def __init__(self, resp):
            self._resp = resp

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["json"] = json
            return self._resp

    with patch("app.services.email_service.httpx.Client", return_value=_FakeClient(_FakeResp(200, {"ok": True}))):
        ok = EmailService.send_email("hashem@gmail.com", "Test Subject", "Plain text", "<h1>HTML</h1>")
        assert ok is True
        assert captured["url"] == "https://script.google.com/macros/s/demo/exec"
        assert captured["json"]["secret"] == "super-secret-token"
        assert captured["json"]["to"] == "hashem@gmail.com"
        assert captured["json"]["html"] == "<h1>HTML</h1>"

    # If Google Apps Script wasn't set to "Anyone", it returns HTTP 200 HTML Sign-In page -> must return False!
    with patch("app.services.email_service.httpx.Client", return_value=_FakeClient(_FakeResp(200, None, "<html>Sign in</html>"))):
        ok = EmailService.send_email("hashem@gmail.com", "Test Subject", "Plain text", "<h1>HTML</h1>")
        assert ok is False
