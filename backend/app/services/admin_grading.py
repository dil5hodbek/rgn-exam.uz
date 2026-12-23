import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attempt, AttemptAnswer, AttemptStatus, Question, TestVariant, User
from app.schemas.content import GradeInput
from app.services.audit import write_audit
from app.services.grading import scaled_score


async def pending_count(db: AsyncSession) -> int:
    """Submitted answers waiting for a human grade. Answers of an attempt that
    is still running are ungraded too, but nobody should grade those yet."""
    return await db.scalar(
        select(func.count()).select_from(AttemptAnswer)
        .join(Attempt, Attempt.id == AttemptAnswer.attempt_id)
        .where(AttemptAnswer.is_correct.is_(None), Attempt.status != AttemptStatus.IN_PROGRESS)
    ) or 0


async def pending_submissions(db: AsyncSession) -> list[dict]:
    rows = (await db.execute(
        select(AttemptAnswer, Question, Attempt, User, TestVariant)
        .join(Question, Question.id == AttemptAnswer.question_id)
        .join(Attempt, Attempt.id == AttemptAnswer.attempt_id)
        .join(User, User.id == Attempt.user_id)
        .join(TestVariant, TestVariant.id == Attempt.test_variant_id)
        .where(AttemptAnswer.is_correct.is_(None), Attempt.status != AttemptStatus.IN_PROGRESS)
        .order_by(AttemptAnswer.updated_at)
    )).all()
    return [{
        "id": answer.id, "attempt_id": answer.attempt_id, "question_id": answer.question_id,
        "answer": answer.student_answer, "prompt": question.prompt,
        "max_points": float(question.points), "test_title": variant.title,
        "student_name": f"{student.first_name} {student.last_name}",
    } for answer, question, attempt, student, variant in rows]


async def grade_submission(
    db: AsyncSession, grader_id: uuid.UUID, ip_address: str | None,
    answer_id: uuid.UUID, payload: GradeInput,
) -> dict:
    """Grade (or re-grade, e.g. to correct the AI) one written answer. Used by
    both the admin and the teacher endpoints."""
    answer = await db.get(AttemptAnswer, answer_id)
    if not answer:
        raise HTTPException(404, "Submission not found.")
    question = await db.get(Question, answer.question_id)
    if not question:
        raise HTTPException(404, "Question not found.")
    if payload.points_awarded > float(question.points):
        raise HTTPException(422, f"Points cannot exceed {float(question.points):g}.")
    # Locked so two graders working on the same attempt don't overwrite each
    # other's total.
    attempt = await db.scalar(
        select(Attempt).where(Attempt.id == answer.attempt_id).with_for_update()
        .execution_options(populate_existing=True)
    )
    if attempt.status == AttemptStatus.IN_PROGRESS:
        raise HTTPException(409, "The student has not submitted this test yet.")
    previous_points = float(answer.points_awarded or 0)
    answer.points_awarded = payload.points_awarded
    answer.feedback = payload.feedback
    # Marked errors ride along in the rubric JSON so no migration is needed;
    # the student's review page renders them as highlights.
    answer.rubric_scores = {
        **payload.rubric_scores,
        "annotations": [a.model_dump() for a in payload.annotations],
    }
    answer.graded_by = grader_id
    answer.is_correct = payload.points_awarded > 0
    answer.graded_at = datetime.now(timezone.utc)
    remaining = await db.scalar(select(func.count()).select_from(AttemptAnswer).where(
        AttemptAnswer.attempt_id == answer.attempt_id,
        AttemptAnswer.is_correct.is_(None),
        AttemptAnswer.id != answer.id,
    ))
    attempt.status = AttemptStatus.PENDING_REVIEW if remaining else AttemptStatus.GRADED
    total_score = await db.scalar(
        select(func.coalesce(func.sum(AttemptAnswer.points_awarded), 0))
        .where(AttemptAnswer.attempt_id == answer.attempt_id)
    )
    # Submitting stored one row per question of the attempt, so these rows are
    # exactly what the student sat — unlike the test's current questions, which
    # miss borrowed exercises and include ones added or replaced later.
    max_score = await db.scalar(
        select(func.coalesce(func.sum(Question.points), 0))
        .join(AttemptAnswer, AttemptAnswer.question_id == Question.id)
        .where(AttemptAnswer.attempt_id == attempt.id, Question.is_example.is_(False))
    )
    attempt.total_score, attempt.max_score, attempt.percentage = scaled_score(
        float(total_score or 0), float(max_score or 0),
    )
    await write_audit(
        db, grader_id, "submission.grade", "AttemptAnswer", str(answer.id),
        {**payload.model_dump(), "previous_points": previous_points}, ip_address,
    )
    await db.commit()
    return {
        "id": answer.id, "points_awarded": answer.points_awarded,
        "attempt_status": attempt.status, "attempt_percentage": attempt.percentage,
    }
