"""Background worker that bridges WebRTC audio and the Gemini Live session."""

import asyncio
import queue

from services.gemini_service import (
    create_gemini_client,
    live_transcription_session,
    receive_transcriptions,
    send_audio_chunk,
)

# Gemini Live works best with reasonably sized audio packets. At 16 kHz mono
# PCM16, 100 ms is 3,200 bytes.
AUDIO_PACKET_BYTES = 3200


async def _run_live_session(audio_queue, result_queue, stop_event, api_key):
    client = create_gemini_client(api_key)

    async with live_transcription_session(client) as session:
        async def send_audio():
            pending = bytearray()
            while not stop_event.is_set():
                try:
                    chunk = await asyncio.to_thread(audio_queue.get, True, 0.1)
                    pending.extend(chunk)
                except queue.Empty:
                    pass

                while len(pending) >= AUDIO_PACKET_BYTES:
                    packet = bytes(pending[:AUDIO_PACKET_BYTES])
                    del pending[:AUDIO_PACKET_BYTES]
                    await send_audio_chunk(session, packet)

            # Flush the last partial packet when recording stops.
            if pending:
                await send_audio_chunk(session, bytes(pending))
            await session.send_realtime_input(audio_stream_end=True)

        async def receive_text():
            async for result in receive_transcriptions(session):
                result_queue.put(result)

        sender = asyncio.create_task(send_audio())
        receiver = asyncio.create_task(receive_text())
        try:
            done, _ = await asyncio.wait(
                {sender, receiver}, return_when=asyncio.FIRST_COMPLETED
            )
            if receiver in done and not stop_event.is_set():
                # Surface an early server disconnect instead of leaving the
                # sender thread blocked forever on an empty audio queue.
                receiver.result()
                raise RuntimeError("Gemini closed the transcription stream unexpectedly.")

            await sender
            try:
                await asyncio.wait_for(receiver, timeout=6.0)
            except asyncio.TimeoutError:
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)
        finally:
            for task in (sender, receiver):
                if not task.done():
                    task.cancel()
            await asyncio.gather(sender, receiver, return_exceptions=True)


def run_transcription_worker(audio_queue, result_queue, stop_event, api_key):
    try:
        asyncio.run(_run_live_session(audio_queue, result_queue, stop_event, api_key))
    except Exception as exc:
        result_queue.put({"type": "error", "text": _friendly_error(exc)})
    finally:
        result_queue.put({"type": "done"})


def _friendly_error(exc: Exception) -> str:
    message = str(exc).strip() or exc.__class__.__name__
    lowered = message.lower()
    if "404" in lowered or "not found" in lowered:
        return (
            "Gemini returned HTTP 404. Check that the API key belongs to a Google AI "
            "Studio project with Gemini API access, that the Live model is available "
            f"to the project, and that GEMINI_LIVE_MODEL is valid. Current model: "
            "gemini-3.5-transcribe-live. Update google-genai from requirements.txt. "
            f"Details: {message}"
        )
    if "401" in lowered or "403" in lowered or "api key" in lowered:
        return f"Gemini authentication/permission error. Check GEMINI_API_KEY and API access. Details: {message}"
    return f"Gemini transcription error: {message}"
