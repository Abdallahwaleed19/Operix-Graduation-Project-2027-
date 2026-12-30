"""
app/services/email_service.py
Branded transactional email delivery service for Operix:
  - User self-registration confirmation ("Congratulations — Pending Admin Approval")
  - Administrator account approval alert (delivered to factory admin Gmail/email)
  - Account activation confirmation ("Account Active — Sign In to Operix")
  - Administrator invitations, password resets, and real-time safety alert emails

All HTML templates use Gmail-safe table layouts, inline CSS, XSS escaping,
and the official Operix cyan-emerald dark industrial palette & logo.
Supports Resend HTTPS API (recommended for cloud production) and SMTP fallback.
Never logs invitation tokens or secrets.
"""
from email.message import EmailMessage
from html import escape
import logging
import smtplib
from typing import Iterable, Sequence

import httpx

from ..core.config import settings

logger = logging.getLogger(__name__)

_RESEND_API_URL = "https://api.resend.com/emails"


def _email_logo_url(logo_url: str | None = None) -> str:
    if logo_url:
        return logo_url
    base = settings.FRONTEND_APP_URL.rstrip("/")
    return f"{base}/operix-email-logo.png"


def _render_branded_email(
    *,
    preheader: str,
    badge_text: str,
    badge_color: str = "#14D9A0",
    badge_bg: str = "#072A2B",
    headline: str,
    greeting: str,
    intro_html: str,
    info_rows: Sequence[tuple[str, str]] = (),
    steps: Sequence[tuple[str, str, str]] = (),  # (icon, label, state: done|active|pending)
    cta_label: str | None = None,
    cta_url: str | None = None,
    cta_accent: str = "#14D9A0",
    note_html: str = "",
    logo_url: str | None = None,
) -> str:
    """Render a Gmail-compatible dark industrial Operix HTML email template."""
    logo = escape(_email_logo_url(logo_url), quote=True)
    safe_preheader = escape(preheader)
    safe_badge = escape(badge_text)
    safe_headline = escape(headline)
    safe_greeting = escape(greeting)

    # Optional structured key-value metadata panel
    info_block = ""
    if info_rows:
        rows_html = []
        for idx, (k, v) in enumerate(info_rows):
            border_top = "border-top:1px solid #162B45;" if idx > 0 else ""
            rows_html.append(
                f'<tr>'
                f'<td style="padding:10px 14px;{border_top}color:#7F98B2;font-size:12px;font-weight:700;'
                f'letter-spacing:0.6px;text-transform:uppercase;width:38%;vertical-align:top;">{escape(k)}</td>'
                f'<td style="padding:10px 14px;{border_top}color:#F4F9FF;font-size:13.5px;font-weight:600;'
                f'text-align:right;vertical-align:top;word-break:break-word;">{escape(v)}</td>'
                f'</tr>'
            )
        info_block = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="margin:18px 0;background-color:#06111F;border:1px solid #1A3352;border-radius:12px;'
            'border-collapse:separate;overflow:hidden;">'
            + "".join(rows_html)
            + "</table>"
        )

    # Optional visual 3-step lifecycle tracker
    steps_block = ""
    if steps:
        cols = []
        col_w = f"{100 // max(len(steps), 1)}%"
        for icon, lbl, state in steps:
            if state == "done":
                pill_bg, pill_bd, pill_fg, lbl_col = "#06362B", "#14D9A0", "#34D399", "#ECFDF5"
            elif state == "active":
                pill_bg, pill_bd, pill_fg, lbl_col = "#0A2A3D", "#22D3EE", "#22D3EE", "#E0F2FE"
            else:
                pill_bg, pill_bd, pill_fg, lbl_col = "#0D1A2B", "#263B54", "#64748B", "#7F98B2"
            cols.append(
                f'<td width="{col_w}" align="center" style="padding:8px 4px;vertical-align:top;">'
                f'<div style="display:inline-block;width:30px;height:30px;line-height:30px;border-radius:50%;'
                f'background-color:{pill_bg};border:1.5px solid {pill_bd};color:{pill_fg};'
                f'font-size:13px;font-weight:800;text-align:center;">{escape(icon)}</div>'
                f'<div style="margin-top:6px;font-size:11px;font-weight:700;color:{lbl_col};line-height:1.3;">'
                f'{escape(lbl)}</div>'
                f'</td>'
            )
        steps_block = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="margin:18px 0 6px 0;background-color:#071525;border:1px solid #16304C;border-radius:12px;">'
            '<tr>' + "".join(cols) + '</tr></table>'
        )

    # Optional primary CTA button + fallback link
    cta_block = ""
    if cta_label and cta_url:
        safe_url = escape(cta_url, quote=True)
        safe_cta = escape(cta_label)
        btn_fg = "#04111D" if cta_accent != "#EF4444" else "#FFFFFF"
        cta_block = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:24px 0 14px 0;">'
            '<tr><td align="center">'
            f'<a href="{safe_url}" target="_blank" '
            f'style="display:inline-block;background-color:{cta_accent};'
            f'background-image:linear-gradient(135deg,#22D3EE 0%,{cta_accent} 100%);'
            f'color:{btn_fg};font-family:\'Segoe UI\',Arial,sans-serif;font-size:14.5px;font-weight:800;'
            f'text-decoration:none;padding:13px 30px;border-radius:10px;letter-spacing:0.3px;'
            f'box-shadow:0 8px 22px rgba(20,217,160,0.28);">{safe_cta}</a>'
            '</td></tr></table>'
            f'<p style="margin:0 0 8px 0;text-align:center;font-size:11.5px;color:#6E88A4;line-height:1.5;">'
            f'Or open directly: <a href="{safe_url}" style="color:#22D3EE;text-decoration:underline;'
            f'word-break:break-all;">{safe_url}</a></p>'
        )

    note_block = ""
    if note_html:
        note_block = (
            '<div style="margin-top:16px;padding:12px 14px;background-color:#071422;'
            'border-left:3px solid #22D3EE;border-radius:6px;font-size:12px;color:#9DB4C9;line-height:1.6;">'
            f'{note_html}</div>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{safe_headline}</title>
</head>
<body style="margin:0;padding:0;background-color:#040A14;font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#E2EEF8;-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">{safe_preheader}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#040A14;padding:28px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background-color:#091626;border:1px solid #1A3352;border-radius:18px;overflow:hidden;box-shadow:0 20px 50px rgba(0,0,0,0.55);">
          <!-- Top Cyan-to-Emerald Brand Accent Strip -->
          <tr>
            <td style="height:4px;background-color:#14D9A0;background-image:linear-gradient(90deg,#22D3EE 0%,#14D9A0 55%,#10B981 100%);font-size:0;line-height:0;">&nbsp;</td>
          </tr>
          <!-- Branded Logo Header -->
          <tr>
            <td align="center" style="padding:26px 28px 18px 28px;background-color:#06111F;border-bottom:1px solid #152B44;">
              <table role="presentation" cellpadding="0" cellspacing="0">
                <tr>
                  <td align="center">
                    <div style="display:inline-block;background-color:#FFFFFF;border:2px solid #22D3EE;border-radius:18px;padding:6px;box-shadow:0 6px 22px rgba(34,211,238,0.22);">
                      <img src="{logo}" alt="Operix Industrial AI" width="84" height="84" style="display:block;width:84px;height:84px;border-radius:12px;object-fit:contain;" />
                    </div>
                  </td>
                </tr>
                <tr>
                  <td align="center" style="padding-top:12px;">
                    <div style="font-size:11px;font-weight:700;letter-spacing:2.2px;color:#22D3EE;text-transform:uppercase;">OPERIX INDUSTRIAL AI</div>
                    <div style="font-size:11px;color:#7F98B2;margin-top:2px;">Multi-Department Operations &amp; Safety Intelligence</div>
                  </td>
                </tr>
                <tr>
                  <td align="center" style="padding-top:14px;">
                    <span style="display:inline-block;padding:5px 14px;border-radius:999px;background-color:{badge_bg};border:1px solid {badge_color};color:{badge_color};font-size:11px;font-weight:800;letter-spacing:0.9px;text-transform:uppercase;">{safe_badge}</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <!-- Main Body -->
          <tr>
            <td style="padding:28px 30px 24px 30px;background-color:#091626;">
              <h1 style="margin:0 0 12px 0;font-size:22px;line-height:1.3;font-weight:800;color:#F4F9FF;text-align:center;">{safe_headline}</h1>
              <p style="margin:0 0 10px 0;font-size:14.5px;line-height:1.65;color:#E2EEF8;">{safe_greeting}</p>
              <div style="font-size:14px;line-height:1.68;color:#B8CDE0;">{intro_html}</div>
              {steps_block}
              {info_block}
              {cta_block}
              {note_block}
            </td>
          </tr>
          <!-- Footer -->
          <tr>
            <td align="center" style="padding:18px 26px 22px 26px;background-color:#050D19;border-top:1px solid #142840;">
              <div style="font-size:12px;font-weight:700;color:#93AEC8;">Operix — Industrial Operations &amp; AI Safety Platform</div>
              <div style="font-size:11px;color:#627C97;margin-top:4px;line-height:1.5;">
                Menoufia National University · Faculty of Computers &amp; Artificial Intelligence<br/>
                Protected by PostgreSQL FORCE RLS, RBAC &amp; SHA-256 Evidence Integrity
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


class EmailService:
    """Sends branded transactional emails via HTTPS Webhook (e.g., Google Apps Script Gmail bridge), Resend API, or SMTP."""

    @staticmethod
    def is_webhook_configured() -> bool:
        return bool(settings.EMAIL_WEBHOOK_URL)

    @staticmethod
    def is_resend_configured() -> bool:
        return bool(settings.RESEND_API_KEY)

    @staticmethod
    def is_smtp_configured() -> bool:
        return bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)

    @staticmethod
    def is_configured() -> bool:
        return (
            EmailService.is_webhook_configured()
            or EmailService.is_resend_configured()
            or EmailService.is_smtp_configured()
        )

    @staticmethod
    def send_email(
        to_email: str | Iterable[str],
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> bool:
        recipients = [to_email] if isinstance(to_email, str) else [e for e in to_email if e]
        if not recipients:
            return False

        attempted = False

        # 1. Prefer HTTPS Email Webhook (e.g. Google Apps Script MailApp bridge — works over port 443 on HF Spaces
        #    and delivers via authenticated Gmail to ANY recipient without a custom domain)
        if EmailService.is_webhook_configured():
            attempted = True
            webhook_payload = {
                "secret": settings.EMAIL_WEBHOOK_SECRET or "",
                "to": ", ".join(recipients),
                "recipients": recipients,
                "subject": subject,
                "text": text_body,
                "html": html_body or "",
                "sender_name": "Operix Platform",
            }
            try:
                with httpx.Client(follow_redirects=True, timeout=20.0) as client:
                    resp = client.post(
                        settings.EMAIL_WEBHOOK_URL,
                        json=webhook_payload,
                        headers={"Content-Type": "application/json"},
                    )
                if 200 <= resp.status_code < 300:
                    try:
                        data = resp.json()
                    except Exception:
                        data = None
                    if isinstance(data, dict) and (data.get("ok") is True or data.get("status") in ("ok", "success")):
                        logger.info(
                            "Email '%s' delivered via HTTPS Email Webhook to %d recipient(s).",
                            subject,
                            len(recipients),
                        )
                        return True
                    logger.error(
                        "HTTPS Email Webhook returned unexpected payload (HTTP %s) for '%s': %s",
                        resp.status_code,
                        subject,
                        resp.text[:300],
                    )
                else:
                    logger.error(
                        "HTTPS Email Webhook returned HTTP %s for '%s': %s",
                        resp.status_code,
                        subject,
                        resp.text[:300],
                    )
            except Exception as exc:
                logger.error("Failed to send email '%s' via HTTPS Email Webhook: %s", subject, exc)

        # 2. Try Resend HTTPS API when RESEND_API_KEY is configured
        if EmailService.is_resend_configured():
            attempted = True
            sender = settings.RESEND_FROM_EMAIL or settings.SMTP_FROM_EMAIL or "onboarding@resend.dev"
            payload: dict = {
                "from": f"Operix Platform <{sender}>",
                "to": recipients,
                "subject": subject,
                "text": text_body,
            }
            if html_body:
                payload["html"] = html_body
            try:
                resp = httpx.post(
                    _RESEND_API_URL,
                    headers={
                        "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=15.0,
                )
                if 200 <= resp.status_code < 300:
                    logger.info("Email '%s' delivered via Resend to %d recipient(s).", subject, len(recipients))
                    return True
                logger.error(
                    "Resend API returned HTTP %s for '%s': %s",
                    resp.status_code,
                    subject,
                    resp.text[:300],
                )
            except Exception as exc:
                logger.error("Failed to send email '%s' via Resend: %s", subject, exc)

        # 3. Fallback to SMTP when configured (supports both port 465 SSL and port 587 STARTTLS)
        if EmailService.is_smtp_configured():
            attempted = True
            sender = settings.SMTP_FROM_EMAIL or settings.SMTP_USER
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"Operix Platform <{sender}>"
            msg["To"] = ", ".join(recipients)
            msg.set_content(text_body)
            if html_body:
                msg.add_alternative(html_body, subtype="html")

            try:
                if int(settings.SMTP_PORT) == 465:
                    with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                        server.send_message(msg)
                else:
                    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                        if settings.SMTP_USE_TLS:
                            server.starttls()
                        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                        server.send_message(msg)
                logger.info("Email '%s' delivered via SMTP to %d recipient(s).", subject, len(recipients))
                return True
            except Exception as exc:
                logger.error("Failed to send email '%s' via SMTP: %s", subject, exc)
                return False

        if not attempted:
            logger.warning(
                "Email provider is not configured (set EMAIL_WEBHOOK_URL, RESEND_API_KEY, or SMTP_USER/SMTP_PASSWORD). "
                "Skipping email '%s' to %d recipient(s).",
                subject,
                len(recipients),
            )
        return False

    # ── Template Builders (reusable for live delivery & QA previews) ─────────

    @staticmethod
    def build_registration_pending_html(
        *,
        full_name: str,
        user_email: str,
        role_name: str,
        factory_name: str,
        logo_url: str | None = None,
    ) -> str:
        login_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/login"
        return _render_branded_email(
            preheader=f"Congratulations {full_name}! Your Operix account request for {factory_name} is awaiting admin approval.",
            badge_text="🎉 Congratulations · Pending Approval",
            badge_color="#22D3EE",
            badge_bg="#072235",
            headline="Welcome to Operix — Account Created!",
            greeting=f"Congratulations, {full_name}!",
            intro_html=(
                f"Your registration for <strong style='color:#F4F9FF;'>{escape(factory_name)}</strong> has been "
                f"submitted successfully. To protect factory telemetry under Role-Based Access Control (RBAC), "
                f"your workspace administrator is currently reviewing your access request."
            ),
            steps=[
                ("✓", "Account Created", "done"),
                ("2", "Admin Approval", "active"),
                ("3", "Instant Access", "pending"),
            ],
            info_rows=[
                ("Full Name", full_name),
                ("Registered Email", user_email),
                ("Factory Workspace", factory_name),
                ("Requested Role", role_name),
                ("Account Status", "Pending Administrator Approval"),
            ],
            cta_label="Visit Operix Portal →",
            cta_url=login_url,
            cta_accent="#22D3EE",
            note_html=(
                "<strong>What happens next?</strong> As soon as your Factory Administrator clicks "
                "<strong>Approve</strong>, you will immediately receive an <strong>Account Activated</strong> "
                "email with a direct button to sign in to your dashboard."
            ),
            logo_url=logo_url,
        )

    @staticmethod
    def build_admin_approval_html(
        *,
        applicant_name: str,
        applicant_email: str,
        role_name: str,
        factory_name: str,
        logo_url: str | None = None,
    ) -> str:
        review_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/settings/users"
        return _render_branded_email(
            preheader=f"Action required: {applicant_name} ({role_name}) is awaiting approval on {factory_name}.",
            badge_text="⚡ Admin Action Required",
            badge_color="#F59E0B",
            badge_bg="#2B1E07",
            headline="New Account Approval Request",
            greeting="Hello Factory Administrator,",
            intro_html=(
                f"A new team member has just registered for <strong style='color:#F4F9FF;'>{escape(factory_name)}</strong> "
                f"and is waiting for your review before gaining access to live cameras, incidents, and safety analytics."
            ),
            info_rows=[
                ("Applicant Name", applicant_name),
                ("Work Email", applicant_email),
                ("Requested Role", role_name),
                ("Target Factory", factory_name),
                ("Current Status", "Waiting for Admin Approval"),
            ],
            cta_label="Review & Approve User →",
            cta_url=review_url,
            cta_accent="#14D9A0",
            note_html=(
                "Once approved in <strong>Settings → Users &amp; Roles</strong>, Operix automatically emails "
                f"<strong>{escape(applicant_name)}</strong> confirming that their account is active and ready to sign in."
            ),
            logo_url=logo_url,
        )

    @staticmethod
    def build_account_approved_html(
        *,
        full_name: str,
        role_name: str,
        factory_name: str,
        logo_url: str | None = None,
    ) -> str:
        login_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/login"
        return _render_branded_email(
            preheader=f"Great news {full_name}! Your Operix account for {factory_name} is now active.",
            badge_text="✓ Account Active & Approved",
            badge_color="#34D399",
            badge_bg="#062E24",
            headline="Your Operix Account Is Now Active!",
            greeting=f"Congratulations, {full_name}!",
            intro_html=(
                f"Great news — your administrator has approved your access to "
                f"<strong style='color:#F4F9FF;'>{escape(factory_name)}</strong>. Your workspace permissions are "
                f"active and you can sign in immediately using the button below."
            ),
            steps=[
                ("✓", "Account Created", "done"),
                ("✓", "Admin Approved", "done"),
                ("✓", "Active & Ready", "done"),
            ],
            info_rows=[
                ("Member Name", full_name),
                ("Factory Workspace", factory_name),
                ("Assigned Role", role_name),
                ("Account Status", "Active ✓"),
            ],
            cta_label="Sign In to Operix Platform →",
            cta_url=login_url,
            cta_accent="#14D9A0",
            note_html=(
                "You now have live access to real-time WebRTC camera monitoring, safety alerts, "
                "analytics, and the bilingual Operix AI Assistant according to your assigned role."
            ),
            logo_url=logo_url,
        )

    @staticmethod
    def build_safety_alert_html(
        *,
        severity: str,
        message: str,
        alert_id: str,
        incident_id: str,
        created_at: str,
        logo_url: str | None = None,
    ) -> str:
        alerts_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/alerts"
        sev_upper = (severity or "HIGH").upper()
        is_crit = sev_upper in ("CRITICAL", "HIGH")
        return _render_branded_email(
            preheader=f"[Operix {sev_upper}] {message[:100]}",
            badge_text=f"🚨 Live Safety Alert · {sev_upper}",
            badge_color="#FB7185" if is_crit else "#F59E0B",
            badge_bg="#330E18" if is_crit else "#2B1E07",
            headline="Real-Time Factory Safety Alert",
            greeting="Attention Safety Operations Team,",
            intro_html=(
                f"The Operix AI Safety Engine detected an automated safety event requiring immediate attention: "
                f"<strong style='color:#F4F9FF;'>{escape(message)}</strong>"
            ),
            info_rows=[
                ("Severity", sev_upper),
                ("Alert Message", message),
                ("Alert Reference", alert_id[:12]),
                ("Linked Incident", incident_id[:12]),
                ("Detected At", created_at),
            ],
            cta_label="Open Alerts Console →",
            cta_url=alerts_url,
            cta_accent="#EF4444" if is_crit else "#14D9A0",
            note_html="Inspect live camera overlays, verify SHA-256 evidence, and acknowledge this alert inside the Operix Control Room.",
            logo_url=logo_url,
        )

    # ── Delivery Methods ─────────────────────────────────────────────────────

    @staticmethod
    def send_registration_pending_email(
        *,
        to_email: str,
        full_name: str,
        role_name: str,
        factory_name: str,
    ) -> bool:
        login_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/login"
        subject = f"Welcome to Operix — Your {factory_name} account is pending approval"
        text_body = (
            f"Congratulations {full_name}!\n\n"
            f"Your Operix account for {factory_name} (requested role: {role_name}) has been created "
            f"and is currently awaiting administrator approval.\n"
            f"As soon as an administrator approves your account, you will receive an activation email "
            f"with a direct link to sign in at: {login_url}\n\n"
            f"Operix Industrial AI Safety Platform"
        )
        html_body = EmailService.build_registration_pending_html(
            full_name=full_name,
            user_email=to_email,
            role_name=role_name,
            factory_name=factory_name,
        )
        return EmailService.send_email(to_email, subject, text_body, html_body)

    @staticmethod
    def send_invite_email(
        *,
        to_email: str,
        full_name: str,
        role_name: str,
        factory_name: str,
        invite_token: str | None = None,
    ) -> bool:
        base_url = settings.FRONTEND_APP_URL.rstrip("/")
        action_url = (
            f"{base_url}/accept-invite?token={invite_token}"
            if invite_token
            else f"{base_url}/login"
        )
        subject = f"You are invited to {factory_name} on Operix"
        text_body = (
            f"Hello {full_name},\n\n"
            f"You have been invited to join {factory_name} on Operix as {role_name}.\n"
            f"Set your password and activate your account at: {action_url}\n"
            f"This link expires in 7 days and can only be used once.\n\n"
            f"Operix Industrial AI Safety Platform"
        )
        html_body = _render_branded_email(
            preheader=f"You have been invited to join {factory_name} on Operix as {role_name}.",
            badge_text="✉ Workspace Invitation",
            badge_color="#22D3EE",
            badge_bg="#072235",
            headline=f"You're Invited to {factory_name}",
            greeting=f"Hello {full_name},",
            intro_html=(
                f"An administrator has invited you to join <strong style='color:#F4F9FF;'>{escape(factory_name)}</strong> "
                f"on the Operix Industrial AI Safety Platform as <strong style='color:#34D399;'>{escape(role_name)}</strong>."
            ),
            info_rows=[
                ("Invited Member", full_name),
                ("Factory Workspace", factory_name),
                ("Assigned Role", role_name),
                ("Link Validity", "Single-use · Expires in 7 days"),
            ],
            cta_label="Accept Invitation & Set Password →",
            cta_url=action_url,
            cta_accent="#14D9A0",
            note_html="This single-use link expires in 7 days. If you were not expecting this invitation, you may safely ignore this email.",
        )
        return EmailService.send_email(to_email, subject, text_body, html_body)

    @staticmethod
    def send_registration_request_to_admins(
        *,
        admin_emails: list[str],
        applicant_name: str,
        applicant_email: str,
        role_name: str,
        factory_name: str,
    ) -> bool:
        review_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/settings/users"
        subject = f"[Operix] New account approval request: {applicant_name}"
        text_body = (
            f"Hello Administrator,\n\n"
            f"A new user has requested an account on Operix ({factory_name}):\n"
            f"- Name: {applicant_name}\n"
            f"- Email: {applicant_email}\n"
            f"- Requested Role: {role_name}\n\n"
            f"Please review and approve or reject this request in Users & Roles:\n"
            f"{review_url}\n"
        )
        html_body = EmailService.build_admin_approval_html(
            applicant_name=applicant_name,
            applicant_email=applicant_email,
            role_name=role_name,
            factory_name=factory_name,
        )
        return EmailService.send_email(admin_emails, subject, text_body, html_body)

    @staticmethod
    def send_password_reset_email(
        *,
        to_email: str,
        full_name: str,
        reset_token: str,
    ) -> bool:
        base_url = settings.FRONTEND_APP_URL.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={reset_token}"
        subject = "Reset your Operix password"
        text_body = (
            f"Hello {full_name},\n\n"
            f"You requested a password reset for your Operix account.\n"
            f"Click the link below to set a new password:\n"
            f"{reset_url}\n\n"
            f"This link expires in 1 hour and can only be used once.\n"
            f"If you did not request this, you can safely ignore this email.\n\n"
            f"Operix Industrial AI Safety Platform"
        )
        html_body = _render_branded_email(
            preheader="Reset your Operix account password (single-use link, valid for 1 hour).",
            badge_text="🔐 Security · Password Reset",
            badge_color="#22D3EE",
            badge_bg="#072235",
            headline="Reset Your Operix Password",
            greeting=f"Hello {full_name},",
            intro_html="We received a request to reset the password for your Operix workspace account. Click the button below to choose a new secure password.",
            info_rows=[
                ("Account Holder", full_name),
                ("Link Expiration", "1 hour (single-use token)"),
            ],
            cta_label="Reset Password →",
            cta_url=reset_url,
            cta_accent="#22D3EE",
            note_html="If you did not request a password reset, you can safely ignore this email — your password will remain unchanged.",
        )
        return EmailService.send_email(to_email, subject, text_body, html_body)

    @staticmethod
    def send_account_approved_email(
        *,
        to_email: str,
        full_name: str,
        role_name: str,
        factory_name: str,
    ) -> bool:
        login_url = f"{settings.FRONTEND_APP_URL.rstrip('/')}/login"
        subject = f"Your Operix account for {factory_name} is now active!"
        text_body = (
            f"Congratulations {full_name}!\n\n"
            f"Your Operix account for {factory_name} ({role_name}) has been approved and is now active.\n"
            f"Sign in directly at: {login_url}\n\n"
            f"Operix Industrial AI Safety Platform"
        )
        html_body = EmailService.build_account_approved_html(
            full_name=full_name,
            role_name=role_name,
            factory_name=factory_name,
        )
        return EmailService.send_email(to_email, subject, text_body, html_body)

    @staticmethod
    def send_safety_alert_email(
        *,
        to_email: str,
        severity: str,
        message: str,
        alert_id: str,
        incident_id: str,
        created_at: str,
    ) -> bool:
        subject = f"[Operix Alert · {severity.upper()}] {message[:80]}"
        text_body = (
            f"Operix Safety Alert\n\n"
            f"Severity: {severity.upper()}\n"
            f"Message: {message}\n"
            f"Alert ID: {alert_id}\n"
            f"Incident ID: {incident_id}\n"
            f"Created At: {created_at}\n"
        )
        html_body = EmailService.build_safety_alert_html(
            severity=severity,
            message=message,
            alert_id=alert_id,
            incident_id=incident_id,
            created_at=created_at,
        )
        return EmailService.send_email(to_email, subject, text_body, html_body)
