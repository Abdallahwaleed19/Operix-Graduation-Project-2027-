/**
 * Operix Gmail HTTPS Email Relay (Google Apps Script Web App)
 *
 * Why this exists:
 *   - Hugging Face Spaces blocks outbound SMTP ports (25/465/587).
 *   - Resend free sandbox restricts recipients to the account owner without a paid domain.
 *   - Deploying this 35-line script under your Gmail account exposes a private HTTPS (port 443)
 *     endpoint that sends Operix's branded dark HTML emails directly through Google's own
 *     authenticated Gmail servers (full SPF/DKIM/DMARC, zero credit card, delivers to ANY recipient).
 *
 * Deployment steps (script.google.com):
 *   1. Paste this script into Code.gs and set EXPECTED_SECRET (or store EMAIL_WEBHOOK_SECRET
 *      in Project Settings -> Script Properties).
 *   2. Click Deploy -> New deployment -> Type: Web app.
 *   3. Execute as: Me | Who has access: Anyone -> Deploy -> Authorize Gmail access.
 *   4. Copy the Web App URL into Hugging Face Space Secret: EMAIL_WEBHOOK_URL
 *      and the matching secret into Hugging Face Space Secret: EMAIL_WEBHOOK_SECRET.
 */

function doPost(e) {
  try {
    var raw = (e && e.postData && e.postData.contents) ? e.postData.contents : "{}";
    var data = JSON.parse(raw);

    var expectedSecret = PropertiesService.getScriptProperties().getProperty("EMAIL_WEBHOOK_SECRET") || "";
    if (expectedSecret && data.secret !== expectedSecret) {
      return _jsonResponse({ ok: false, error: "unauthorized" });
    }

    var recipients = Array.isArray(data.recipients) && data.recipients.length
      ? data.recipients.join(",")
      : String(data.to || "").trim();

    if (!recipients) {
      return _jsonResponse({ ok: false, error: "missing_recipient" });
    }

    var subject = String(data.subject || "Operix Notification");
    var textBody = String(data.text || "");
    var htmlBody = String(data.html || "");
    var senderName = String(data.sender_name || "Operix Platform");

    var options = { name: senderName };
    if (htmlBody) {
      options.htmlBody = htmlBody;
    }

    MailApp.sendEmail(recipients, subject, textBody || "Please view this message in an HTML-capable email client.", options);

    return _jsonResponse({
      ok: true,
      status: "ok",
      recipients: recipients,
      remainingDailyQuota: MailApp.getRemainingDailyQuota()
    });
  } catch (err) {
    return _jsonResponse({ ok: false, error: String(err) });
  }
}

function doGet() {
  return _jsonResponse({
    ok: true,
    service: "operix-gmail-webhook",
    remainingDailyQuota: MailApp.getRemainingDailyQuota()
  });
}

function _jsonResponse(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
