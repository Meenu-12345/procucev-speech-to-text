
import html
import os
import queue
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import streamlit as st
from streamlit_webrtc import WebRtcMode, webrtc_streamer

from database.connection import init_db, SessionLocal
from database.crud import (
    create_transcription,
    get_transcriptions,
    delete_transcription,
    update_transcription,
)
from services.audio_service import AudioProcessor
from services.transcription_service import run_transcription_worker
from utils.formatters import format_timestamp


# ---------------------------------------------------------
# Page configuration
# ---------------------------------------------------------

st.set_page_config(
    page_title="Live Speech to Text",
    page_icon="🎙",
    layout="centered",
)

init_db()


# ---------------------------------------------------------
# Styling
# ---------------------------------------------------------

st.markdown(
    """
    <style>
    :root {
        color-scheme: light;
    }

    html,
    body,
    [data-testid="stApp"],
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    .main,
    .block-container {
        background: #ffffff !important;
        color: #171717 !important;
    }

    [data-testid="stHeader"] {
        background: #ffffff !important;
    }

    /* Hide Streamlit's top-right deploy control and overflow (three-dot) menu.
       Keep the header itself so the app layout remains stable. */
    [data-testid="stToolbar"],
    [data-testid="stDeployButton"],
    #MainMenu,
    [data-testid="stStatusWidget"] {
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
    }

    .block-container {
        max-width: 920px;
        padding-top: 2.2rem;
        padding-bottom: 3rem;
    }

    h1, h2, h3, p, label {
        color: #171717;
    }

    .caption-label {
        font-size: 0.95rem;
        font-weight: 600;
        margin-bottom: 0.5rem;
        color: #171717;
    }

    .subtitle {
        color: #666666;
        font-size: 0.95rem;
        margin-top: -0.5rem;
        margin-bottom: 1.5rem;
    }

    .caption-box {
        background: #f7f7f7;
        border: 1px solid #e8e8e8;
        border-radius: 10px;
        padding: 16px;
        min-height: 90px;
        color: #171717;
        line-height: 1.6;
        white-space: pre-wrap;
    }

    /* Keep edit-form actions readable. Streamlit renders the button label in
       nested paragraph/span nodes, so set the foreground on every descendant. */
    [data-testid="stForm"] button[kind="primaryFormSubmit"],
    [data-testid="stForm"] button[kind="primary"],
    [data-testid="stFormSubmitButton"] button[kind="primary"],
    [data-testid="stForm"] [data-testid="stBaseButton-primary"] {
        background: #2563eb !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        border: 1px solid #2563eb !important;
    }

    [data-testid="stForm"] button[kind="primaryFormSubmit"] *,
    [data-testid="stForm"] button[kind="primary"] *,
    [data-testid="stFormSubmitButton"] button[kind="primary"] *,
    [data-testid="stForm"] [data-testid="stBaseButton-primary"] * {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }

    [data-testid="stForm"] button[kind="secondaryFormSubmit"],
    [data-testid="stForm"] button[kind="secondary"],
    [data-testid="stForm"] [data-testid="stBaseButton-secondary"] {
        background: #ffffff !important;
        color: #171717 !important;
        -webkit-text-fill-color: #171717 !important;
        border: 1px solid #d1d5db !important;
    }

    [data-testid="stForm"] button[kind="secondaryFormSubmit"] *,
    [data-testid="stForm"] button[kind="secondary"] *,
    [data-testid="stForm"] [data-testid="stBaseButton-secondary"] * {
        color: #171717 !important;
        -webkit-text-fill-color: #171717 !important;
    }

    .footer {
        color: #888888;
        font-size: 0.8rem;
        text-align: center;
        margin-top: 2rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# Header
# ---------------------------------------------------------

logo_path = Path(__file__).resolve().parent / "assets" / "logo.svg"

if logo_path.exists():
    logo_content = logo_path.read_text(encoding="utf-8")
    logo_uri = "data:image/svg+xml," + quote(logo_content)

    st.markdown(
        f"""
        <div style="display:flex; align-items:center; gap:12px;">
            <img src="{logo_uri}" width="44" height="44">
            <div>
                <h1 style="margin:0;">Live Speech to Text</h1>
                <p style="margin:4px 0 0 0; color:#666;">
                    Speak naturally. Your transcript is saved when you stop.
                </p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    st.title("Live Speech to Text")
    st.markdown(
        '<p class="subtitle">'
        'Speak naturally. Your transcript is saved when you stop.'
        '</p>',
        unsafe_allow_html=True,
    )

st.divider()


# ---------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------

DEFAULTS = {
    "audio_queue": None,
    "result_queue": None,
    "audio_processor": None,
    "worker": None,
    "stop_event": None,
    "recording_started": False,
    "active_transcript": "",
    "interim_text": "",
    "recording_error": None,
    "last_saved_id": None,
    "delete_confirmation": None,
    "editing_id": None,
}

for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


# Create these objects on the Streamlit script thread.
# The WebRTC callback receives direct references to them.

if st.session_state.audio_queue is None:
    st.session_state.audio_queue = queue.Queue(maxsize=6000)

if st.session_state.audio_processor is None:
    st.session_state.audio_processor = AudioProcessor()

audio_queue = st.session_state.audio_queue
audio_processor = st.session_state.audio_processor


# ---------------------------------------------------------
# Audio callback
# ---------------------------------------------------------

def audio_callback(frame):
    """
    Convert incoming WebRTC audio to 16 kHz mono PCM bytes.

    This function runs in a background WebRTC thread.
    Do not access st.session_state or call Streamlit APIs here.
    """

    try:
        audio_chunk = audio_processor.process_frame(frame)

        if audio_chunk:
            try:
                audio_queue.put_nowait(audio_chunk)
            except queue.Full:
                pass

    except Exception as exc:
        print(f"Audio callback error: {exc}")

    return frame


# ---------------------------------------------------------
# Microphone
# ---------------------------------------------------------

st.markdown(
    '<div class="caption-label">Microphone</div>',
    unsafe_allow_html=True,
)

webrtc_ctx = webrtc_streamer(
    key="live-speech-input",
    mode=WebRtcMode.SENDONLY,
    audio_frame_callback=audio_callback,
    media_stream_constraints={
        "audio": True,
        "video": False,
    },
    async_processing=True,
)


# ---------------------------------------------------------
# Gemini API key
# ---------------------------------------------------------

try:
    api_key = st.secrets.get("GEMINI_API_KEY", "") or os.getenv("GEMINI_API_KEY", "")
except (
    FileNotFoundError,
    st.errors.StreamlitSecretNotFoundError,
):
    api_key = os.getenv("GEMINI_API_KEY", "")


# ---------------------------------------------------------
# Start transcription worker
# ---------------------------------------------------------

if webrtc_ctx.state.playing:

    if not api_key:
        st.error(
            "Gemini API key not found. "
            "Configure GEMINI_API_KEY in "
            ".streamlit/secrets.toml."
        )

    elif (
        st.session_state.worker is None
        or not st.session_state.worker.is_alive()
    ):

        # Clear any leftover audio from a previous recording.
        while True:
            try:
                audio_queue.get_nowait()
            except queue.Empty:
                break

        st.session_state.result_queue = queue.Queue()
        st.session_state.stop_event = threading.Event()

        st.session_state.active_transcript = ""
        st.session_state.interim_text = ""
        st.session_state.recording_error = None
        st.session_state.last_saved_id = None

        worker = threading.Thread(
            target=run_transcription_worker,
            kwargs={
                "audio_queue": audio_queue,
                "result_queue": st.session_state.result_queue,
                "stop_event": st.session_state.stop_event,
                "api_key": api_key,
            },
            daemon=True,
        )

        st.session_state.worker = worker
        st.session_state.recording_started = True

        worker.start()


# ---------------------------------------------------------
# Live transcription
# ---------------------------------------------------------

@st.fragment(run_every="700ms")
def live_transcription():

    result_queue = st.session_state.result_queue

    if result_queue is not None:

        while True:
            try:
                result = result_queue.get_nowait()
            except queue.Empty:
                break

            result_type = result.get("type")

            # Interim transcription
            if result_type == "interim":
                st.session_state.interim_text = result.get("text", "")

            # Final transcription
            elif result_type == "final":
                final_text = result.get("text", "").strip()

                if final_text:
                    st.session_state.active_transcript += (
                        " " + final_text
                    )

                st.session_state.interim_text = ""

            # Worker error
            elif result_type == "error":
                st.session_state.recording_error = result.get(
                    "text",
                    result.get(
                        "message",
                        "An error occurred during transcription.",
                    ),
                )

            # Worker completed
            elif result_type == "done":

                st.session_state.recording_started = False

                transcript = (
                    st.session_state.active_transcript.strip()
                )

                if (
                    transcript
                    and not st.session_state.last_saved_id
                ):
                    try:
                        with SessionLocal() as db:
                            saved_record = create_transcription(
                                db=db,
                                title=(
                                    "Recording - "
                                    + datetime.now().strftime(
                                        "%d %b %Y, %I:%M %p"
                                    )
                                ),
                                transcript=transcript,
                            )

                            st.session_state.last_saved_id = (
                                saved_record.id
                            )

                    except Exception as exc:
                        st.session_state.recording_error = (
                            f"Could not save transcription: {exc}"
                        )

                # This code runs inside a Streamlit fragment. A fragment-only
                # rerun would leave the history section stale, so refresh the
                # full app after the final transcript has been saved.
                st.rerun(scope="app")

    # Display errors
    if st.session_state.recording_error:
        st.error(st.session_state.recording_error)

    # Live caption
    st.markdown(
        '<div class="caption-label">Live caption</div>',
        unsafe_allow_html=True,
    )

    final_text = st.session_state.active_transcript.strip()
    interim_text = st.session_state.interim_text.strip()

    displayed_text = f"{final_text} {interim_text}".strip()

    if displayed_text:
        safe_text = html.escape(displayed_text)

        st.markdown(
            f'<div class="caption-box">{safe_text}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class="caption-box" style="color:#888;">
                Your words will appear here…
            </div>
            """,
            unsafe_allow_html=True,
        )


live_transcription()


# ---------------------------------------------------------
# Stop worker when microphone stops
# ---------------------------------------------------------

if (
    not webrtc_ctx.state.playing
    and st.session_state.recording_started
):

    stop_event = st.session_state.stop_event

    if stop_event is not None:
        stop_event.set()

    worker = st.session_state.worker

    if worker is not None and worker.is_alive():
        worker.join(timeout=0.1)


# ---------------------------------------------------------
# Recording status
# ---------------------------------------------------------

if webrtc_ctx.state.playing:
    st.success("Microphone is active. Speak to start transcription.")

elif st.session_state.last_saved_id:
    st.success("Transcription saved successfully.")

elif st.session_state.recording_started:
    st.info("Finishing your transcription...")


# ---------------------------------------------------------
# History (Read / Update / Delete)
# ---------------------------------------------------------

st.divider()
st.subheader("Transcription history")
st.caption("Saved recordings are stored in your configured database.")

try:
    with SessionLocal() as db:
        records = get_transcriptions(db)

    if not records:
        st.info("No saved recordings yet. Start the microphone to create one.")
    else:
        for record in records:
            timestamp = format_timestamp(record.created_at)
            title = record.title or "Untitled recording"
            with st.expander(f"{title} · {timestamp}"):
                st.write(record.transcript)
                if record.language:
                    st.caption(f"Language: {record.language}")

                action_col, delete_col, _spacer = st.columns([0.12, 0.12, 0.76])
                with action_col:
                    if st.button("✏️", key=f"edit_{record.id}", help="Edit title and transcript"):
                        st.session_state.editing_id = record.id
                        st.rerun()
                with delete_col:
                    if st.button("🗑️", key=f"delete_{record.id}", help="Delete recording"):
                        st.session_state.delete_confirmation = record.id
                        st.rerun()

                if st.session_state.get("editing_id") == record.id:
                    with st.form(key=f"edit_form_{record.id}"):
                        edited_title = st.text_input("Title", value=record.title)
                        edited_transcript = st.text_area(
                            "Transcript", value=record.transcript, height=150
                        )
                        save_col, cancel_col = st.columns(2)
                        with save_col:
                            save_edit = st.form_submit_button("Save changes", type="primary")
                        with cancel_col:
                            cancel_edit = st.form_submit_button("Cancel")

                    if save_edit:
                        try:
                            with SessionLocal() as db:
                                update_transcription(
                                    db, record.id, title=edited_title,
                                    transcript=edited_transcript,
                                )
                            st.session_state.editing_id = None
                            st.success("Transcription updated.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
                    elif cancel_edit:
                        st.session_state.editing_id = None
                        st.rerun()

                if st.session_state.delete_confirmation == record.id:
                    st.warning("Delete this recording permanently?")
                    confirm_col, cancel_col = st.columns(2)
                    with confirm_col:
                        if st.button("Confirm delete", key=f"confirm_{record.id}", type="primary"):
                            with SessionLocal() as db:
                                deleted = delete_transcription(db, record.id)
                            st.session_state.delete_confirmation = None
                            if deleted:
                                st.success("Recording deleted.")
                            st.rerun()
                    with cancel_col:
                        if st.button("Cancel", key=f"cancel_{record.id}"):
                            st.session_state.delete_confirmation = None
                            st.rerun()

except Exception as exc:
    st.error(f"Could not load transcription history: {exc}")


# ---------------------------------------------------------
# Footer
# ---------------------------------------------------------

st.markdown(
    """
    <div class="footer">
        Live Speech to Text · Powered by Gemini
    </div>
    """,
    unsafe_allow_html=True,
)
