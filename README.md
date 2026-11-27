# Live Speech-to-Text

A Streamlit speech-to-text application using WebRTC microphone capture, Gemini Live transcription, and SQLAlchemy-backed transcript history. It supports automatic language detection for multilingual/code-switched speech (for example, Hindi + English) and complete transcript CRUD operations.

## Features

- Live microphone capture in the browser over WebRTC.
- Gemini Live streaming transcription with interim and finalized text.
- 16 kHz mono PCM audio, buffered into approximately 100 ms packets.
- Automatic language detection; no fixed language is forced.
- Automatic save to the database when a recording is stopped.
- History dashboard with read, edit, and delete operations.
- SQLite by default; PostgreSQL supported through `DATABASE_URL`.
- API keys and database credentials are read from environment variables or Streamlit secrets.

## Requirements

- Python 3.11 (recommended)
- A Gemini API key from Google AI Studio with Gemini API access and access to `gemini-3.5-transcribe-live`.
- Browser microphone permission. WebRTC microphone access requires HTTPS outside localhost.

## Run locally

```bash
python3.11 -m venv .venv
source .venv/bin/activate                 # Windows: .venv\\Scripts\\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Edit `.streamlit/secrets.toml` and add your own key:

```toml
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
# Optional: use PostgreSQL instead of the local SQLite database.
# DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE"
```

Then start Streamlit:

```bash
python -m streamlit run app.py
```

Open the local URL printed in the terminal and allow microphone access. Click **START** in the microphone component, speak, then click **STOP**. The finalized transcript is saved automatically and appears under Transcription history.

## Database configuration

SQLite is created automatically at `data/transcriptions.db` when the app starts. No manual schema setup is required.

For persistent cloud storage, configure a managed PostgreSQL database and set `DATABASE_URL` in the deployment environment or Streamlit secrets. The application normalizes common `postgres://` and `postgresql://` URLs to the Psycopg 3 SQLAlchemy driver.

## Tests

```bash
python -m pytest -q
```

The CRUD tests use a temporary SQLite database and do not require Gemini credentials or a live API connection.
