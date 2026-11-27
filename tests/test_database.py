from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.models import Transcription
from database.crud import (
    create_transcription,
    delete_transcription,
    get_transcription,
    get_transcriptions,
    update_transcription,
)


def test_transcription_crud(tmp_path: Path):
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    TestSession = sessionmaker(bind=test_engine)
    Transcription.metadata.create_all(test_engine)

    with TestSession() as db:
        created = create_transcription(
            db,
            title="Test recording",
            transcript="This is a test transcript.",
        )
        assert created.id is not None
        assert get_transcription(db, created.id).transcript == "This is a test transcript."
        assert len(get_transcriptions(db)) == 1

        updated = update_transcription(
            db, created.id, title="Updated title", transcript="Updated words."
        )
        assert updated is not None
        assert updated.title == "Updated title"
        assert updated.transcript == "Updated words."

        assert delete_transcription(db, created.id) is True
        assert get_transcription(db, created.id) is None
        assert delete_transcription(db, created.id) is False

    test_engine.dispose()


def test_empty_transcript_is_rejected(tmp_path: Path):
    test_engine = create_engine(f"sqlite:///{tmp_path / 'validation.db'}")
    TestSession = sessionmaker(bind=test_engine)
    Transcription.metadata.create_all(test_engine)
    with TestSession() as db:
        try:
            create_transcription(db, title="Empty", transcript="  ")
        except ValueError as exc:
            assert "cannot be empty" in str(exc)
        else:
            raise AssertionError("Expected empty transcript validation")
    test_engine.dispose()
