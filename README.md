# Agentic Smart Email

An email assistant that watches a Gmail inbox, figures out what each email is asking for,
and handles it automatically using LangChain agents backed by Azure OpenAI.

| Intent             | What happens                                                         |
| ------------------ | -------------------------------------------------------------------- |
| Schedule meeting   | Creates a Google Calendar event and invites the participants         |
| Reschedule meeting | Finds the matching upcoming event and moves it                       |
| Cancel meeting     | Finds the matching upcoming event and deletes it                     |
| Policy inquiry     | Answers from the documents in `policies/` (RAG with FAISS), also reading any attachments |
| Other              | Sends a polite reply asking for more details                         |

Every handled email gets a reply in the same thread and is marked as read.

## Project layout

```
app.py                Flask app + background inbox poller
auth.py               Google OAuth for Gmail and Calendar
email_utils.py        Reading emails/attachments and sending replies
intent_classifier.py  LLM-based intent classification
meet.py               Schedule / reschedule / cancel agents (Google Calendar)
policy.py             Policy question agent (RAG over policies/)
agent_utils.py        Shared agent setup
llm.py                Azure OpenAI chat + embedding clients
prompt.py             Prompts
templates/            Reply email templates
policies/             Put your policy PDFs / DOCX / TXT files here
```

## Setup

1. Install dependencies (Python 3.10+):

   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. In Google Cloud Console, enable the **Gmail API** and **Google Calendar API**, create an
   OAuth client ID (Desktop app) and save it as `credentials.json` in the project root.

3. Copy `.env.example` to `.env` and fill in your Azure OpenAI details.

4. Add your policy documents to `policies/`.

## Running

```bash
python app.py
```

The first run opens a browser window for Google sign-in; the token is saved to `token.json`.
After that the inbox is checked every 30 seconds (`POLL_INTERVAL_SECONDS`).

Endpoints:

- `GET /status` – health check
- `GET /processed` – the most recently handled emails
- `GET /fetch_and_classify_email` – check the inbox right now
