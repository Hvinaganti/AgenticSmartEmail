import logging
import os
import shutil
from base64 import urlsafe_b64decode, urlsafe_b64encode
from email import policy
from email.mime.text import MIMEText
from email.parser import BytesParser
from email.utils import parseaddr

ATTACHMENTS_DIR = os.getenv("ATTACHMENTS_DIR", "attachments")
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

REPLY_TEMPLATES = {
    "Schedule meeting": "meetings_reply.txt",
    "Reschedule meeting": "meetings_reply.txt",
    "Cancel meeting": "meetings_reply.txt",
    "Policy inquiry": "policy_reply.txt",
}
DEFAULT_TEMPLATE = "other_reply.txt"


def extract_latest_email_content(email_body):
    """Drop quoted replies/forwards so only the newest message in a thread is kept."""
    latest_lines = []
    for line in email_body.splitlines():
        stripped = line.strip().lower()
        if stripped.startswith((">", "---------- forwarded message")):
            break
        if stripped.startswith("on ") and stripped.endswith("wrote:"):
            break
        latest_lines.append(line)
    return "\n".join(latest_lines).strip()


def _decode(part):
    payload = part.get_payload(decode=True) or b""
    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")


def _reset_attachments_dir():
    shutil.rmtree(ATTACHMENTS_DIR, ignore_errors=True)
    os.makedirs(ATTACHMENTS_DIR, exist_ok=True)


def get_unread_emails(service, max_results=10):
    """Return the IDs of unread emails in the inbox, oldest first."""
    results = service.users().messages().list(
        userId="me", labelIds=["INBOX", "UNREAD"], maxResults=max_results
    ).execute()
    return [m["id"] for m in reversed(results.get("messages", []))]


def get_email(service, message_id):
    """Fetch an email, save its attachments to ATTACHMENTS_DIR and return its details."""
    message = service.users().messages().get(userId="me", id=message_id, format="raw").execute()
    msg = BytesParser(policy=policy.default).parsebytes(urlsafe_b64decode(message["raw"]))

    _reset_attachments_dir()

    plain, html, attachments = "", "", []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.is_multipart():
            continue

        filename = part.get_filename()
        if filename or part.get_content_disposition() == "attachment":
            if filename:
                file_path = os.path.join(ATTACHMENTS_DIR, os.path.basename(filename))
                with open(file_path, "wb") as f:
                    f.write(part.get_payload(decode=True) or b"")
                attachments.append({"filename": filename, "file_path": file_path})
        elif part.get_content_type() == "text/plain":
            plain += _decode(part) + "\n"
        elif part.get_content_type() == "text/html":
            html += _decode(part) + "\n"

    return {
        "id": message_id,
        "thread_id": message.get("threadId"),
        "message_id": msg.get("Message-ID"),
        "from": msg.get("From", ""),
        "to": msg.get("To", ""),
        "cc": msg.get("Cc", ""),
        "subject": msg.get("Subject", ""),
        "date": msg.get("Date", ""),
        "body": extract_latest_email_content(plain or html),
        "attachments": attachments,
    }


def mark_as_read(service, message_id):
    service.users().messages().modify(
        userId="me", id=message_id, body={"removeLabelIds": ["UNREAD"]}
    ).execute()


def build_reply_body(email, reply_body, intent):
    template_name = REPLY_TEMPLATES.get(intent, DEFAULT_TEMPLATE)
    with open(os.path.join(TEMPLATES_DIR, template_name), encoding="utf-8") as f:
        template = f.read()

    sender_name, sender_address = parseaddr(email["from"])
    recipient_name, recipient_address = parseaddr(email["to"])
    return template.format(
        original_sender=sender_name or sender_address,
        original_recipient=recipient_name or recipient_address,
        reply_body=reply_body,
    )


def send_email_reply(service, email, reply_body, intent):
    """Reply to the sender in the same Gmail thread."""
    try:
        message = MIMEText(build_reply_body(email, reply_body, intent), "plain")
        message["To"] = email["from"]
        subject = email["subject"]
        message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        if email.get("message_id"):
            message["In-Reply-To"] = email["message_id"]
            message["References"] = email["message_id"]

        body = {"raw": urlsafe_b64encode(message.as_bytes()).decode()}
        if email.get("thread_id"):
            body["threadId"] = email["thread_id"]

        sent = service.users().messages().send(userId="me", body=body).execute()
        logging.info(f"Reply sent to {email['from']}")
        return sent
    except Exception as e:
        logging.error(f"Failed to send reply: {e}")
        return None
