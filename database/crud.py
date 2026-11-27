"""CRUD operations for saved transcripts."""

from sqlalchemy.orm import Session

from database.models import Transcription


def create_transcription(
    db: Session,
    title: str,
    transcript: str,
    language: str | None = None,
    duration: float | None = None,
) -> Transcription:
    clean_title = (title or "").strip() or "Untitled recording"
    clean_transcript = (transcript or "").strip()
    if not clean_transcript:
        raise ValueError("A transcription cannot be empty.")
    record = Transcription(
        title=clean_title,
        transcript=clean_transcript,
        language=language,
        duration=duration,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_transcriptions(db: Session) -> list[Transcription]:
    return db.query(Transcription).order_by(Transcription.created_at.desc()).all()


def get_transcription(db: Session, transcription_id: int) -> Transcription | None:
    return db.query(Transcription).filter(Transcription.id == transcription_id).first()


def update_transcription(
    db: Session,
    transcription_id: int,
    title: str | None = None,
    transcript: str | None = None,
) -> Transcription | None:
    record = get_transcription(db, transcription_id)
    if record is None:
        return None
    if title is not None:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Title cannot be empty.")
        record.title = clean_title
    if transcript is not None:
        clean_transcript = transcript.strip()
        if not clean_transcript:
            raise ValueError("Transcript cannot be empty.")
        record.transcript = clean_transcript
    db.commit()
    db.refresh(record)
    return record


def delete_transcription(db: Session, transcription_id: int) -> bool:
    record = get_transcription(db, transcription_id)
    if record is None:
        return False
    db.delete(record)
    db.commit()
    return True
