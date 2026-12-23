# PolicyCompare AI — standalone web application

A standalone HTML/CSS/JavaScript interface served by a FastAPI backend. Existing Python extraction, normalization and AI-chat modules are retained in `src/`.

## What is connected

- PDF uploads call the existing `rule_extractor.extract_policy()` function.
- Extracted policy objects pass through `normalizer.normalize_policy()`.
- The comparison API compares the uploaded policies in memory and returns premium, coverage and adjustment data.
- The assistant uses the existing `chat_assistant.build_comparison_context()` and `ask_hosted_model()` functions.
- Uploaded PDFs are held in server memory for the current process; restarting the server clears the upload session.

`ai_extractor.py`, `comparison.py`, `dashboard.py`, `insights.py`, and `pdf_extractor.py` are retained as source modules. The new API currently uses the rule-based extraction route that the existing Streamlit upload flow used. The legacy comparison module writes reports from its configured folders; the new API compares the in-memory upload session to avoid cross-session file collisions.

## Setup (Windows PowerShell)

```powershell
cd path\to\policycompare_standalone
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Add a **new** Groq API key to `.env` if you want to enable AI chat. Do not put the key in frontend files or commit `.env` to source control. `server.py` loads the `.env` file before importing the assistant module. Start the server with:

```powershell
uvicorn server:app --reload
```

Open `http://127.0.0.1:8000`.



## Important extraction note

The current rule extractor expects a particular declaration layout and checks for specific labels/sections. A PDF that does not match that layout may be marked for review or produce incomplete fields. The interface does not fabricate missing policy values. Review flagged documents before relying on a comparison.

## Security and deployment

- Configure authentication, per-user session isolation, upload size limits, rate limits and HTTPS before exposing this app publicly.
- The current in-memory store is intended for local demos/hackathons, not multi-user production deployment.
- Groq chat requires explicit consent in the UI because policy fields and questions are sent to GroqCloud.
- Rotate/revoke any API key that has previously been embedded in source code or shared in a ZIP.
