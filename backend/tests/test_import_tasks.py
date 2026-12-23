"""The DOCX import job: one bad exercise must not take the rest down, and a
failed job must always end as FAILED."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.security import hash_password
from app.models import (
    ContentStatus, ExamType, ImportJob, ImportStatus, Level, Role, Section, Task, TestVariant, User,
)
from app.services import admin_content, docx_import
from app.tasks.import_tasks import _run_docx_import_body


def payload(title):
    return {
        "title": title, "type": "multiple_choice", "template_key": "multiple_choice", "instructions": "Choose.",
        "interaction": {"kind": "multiple_choice"},
        "questions": [{"prompt": "Pick", "options": ["A", "B"], "correct_answer": "A", "points": 1, "order_index": 1}],
    }


async def setup_job(db):
    admin = User(first_name="A", last_name="B", phone_number="+998901110000",
                 password_hash=hash_password("Passw0rd!"), role=Role.ADMIN)
    level = Level(name="L", slug="l", description="", order_index=0)
    exam_type = ExamType(name="M", slug="mid-course")
    db.add_all([admin, level, exam_type])
    await db.flush()
    variant = TestVariant(level_id=level.id, exam_type_id=exam_type.id, title="T", variant_number=1,
                          status=ContentStatus.DRAFT)
    job = ImportJob(file_name="x.docx", source_path="x", created_by=admin.id)
    db.add_all([variant, job])
    await db.commit()
    return admin, variant, job


async def run(db_engine, monkeypatch, admin, variant, job, payloads):
    async def fake_import(_data):
        return [{}]
    monkeypatch.setattr(docx_import, "ai_available", lambda: True)
    monkeypatch.setattr(docx_import, "ai_import_document", fake_import)
    monkeypatch.setattr(docx_import, "build_task_payloads", lambda _e: (payloads, []))
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    await _run_docx_import_body(str(job.id), str(variant.id), b"", str(admin.id), None, factory)
    async with factory() as db:
        return await db.get(ImportJob, job.id)


async def test_one_failing_exercise_does_not_stop_the_import(db_engine, db_session, monkeypatch):
    admin, variant, job = await setup_job(db_session)
    real = admin_content.persist_new_task

    async def flaky(db, section, data, *args):
        if data.title == "Broken":
            await db.execute(select(func.nextval("no_such_sequence")))
        return await real(db, section, data, *args)
    monkeypatch.setattr(admin_content, "persist_new_task", flaky)

    done = await run(db_engine, monkeypatch, admin, variant, job, [payload("Broken"), payload("One"), payload("Two")])
    assert done.status == ImportStatus.COMPLETED and done.result["created"] == 2
    assert len(done.warnings) == 1 and "Broken" in done.warnings[0]
    assert await db_session.scalar(select(func.count()).select_from(Section)) == 1
    assert sorted((await db_session.execute(select(Task.title))).scalars()) == ["One", "Two"]


async def test_job_never_stays_in_processing(db_engine, db_session, monkeypatch):
    admin, variant, job = await setup_job(db_session)
    missing = type("V", (), {"id": uuid.uuid4()})()
    done = await run(db_engine, monkeypatch, admin, missing, job, [payload("One")])
    assert done.status == ImportStatus.FAILED and "not found" in done.result["message"]
