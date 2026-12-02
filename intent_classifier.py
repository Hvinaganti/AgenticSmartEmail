import logging

from llm import get_chat_model
from prompt import INTENTS, generate_prompt

llm = get_chat_model()

_intent_lookup = {intent.lower(): intent for intent in INTENTS}


def classify_email_intent(email_body):
    """Ask the LLM which intent an email has. Falls back to "Other"."""
    try:
        response = llm.invoke([
            {"role": "system", "content": "You are an email intent classifier."},
            {"role": "user", "content": generate_prompt(email_body)},
        ])
        intent = response.content.strip().strip('"').strip(".").lower()
        return _intent_lookup.get(intent, "Other")
    except Exception as e:
        logging.error(f"Intent classification failed: {e}")
        return "Other"
