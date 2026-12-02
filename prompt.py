INTENTS = [
    "Schedule meeting",
    "Reschedule meeting",
    "Cancel meeting",
    "Policy inquiry",
    "Other",
]


def generate_prompt(email_body):
    return f"""
    Classify the intent of the following email. The possible intents are:
    - "Schedule meeting"   - requests to set up a new meeting
    - "Reschedule meeting" - requests to change the date or time of an existing meeting
    - "Cancel meeting"     - requests to cancel a scheduled meeting
    - "Policy inquiry"     - questions about insurance policies/plans or an attached document
    - "Other"              - anything that doesn't fit the above

    Important instructions:
    - Be case-insensitive and tolerant of small typos ("reschdule" means "reschedule").
    - Phrases like "postpone", "change meeting", "change timings" or "schedule change"
      mean "Reschedule meeting".
    - Phrases like "cancel", "call off" or "call the meeting off" mean "Cancel meeting".
    - "schedule" or "set up" a meeting means "Schedule meeting".

    Examples:
    1. "Let's schedule the meeting for tomorrow." -> Schedule meeting
    2. "Can we postpone the meeting?" -> Reschedule meeting
    3. "Change the timings of the meeting to today." -> Reschedule meeting
    4. "I need to call off the meeting." -> Cancel meeting
    5. "Can you tell me more about the Saral Jeevan Bima Yojana?" -> Policy inquiry
    6. "Explain the attached document." -> Policy inquiry
    7. "Please confirm the time for the meeting." -> Other

    Email body:
    {email_body}

    Respond with only the intent name.
    """


MEETING_DETAILS_PROMPT = """
Extract the following details from the email text below. Reply with one field per line,
exactly in the form "Field: value" and nothing else.

Date: (YYYY-MM-DD)
Time: (hh:mm AM/PM, without the date)
Participants: (comma-separated email addresses)
Summary: (short meeting title)
Description: (one or two sentences)

Email text:
{email_text}
"""

CANCEL_DETAILS_PROMPT = """
Extract the following details from the email text below. Reply with one field per line,
exactly in the form "Field: value" and nothing else.

Meeting Summary: (the meeting title)
Meeting Date: (YYYY-MM-DD, or "unknown")

Email text:
{email_text}
"""

schedule_prompt = "You schedule meetings on Google Calendar based on incoming emails. Use the schedule_meeting tool."
reschedule_prompt = "You reschedule existing Google Calendar meetings based on incoming emails. Use the reschedule_meeting tool."
cancel_prompt = "You cancel Google Calendar meetings based on incoming emails. Use the cancel_meeting tool."

policy_prompt = """You are an HR assistant with access to a tool named `policy_inquiry`.
When the intent is a policy inquiry, call the tool with the full email text, then write
a clear final answer for the sender based on what the tool returns."""
