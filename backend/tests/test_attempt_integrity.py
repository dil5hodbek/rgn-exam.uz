"""Regression tests: submitting at the time limit, concurrent requests,
manual grading totals, and what a running attempt may (not) reveal."""
import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.core.security import hash_password
from app.models import (
    Attempt, AttemptAnswer, AttemptStatus, ExamSessionParticipant, Question, Role, Section, Task, User,
)
from test_attempts_flow import _register_and_login
from test_exam_open import seed_exam
from test_exam_sessions import EXAMINER_PHONE, PASSWORD, login, make_examiner, register_student, second_client

ADMIN_PHONE = "+998907770033"


async def make_admin(db):
    db.add(User(first_name="Ad", last_name="Min", phone_number=ADMIN_PHONE,
                password_hash=hash_password(PASSWORD), role=Role.ADMIN))
    await db.commit()


async def add_task(db, variant, type_="writing", points=5):
    section = await db.scalar(select(Section).where(Section.test_variant_id == variant.id))
    task = Task(section_id=section.id, type=type_, title="Essay", instructions="Write.", order_index=9)
    db.add(task)
    await db.flush()
    question = Question(task_id=task.id, prompt="Describe your day.", options=[], correct_answer=None, points=points)
    db.add(question)
    await db.commit()
    return question


def question_ids(test):
    return [q["id"] for s in test["sections"] for t in s["tasks"] for q in t["questions"]]


async def open_and_begin(client, variant):
    opened = (await client.post(f"/api/v1/tests/{variant.id}/open")).json()
    await client.post(f"/api/v1/attempts/{opened['attempt']['id']}/begin")
    return opened


async def shift_start(db, attempt_id, **ago):
    attempt = await db.scalar(select(Attempt).where(Attempt.id == attempt_id).execution_options(populate_existing=True))
    attempt.started_at = datetime.now(timezone.utc) - timedelta(**ago)
    await db.commit()


def save(client, attempt_id, answers):
    return client.patch(f"/api/v1/attempts/{attempt_id}/answers", json={"answers": [
        {"question_id": qid, "answer": value, "flagged": False} for qid, value in answers.items()
    ]})


async def test_last_answers_are_accepted_just_after_time_is_up(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await _register_and_login(client, db=db_session)
    opened = await open_and_begin(client, variant)
    attempt_id, first = opened["attempt"]["id"], question_ids(opened["test"])[0]
    limit = opened["test"]["time_limit_minutes"]

    # The screen saves and submits right when its clock hits zero.
    await shift_start(db_session, attempt_id, minutes=limit, seconds=5)
    assert (await save(client, attempt_id, {first: "A"})).status_code == 200
    # Well past the limit nothing new is accepted, but submitting still works.
    await shift_start(db_session, attempt_id, minutes=limit + 5)
    assert (await save(client, attempt_id, {first: "B"})).status_code == 409
    submitted = await client.post(f"/api/v1/attempts/{attempt_id}/submit")
    assert submitted.status_code == 200 and submitted.json()["percentage"] == 25


async def test_parallel_saves_and_submits_do_not_crash(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await _register_and_login(client, db=db_session)
    opened = await open_and_begin(client, variant)
    attempt_id = opened["attempt"]["id"]
    answers = {qid: "A" for qid in question_ids(opened["test"])}

    saves = await asyncio.gather(*(save(client, attempt_id, answers) for _ in range(5)))
    assert [r.status_code for r in saves] == [200] * 5
    submits = await asyncio.gather(*(client.post(f"/api/v1/attempts/{attempt_id}/submit") for _ in range(4)))
    codes = {r.status_code for r in submits}
    assert 200 in codes and codes <= {200, 409}
    assert {r.json()["score"] for r in submits if r.status_code == 200} == {100}


async def test_parallel_submits_of_an_unanswered_test(client, db_session):
    # Nothing saved yet: every submit wants to insert the same blank rows.
    variant = (await seed_exam(db_session))[0]
    await _register_and_login(client, db=db_session)
    attempt_id = (await open_and_begin(client, variant))["attempt"]["id"]
    submits = await asyncio.gather(*(client.post(f"/api/v1/attempts/{attempt_id}/submit") for _ in range(4)))
    assert {r.status_code for r in submits} <= {200, 409}
    assert await db_session.scalar(select(func.count()).select_from(AttemptAnswer)) == 4


async def test_opening_twice_at_once_makes_one_attempt(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await _register_and_login(client, db=db_session)
    opened = await asyncio.gather(*(client.post(f"/api/v1/tests/{variant.id}/open") for _ in range(4)))
    assert {r.status_code for r in opened} == {200}
    assert len({r.json()["attempt"]["id"] for r in opened}) == 1


async def test_proctored_start_and_join_twice_at_once(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await make_examiner(db_session)
    await register_student(client)
    async with second_client() as examiner:
        await login(examiner, EXAMINER_PHONE)
        sid = (await examiner.post("/api/v1/examiner/sessions", json={"test_variant_id": str(variant.id)})).json()["id"]
        code = (await examiner.get(f"/api/v1/examiner/sessions/{sid}")).json()["code"]
        joins = await asyncio.gather(*(client.post("/api/v1/exam-sessions/join", json={"code": code}) for _ in range(4)))
        assert {r.status_code for r in joins} == {200}
        assert await db_session.scalar(select(func.count()).select_from(ExamSessionParticipant)) == 1
        await examiner.post(f"/api/v1/examiner/sessions/{sid}/approve-all")
        starts = await asyncio.gather(*(client.post(f"/api/v1/exam-sessions/{sid}/start") for _ in range(4)))
        assert {r.status_code for r in starts} == {200}
        assert await db_session.scalar(select(func.count()).select_from(Attempt)) == 1


async def test_saved_question_hides_the_answer_until_submitted(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await _register_and_login(client, db=db_session)
    opened = await open_and_begin(client, variant)
    attempt_id, first = opened["attempt"]["id"], question_ids(opened["test"])[0]
    await client.patch(f"/api/v1/attempts/{attempt_id}/answers", json={
        "answers": [{"question_id": first, "answer": "B", "flagged": True}]})
    assert (await client.get("/api/v1/me/saved-questions")).json()[0]["correct_answer"] is None
    await client.post(f"/api/v1/attempts/{attempt_id}/submit")
    assert (await client.get("/api/v1/me/saved-questions")).json()[0]["correct_answer"] == "A"


async def test_level_test_rejects_questions_outside_its_slice(client, db_session):
    variants = await seed_exam(db_session)
    await _register_and_login(client, db=db_session)
    started = (await client.post("/api/v1/levels/beginner/level-test-attempt")).json()
    rows = (await db_session.execute(
        select(Question.id, Question.task_id).join(Task, Task.id == Question.task_id)
        .join(Section, Section.id == Task.section_id).where(Section.test_variant_id == variants[0].id)
    )).all()
    qid, tid = next((q, t) for q, t in rows if str(t) not in started["task_order"])
    assert (await save(client, started["id"], {str(qid): "A"})).status_code == 422
    assert (await client.post(f"/api/v1/attempts/{started['id']}/tasks/{tid}/check")).status_code == 404


async def test_manual_grading_waits_for_submit_and_keeps_the_right_maximum(client, db_session, monkeypatch):
    async def no_ai(*_args, **_kwargs):
        return None
    monkeypatch.setattr("app.api.v1.attempts.ai_grade_text", no_ai)
    variant = (await seed_exam(db_session))[0]
    essay = await add_task(db_session, variant)
    await make_admin(db_session)
    await _register_and_login(client, db=db_session)
    opened = await open_and_begin(client, variant)
    attempt_id = opened["attempt"]["id"]
    answers = {qid: "A" for qid in question_ids(opened["test"])}
    answers[str(essay.id)] = "My day was good."
    await save(client, attempt_id, answers)
    answer_id = await db_session.scalar(select(AttemptAnswer.id).where(AttemptAnswer.question_id == essay.id))
    grade = {"points_awarded": 5, "feedback": "Good"}

    async with second_client() as admin:
        await login(admin, ADMIN_PHONE)
        # Still being written: not in any queue, and grading must not end it.
        assert (await admin.get("/api/v1/admin/overview")).json()["pending_submissions"] == 0
        assert (await admin.get("/api/v1/admin/submissions/pending")).json() == []
        assert (await admin.get("/api/v1/teacher/submissions")).json() == []
        for path in (f"/api/v1/admin/attempt-answers/{answer_id}/grade", f"/api/v1/teacher/attempt-answers/{answer_id}/grade"):
            assert (await admin.post(path, json=grade)).status_code == 409

        await client.post(f"/api/v1/attempts/{attempt_id}/submit")
        assert (await admin.get("/api/v1/admin/overview")).json()["pending_submissions"] == 1
        # The admin extends the test afterwards; this attempt never had it.
        await add_task(db_session, variant, points=20)
        graded = await admin.post(f"/api/v1/teacher/attempt-answers/{answer_id}/grade", json=grade)
        assert graded.status_code == 200
        assert graded.json()["attempt_status"] == "GRADED" and float(graded.json()["attempt_percentage"]) == 100

    result = (await client.get(f"/api/v1/attempts/{attempt_id}/result")).json()
    assert result["percentage"] == 100


async def test_mixed_attempt_regrade_counts_borrowed_questions(client, db_session, monkeypatch):
    async def no_ai(*_args, **_kwargs):
        return None
    monkeypatch.setattr("app.api.v1.attempts.ai_grade_text", no_ai)
    variants = await seed_exam(db_session)
    await make_admin(db_session)
    await _register_and_login(client, db=db_session)
    essay = await add_task(db_session, variants[0])
    borrowed = await db_session.scalar(select(Task).join(Section, Section.id == Task.section_id)
                                       .where(Section.test_variant_id == variants[1].id))
    student = await db_session.scalar(select(User).where(User.role == Role.STUDENT))
    attempt = Attempt(user_id=student.id, test_variant_id=variants[0].id,
                      primary_task_ids=[str(essay.task_id)], extra_task_ids=[str(borrowed.id)])
    db_session.add(attempt)
    await db_session.commit()
    await save(client, attempt.id, {str(essay.id): "Text"})
    await client.post(f"/api/v1/attempts/{attempt.id}/submit")
    answer_id = await db_session.scalar(select(AttemptAnswer.id).where(AttemptAnswer.question_id == essay.id))
    async with second_client() as admin:
        await login(admin, ADMIN_PHONE)
        await admin.post(f"/api/v1/admin/attempt-answers/{answer_id}/grade", json={"points_awarded": 3, "feedback": ""})
        result = (await client.get(f"/api/v1/attempts/{attempt.id}/result")).json()
        assert result["percentage"] == 50
        # Deleting a test whose exercises other students' attempts borrowed.
        blocked = await admin.delete(f"/api/v1/admin/tests/{variants[1].id}")
        assert blocked.status_code == 409


async def test_violation_limit_still_submits_the_saved_answers(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await _register_and_login(client, db=db_session)
    opened = await open_and_begin(client, variant)
    attempt_id = opened["attempt"]["id"]
    await save(client, attempt_id, {question_ids(opened["test"])[0]: "A"})
    replies = await asyncio.gather(*(
        client.post(f"/api/v1/attempts/{attempt_id}/violation", json={"kind": "blur"}) for _ in range(5)
    ))
    assert {r.status_code for r in replies} == {200} and any(r.json()["submitted"] for r in replies)
    attempt = await db_session.scalar(select(Attempt).execution_options(populate_existing=True))
    assert attempt.status == AttemptStatus.GRADED and attempt.violation_count == 3 and attempt.percentage == 25


async def test_registering_the_same_phone_twice_at_once(client, db_session):
    payload = {"first_name": "A", "last_name": "B", "phone_number": "+998901112233",
               "password": PASSWORD, "confirm_password": PASSWORD}
    replies = await asyncio.gather(*(client.post("/api/v1/auth/register", json=payload) for _ in range(3)))
    codes = sorted(r.status_code for r in replies)
    assert codes[0] < 300 and codes[1:] == [409, 409]


async def test_duplicate_exercise_skips_replaced_questions(client, db_session):
    variant = (await seed_exam(db_session))[0]
    await make_admin(db_session)
    await login(client, ADMIN_PHONE)
    task = await db_session.scalar(select(Task).join(Section, Section.id == Task.section_id)
                                   .where(Section.test_variant_id == variant.id))
    db_session.add(Question(task_id=task.id, prompt="Old", options=["A", "B"], correct_answer="A", points=1,
                            rich_content={"superseded": True}))
    await db_session.commit()
    copy_id = (await client.post(f"/api/v1/admin/tasks/{task.id}/duplicate")).json()["id"]
    prompts = (await db_session.execute(select(Question.prompt).where(Question.task_id == copy_id))).scalars().all()
    assert prompts == ["Choose A"]
