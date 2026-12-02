import logging
import os
from datetime import datetime, timedelta

from langchain.agents import tool

from agent_utils import build_agent_executor
from auth import authenticate_google_calendar
from llm import get_chat_model
from prompt import (
    CANCEL_DETAILS_PROMPT,
    MEETING_DETAILS_PROMPT,
    cancel_prompt,
    reschedule_prompt,
    schedule_prompt,
)

llm = get_chat_model()

TIMEZONE = os.getenv("MEETING_TIMEZONE", "UTC")
MEETING_DURATION = timedelta(hours=1)


def _extract_fields(prompt_template, email_text, fields):
    """Have the LLM pull "Field: value" lines out of an email and return them as a dict."""
    response = llm.invoke(prompt_template.format(email_text=email_text)).content.strip()
    logging.info(f"Extracted details:\n{response}")

    details = {}
    for line in response.splitlines():
        key, sep, value = line.strip().lstrip("-* ").partition(":")
        if sep and key.strip() in fields:
            details[key.strip()] = value.strip()
    return details


def _parse_meeting_details(email_text):
    details = _extract_fields(
        MEETING_DETAILS_PROMPT,
        email_text,
        ["Date", "Time", "Participants", "Summary", "Description"],
    )

    missing = [k for k in ("Date", "Time", "Participants") if not details.get(k)]
    if missing:
        raise ValueError(f"Missing required meeting details: {', '.join(missing)}.")

    time_str = details["Time"].replace(details["Date"], "").strip()
    start = datetime.strptime(f"{details['Date']} {time_str}", "%Y-%m-%d %I:%M %p")

    return {
        "start": start,
        "end": start + MEETING_DURATION,
        "attendees": [{"email": p.strip()} for p in details["Participants"].split(",") if p.strip()],
        "summary": details.get("Summary") or "Meeting",
        "description": details.get("Description", ""),
    }


def _event_time(dt):
    return {"dateTime": dt.isoformat(), "timeZone": TIMEZONE}


def _find_event(calendar, summary):
    events = calendar.events().list(
        calendarId="primary",
        q=summary,
        singleEvents=True,
        orderBy="startTime",
        timeMin=datetime.utcnow().isoformat() + "Z",
    ).execute().get("items", [])
    return events[0] if events else None


@tool
def schedule_meeting(email_text: str) -> str:
    """Schedules a new Google Calendar meeting using the details in the email."""
    try:
        details = _parse_meeting_details(email_text)
        calendar = authenticate_google_calendar()

        event = calendar.events().insert(
            calendarId="primary",
            sendUpdates="all",
            body={
                "summary": details["summary"],
                "description": details["description"],
                "start": _event_time(details["start"]),
                "end": _event_time(details["end"]),
                "attendees": details["attendees"],
            },
        ).execute()

        attendees = ", ".join(a["email"] for a in event.get("attendees", []))
        return (
            f"Meeting '{details['summary']}' scheduled for "
            f"{details['start']:%d %b %Y, %I:%M %p} ({TIMEZONE}). "
            f"Attendees: {attendees}. Event link: {event.get('htmlLink')}"
        )
    except Exception as e:
        return f"Error scheduling meeting: {e}"


@tool
def reschedule_meeting(email_text: str) -> str:
    """Moves an existing Google Calendar meeting to the new date/time given in the email."""
    try:
        details = _parse_meeting_details(email_text)
        calendar = authenticate_google_calendar()

        event = _find_event(calendar, details["summary"])
        if not event:
            return f"No upcoming meeting found matching '{details['summary']}'."

        event["start"] = _event_time(details["start"])
        event["end"] = _event_time(details["end"])
        if details["description"]:
            event["description"] = details["description"]
        if details["attendees"]:
            event["attendees"] = details["attendees"]

        updated = calendar.events().update(
            calendarId="primary", eventId=event["id"], body=event, sendUpdates="all"
        ).execute()

        return (
            f"Meeting '{updated.get('summary')}' rescheduled to "
            f"{details['start']:%d %b %Y, %I:%M %p} ({TIMEZONE}). "
            f"Event link: {updated.get('htmlLink')}"
        )
    except Exception as e:
        return f"Error rescheduling meeting: {e}"


@tool
def cancel_meeting(email_text: str) -> str:
    """Cancels the Google Calendar meeting referred to in the email."""
    try:
        details = _extract_fields(CANCEL_DETAILS_PROMPT, email_text, ["Meeting Summary", "Meeting Date"])
        summary = details.get("Meeting Summary")
        if not summary:
            return "Could not work out which meeting to cancel from the email."

        calendar = authenticate_google_calendar()
        event = _find_event(calendar, summary)
        if not event:
            return f"No upcoming meeting found matching '{summary}'."

        calendar.events().delete(calendarId="primary", eventId=event["id"], sendUpdates="all").execute()
        return f"Meeting '{event.get('summary', summary)}' has been cancelled."
    except Exception as e:
        return f"Error cancelling meeting: {e}"


agent_schedule_executor = build_agent_executor(llm, schedule_prompt, [schedule_meeting])
agent_reschedule_executor = build_agent_executor(llm, reschedule_prompt, [reschedule_meeting])
agent_cancel_executor = build_agent_executor(llm, cancel_prompt, [cancel_meeting])
