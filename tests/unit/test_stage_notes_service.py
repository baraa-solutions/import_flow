"""
Unit tests for Stage & Screen Notes Module (modules/stage_notes)
"""

import io
import os
import pytest
from fastapi import UploadFile, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database.database import Base
from modules.stage_notes.model import StageNote, StageNoteAttachment
import modules.stage_notes.service as service
import modules.stage_notes.validators as validators


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_create_stage_note_without_attachments(db_session):
    res = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="import_files",
        note_text="Initial review completed for draft documents.",
        created_by="Ahmed Salah",
        record_id=101,
        stage_code="STEP-03",
    )
    assert res.id is not None
    assert res.screen_code == "import_files"
    assert res.record_id == 101
    assert res.stage_code == "STEP-03"
    assert res.note_text == "Initial review completed for draft documents."
    assert res.created_by == "Ahmed Salah"
    assert len(res.attachments) == 0


def test_create_stage_note_with_attachments(db_session, tmp_path, monkeypatch):
    # Route storage dir to tmp_path
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    fake_pdf = UploadFile(
        filename="customs_declaration.pdf",
        file=io.BytesIO(b"%PDF-1.4 sample content for customs"),
    )
    fake_img = UploadFile(
        filename="container_seal.png",
        file=io.BytesIO(b"\x89PNG\r\n\x1a\nfake image content"),
    )

    res = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="customs_clearance",
        note_text="Attached 46 declaration copy and container seal photograph.",
        created_by="Karim Broker",
        record_id=55,
        stage_code="PHASE-04",
        files=[fake_pdf, fake_img],
    )

    assert res.id is not None
    assert len(res.attachments) == 2

    pdf_att = next(a for a in res.attachments if a.file_name == "customs_declaration.pdf")
    img_att = next(a for a in res.attachments if a.file_name == "container_seal.png")

    assert pdf_att.file_type == "pdf"
    assert pdf_att.file_size_bytes > 0
    assert pdf_att.download_url == f"/api/v1/stage-notes/attachments/{pdf_att.id}/download"

    assert img_att.file_type == "image"
    assert img_att.file_size_bytes > 0


def test_list_stage_notes_and_summary(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    service.create_note_with_attachments_service(
        db=db_session,
        screen_code="demurrage_detention",
        note_text="First note on demurrage",
        created_by="Operator A",
        record_id=12,
    )
    service.create_note_with_attachments_service(
        db=db_session,
        screen_code="demurrage_detention",
        note_text="Second note on demurrage with an Excel sheet",
        created_by="Operator B",
        record_id=12,
        files=[
            UploadFile(filename="rates.xlsx", file=io.BytesIO(b"fake excel content")),
        ],
    )

    summary = service.list_notes_service(
        db=db_session,
        screen_code="demurrage_detention",
        record_id=12,
    )

    assert summary.total_notes == 2
    assert summary.total_attachments == 1
    assert len(summary.notes) == 2
    # Newest first
    assert summary.notes[0].note_text == "Second note on demurrage with an Excel sheet"
    assert len(summary.notes[0].attachments) == 1
    assert summary.notes[0].attachments[0].file_type == "excel"


def test_download_attachment(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    note = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="warehouse_receiving",
        note_text="Discrepancy inspection report",
        created_by="Inspector",
        files=[UploadFile(filename="inspection.pdf", file=io.BytesIO(b"%PDF content"))],
    )
    att_id = note.attachments[0].id

    path, name, media_type = service.get_attachment_file_for_download_service(db_session, att_id)
    assert os.path.exists(path)
    assert name == "inspection.pdf"
    assert media_type == "application/pdf"


def test_validators_reject_invalid_inputs():
    with pytest.raises(HTTPException) as exc:
        validators.validate_note_content("")
    assert exc.value.status_code == 422

    with pytest.raises(HTTPException) as exc:
        validators.validate_screen_code("   ")
    assert exc.value.status_code == 422

    # Disallowed extension
    bad_file = UploadFile(filename="malware.exe", file=io.BytesIO(b"dangerous"))
    with pytest.raises(HTTPException) as exc:
        validators.validate_attachment_file(bad_file)
    assert exc.value.status_code == 400


def test_delete_stage_note(db_session):
    note = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="purchase_orders",
        note_text="Temporary note to delete",
        created_by="Admin",
    )
    note_id = note.id

    service.delete_note_service(db_session, note_id, user_name="Admin", expected_version=note.version)

    summary = service.list_notes_service(db_session, screen_code="purchase_orders")
    assert summary.total_notes == 0


def test_rejected_second_file_leaves_no_note_and_no_orphan_files(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    with pytest.raises(HTTPException) as exc:
        service.create_note_with_attachments_service(
            db=db_session,
            screen_code="import_files",
            note_text="Note with one valid and one rejected file",
            created_by="Clerk",
            files=[
                UploadFile(filename="valid.pdf", file=io.BytesIO(b"%PDF ok")),
                UploadFile(filename="malware.exe", file=io.BytesIO(b"bad")),
            ],
        )
    assert exc.value.status_code == 400
    assert list(tmp_path.iterdir()) == []
    assert db_session.query(StageNote).count() == 0


def test_attachment_path_is_stored_relative_to_storage_dir(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    note = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="import_files",
        note_text="Photo of damaged carton",
        created_by="Clerk",
        files=[UploadFile(filename="صورة الكرتونة.jpg", file=io.BytesIO(b"jpeg-bytes"))],
    )
    stored = db_session.query(StageNoteAttachment).one().file_path
    assert not os.path.isabs(stored)

    path, name, media_type = service.get_attachment_file_for_download_service(db_session, note.attachments[0].id)
    assert path == os.path.join(str(tmp_path), stored)
    assert name == "صورة الكرتونة.jpg"
    assert media_type == "image/jpeg"


def test_delete_stage_note_by_another_user_is_forbidden(db_session):
    note = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="import_files",
        note_text="Owner's note",
        created_by="Owner",
    )

    with pytest.raises(HTTPException) as exc:
        service.delete_note_service(db_session, note.id, user_name="Someone Else")
    assert exc.value.status_code == 403
    assert service.list_notes_service(db_session, screen_code="import_files").total_notes == 1

    service.delete_note_service(
        db_session, note.id, user_name="Someone Else", is_admin=True, expected_version=note.version
    )
    assert service.list_notes_service(db_session, screen_code="import_files").total_notes == 0


def test_delete_missing_stage_note_returns_404(db_session):
    with pytest.raises(HTTPException) as exc:
        service.delete_note_service(db_session, 999, user_name="Admin", is_admin=True)
    assert exc.value.status_code == 404


def test_download_attachment_traversal_db_row_blocked(db_session, tmp_path, monkeypatch):
    """Negative test: A tampered or legacy DB record with traversal path is blocked with 403."""
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    note = StageNote(
        screen_code="import_files",
        note_text="Note with tampered attachment",
        created_by="attacker",
    )
    db_session.add(note)
    db_session.commit()
    db_session.refresh(note)

    # Inject traversal path into DB attachment row
    traversal_att = StageNoteAttachment(
        note_id=note.id,
        file_name="passwd",
        file_path="../../etc/passwd",
        file_size_bytes=100,
        file_type="document",
    )
    db_session.add(traversal_att)
    db_session.commit()
    db_session.refresh(traversal_att)

    with pytest.raises(HTTPException) as exc:
        service.get_attachment_file_for_download_service(db_session, traversal_att.id)
    assert exc.value.status_code == 403
    assert "Access denied: invalid file path." in exc.value.detail


def test_download_attachment_absolute_db_row_blocked(db_session, tmp_path, monkeypatch):
    """Negative test: A tampered or legacy DB record with absolute path is blocked with 403."""
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    note = StageNote(
        screen_code="import_files",
        note_text="Note with absolute path attachment",
        created_by="attacker",
    )
    db_session.add(note)
    db_session.commit()
    db_session.refresh(note)

    abs_att = StageNoteAttachment(
        note_id=note.id,
        file_name="win.ini",
        file_path="C:\\Windows\\win.ini",
        file_size_bytes=100,
        file_type="document",
    )
    db_session.add(abs_att)
    db_session.commit()
    db_session.refresh(abs_att)

    with pytest.raises(HTTPException) as exc:
        service.get_attachment_file_for_download_service(db_session, abs_att.id)
    assert exc.value.status_code == 403
    assert "Access denied: invalid file path." in exc.value.detail


def test_upload_filename_traversal_sanitized(db_session, tmp_path, monkeypatch):
    """Verify that uploading a file with path traversal in filename is sanitized."""
    monkeypatch.setattr(service, "STORAGE_DIR", str(tmp_path))

    fake_file = UploadFile(
        filename="../../../sneaky_invoice.pdf",
        file=io.BytesIO(b"%PDF content"),
    )

    res = service.create_note_with_attachments_service(
        db=db_session,
        screen_code="import_files",
        note_text="Note with traversal filename",
        created_by="User",
        files=[fake_file],
    )

    assert len(res.attachments) == 1
    # Filename should be cleanly stripped of traversal
    assert res.attachments[0].file_name == "sneaky_invoice.pdf"

    att_in_db = db_session.query(StageNoteAttachment).first()
    assert ".." not in att_in_db.file_path
    assert not os.path.isabs(att_in_db.file_path)

