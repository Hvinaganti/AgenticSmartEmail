import logging
import os
import threading
import time

from flask import Flask, jsonify

from auth import authenticate_gmail_api
from email_utils import get_email, get_unread_emails, mark_as_read, send_email_reply
from intent_classifier import classify_email_intent
from meet import agent_cancel_executor, agent_reschedule_executor, agent_schedule_executor
from policy import agent_policy_executor

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL_SECONDS", "30"))

AGENTS = {
    "Schedule meeting": agent_schedule_executor,
    "Reschedule meeting": agent_reschedule_executor,
    "Cancel meeting": agent_cancel_executor,
    "Policy inquiry": agent_policy_executor,
}

app = Flask(__name__)

# Keep the most recent results around so they can be inspected over HTTP.
processed_emails = []
processing_lock = threading.Lock()


def process_email(service, message_id):
    email = get_email(service, message_id)
    intent = classify_email_intent(email["body"])
    logging.info(f"Email '{email['subject']}' from {email['from']} classified as: {intent}")

    reply_body = ""
    agent = AGENTS.get(intent)
    if agent:
        result = agent.invoke({"email_text": email["body"], "intent": intent})
        reply_body = result.get("output", "")

    send_email_reply(service, email, reply_body, intent)
    mark_as_read(service, message_id)

    record = {
        "id": message_id,
        "from": email["from"],
        "subject": email["subject"],
        "intent": intent,
        "reply": reply_body,
        "attachments": [a["filename"] for a in email["attachments"]],
    }
    processed_emails.insert(0, record)
    del processed_emails[50:]
    return record


def check_inbox(service):
    """Process every unread email currently in the inbox."""
    with processing_lock:
        results = []
        for message_id in get_unread_emails(service):
            try:
                results.append(process_email(service, message_id))
            except Exception as e:
                logging.error(f"Failed to process email {message_id}: {e}")
        return results


def poll_inbox():
    service = authenticate_gmail_api()
    logging.info(f"Watching inbox every {POLL_INTERVAL}s")
    while True:
        try:
            check_inbox(service)
        except Exception as e:
            logging.error(f"Error while checking inbox: {e}")
        time.sleep(POLL_INTERVAL)


@app.route("/status", methods=["GET"])
def status():
    return jsonify({"status": "running", "processed": len(processed_emails)})


@app.route("/processed", methods=["GET"])
def processed():
    return jsonify(processed_emails)


@app.route("/fetch_and_classify_email", methods=["GET"])
def fetch_and_classify_email():
    """Trigger an inbox check right away instead of waiting for the next poll."""
    try:
        results = check_inbox(authenticate_gmail_api())
        if not results:
            return jsonify({"message": "No unread emails."}), 200
        return jsonify(results)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    threading.Thread(target=poll_inbox, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
