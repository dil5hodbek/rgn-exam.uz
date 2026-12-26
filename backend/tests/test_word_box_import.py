"""Exercises whose answers come from a printed word box: the box has to
survive the Word document, the AI reply and the save."""
import asyncio
import json
from io import BytesIO

import pytest
from docx import Document
from docx.oxml import parse_xml

from app.services import docx_import
from app.services.docx_import import (
    _extract_lines, _normalise_ai, _normalise_exercise, ai_import_document, build_task_payloads, parse_docx,
)
from app.services.question_templates import validate_task_payload

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def as_bytes(document) -> bytes:
    out = BytesIO()
    document.save(out)
    return out.getvalue()


def boxed_document(words=("angry", "careful", "bread")):
    document = Document()
    document.add_paragraph("1 Complete the sentences with the words in the box.")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "   ".join(words)
    document.add_paragraph("1 He was very ___ with me.")
    document.add_paragraph("2 Be ___ on the ice.")
    document.add_paragraph("2 Choose the correct answer.")
    return document


def exercise(**overrides):
    base = {
        "template_key": "word_bank", "instructions": "Complete the sentences with the words in the box.",
        "words": ["angry", "careful", "bread"],
        "questions": [
            {"prompt": "He was very ___ with me.", "options": [], "correct_answer": "angry"},
            {"prompt": "Be ___ on the ice.", "options": [], "correct_answer": "Careful"},
        ],
    }
    return _normalise_exercise({**base, **overrides})


def built(**overrides):
    payloads, warnings = build_task_payloads([exercise(**overrides)])
    task = payloads[0]
    assert validate_task_payload(
        task["template_key"], task["type"], task["questions"], task["interaction"], None,
    ) == []
    return task, warnings


# ── reading the document ────────────────────────────────────────────────────

def test_table_box_stays_with_its_exercise():
    lines = _extract_lines(as_bytes(boxed_document()))
    box = next(i for i, line in enumerate(lines) if "careful" in line)
    assert "words in the box" in lines[box - 1]
    assert lines[box + 1].startswith("1 He was")


def test_words_in_a_floating_text_box_are_read_once():
    document = Document()
    document.add_paragraph("1 Complete the sentences with the words in the box.")
    paragraph = document.add_paragraph()
    content = "<w:txbxContent><w:p><w:r><w:t>angry   careful   bread</w:t></w:r></w:p></w:txbxContent>"
    paragraph._p.append(parse_xml(
        f'<w:r {W} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
        f'<mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>{content}</w:drawing></mc:Choice>'
        f"<mc:Fallback><w:pict>{content}</w:pict></mc:Fallback></mc:AlternateContent></w:r>"
    ))
    document.add_paragraph("1 He was very ___ with me.")
    lines = _extract_lines(as_bytes(document))
    assert [i for i, line in enumerate(lines) if "careful" in line] == [1]


def test_repeated_cell_text_is_not_dropped():
    document = Document()
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip([c for r in table.rows for c in r.cells], ["Yes", "No", "Yes", "Yes"]):
        cell.text = text
    assert " ".join(_extract_lines(as_bytes(document))).count("Yes") == 3


def test_underlined_space_is_a_gap():
    document = Document()
    paragraph = document.add_paragraph("He was very ")
    paragraph.add_run("          ").underline = True
    paragraph.add_run(" with me.")
    assert "___" in _extract_lines(as_bytes(document))[0]


# ── building the exercise ───────────────────────────────────────────────────

def test_box_words_become_draggable_options():
    task, warnings = built()
    assert task["type"] == "gap_fill"
    assert task["interaction"] == {
        "kind": "word_bank", "options": ["angry", "careful", "bread"], "reuse_options": False,
    }
    # The key uses the spelling printed in the box, so it matches the chip.
    assert [q["correct_answer"] for q in task["questions"]] == ["angry", "careful"]
    assert warnings == []


def test_plain_gap_fill_with_a_box_is_upgraded():
    task, _ = built(template_key="gap_fill")
    assert task["interaction"]["kind"] == "word_bank"


def test_box_word_used_twice_is_reusable():
    task, _ = built(questions=[
        {"prompt": "A ___", "correct_answer": "angry"}, {"prompt": "B ___", "correct_answer": "angry"},
    ])
    assert task["interaction"]["reuse_options"] is True


def test_changed_word_forms_are_typed_with_the_box_on_screen():
    task, warnings = built(
        instructions="Use the correct form of the verbs in the box.", words=["go", "see"],
        questions=[{"prompt": "She ___ home.", "correct_answer": "went"}, {"prompt": "I ___ it.", "correct_answer": "saw"}],
    )
    assert task["interaction"] == {"kind": "guided_input", "word_box": ["go", "see"]}
    assert task["template_key"] == "gap_fill"


def test_words_returned_as_one_string_are_split():
    assert exercise(words="angry / careful / bread")["words"] == ["angry", "careful", "bread"]
    assert exercise(words=["angry  careful  bread"])["words"] == ["angry", "careful", "bread"]
    assert exercise(words=["ice cream", "bread"])["words"] == ["ice cream", "bread"]


def test_missing_box_is_reported_and_the_exercise_is_kept():
    task, warnings = built(words=[])
    assert task["interaction"]["kind"] == "guided_input"
    assert any("word box" in warning for warning in warnings)


def test_several_blanks_in_one_sentence():
    task, _ = built(questions=[
        {"prompt": "The ___ man bought ___.", "correct_answer": ["angry", "bread"]},
        {"prompt": "Be ___.", "correct_answer": "careful"},
    ])
    assert task["interaction"]["kind"] == "word_bank"
    assert task["questions"][0]["correct_answer"] == "angry, bread"


# ── one-exercise import (admin form) ────────────────────────────────────────

def test_admin_form_import_keeps_the_box_without_ai(monkeypatch):
    monkeypatch.setattr(docx_import, "_ai_parse", lambda lines: None)
    draft = parse_docx(as_bytes(boxed_document()))
    assert draft["template_key"] == "word_bank"
    assert draft["words"] == ["angry", "careful", "bread"]
    assert draft["questions"][0]["prompt"] == "He was very ___ with me."


def test_admin_form_import_keeps_the_box_with_ai():
    draft = _normalise_ai({
        "template_key": "word_bank", "instructions": "x", "words": ["a1", "b2"],
        "questions": [{"prompt": "Q ___", "options": []}],
    })
    assert draft["template_key"] == "word_bank" and draft["words"] == ["a1", "b2"]


# ── nothing disappears silently ─────────────────────────────────────────────

@pytest.mark.parametrize("bad_replies, recovered", [(1, True), (9, False)])
def test_unreadable_exercise_is_retried_then_reported(monkeypatch, bad_replies, recovered):
    calls = {"first": 0}
    good = json.dumps({"template_key": "gap_fill", "instructions": "i",
                       "questions": [{"prompt": "Q ___", "correct_answer": "x"}]})

    async def fake(system, text, *args, **kwargs):
        if system == docx_import._SEGMENT_PROMPT:
            return json.dumps({"exercises": [
                {"start": 0, "end": 3, "section": "Grammar", "title": "Words"},
                {"start": 4, "end": 4, "section": "Grammar", "title": "Choice"},
            ]})
        if "He was very" in text.split("EXERCISE TO EXTRACT")[1]:
            calls["first"] += 1
            if calls["first"] <= bad_replies:
                return '{"template_key": "gap_fill", "questions": [{"prom'
        return good

    monkeypatch.setattr(docx_import, "_complete_async", fake)
    payloads, warnings = build_task_payloads(asyncio.run(ai_import_document(as_bytes(boxed_document()))))
    assert len(payloads) == (2 if recovered else 1)
    assert any("Words" in w and "could not be read" in w for w in warnings) is not recovered
