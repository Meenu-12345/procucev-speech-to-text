"""Gemini Live API adapter for real-time speech transcription."""

import os
from contextlib import asynccontextmanager

from google import genai
from google.genai import types

# Override with GEMINI_LIVE_MODEL if Google changes model availability.
MODEL_NAME = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.5-transcribe-live")


def create_gemini_client(api_key: str) -> genai.Client:
    if not api_key:
        raise ValueError("Gemini API key is missing. Add GEMINI_API_KEY to Streamlit secrets.")
    return genai.Client(api_key=api_key)


def get_transcription_config() -> types.LiveConnectConfig:
    return types.LiveConnectConfig(
        response_modalities=["TEXT"],
        input_audio_transcription=types.AudioTranscriptionConfig(
            # Empty language list enables automatic language detection, including
            # code-switching such as Hindi + English.
            language_codes=[],
            mode="VERBATIM",
        ),
    )


@asynccontextmanager
async def live_transcription_session(client: genai.Client):
    async with client.aio.live.connect(
        model=MODEL_NAME,
        config=get_transcription_config(),
    ) as session:
        yield session


async def send_audio_chunk(session, audio_chunk: bytes) -> None:
    await session.send_realtime_input(
        audio=types.Blob(data=audio_chunk, mime_type="audio/pcm;rate=16000")
    )


async def receive_transcriptions(session):
    async for response in session.receive():
        content = response.server_content
        if content is None:
            continue

        interim = content.interim_input_transcription
        final = content.input_transcription
        if interim and interim.text:
            yield {"type": "interim", "text": interim.text}
        if final and final.text:
            yield {"type": "final", "text": final.text}
