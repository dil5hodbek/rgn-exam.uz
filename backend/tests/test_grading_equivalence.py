"""Answers a teacher would accept: contractions written in full, and sentences
whose blanks have a printed word between them."""
import pytest

from app.services.grading import grade_answer


def correct(given, key, *, prompt="", instructions="", kind="gap_fill", accepted=(), **options):
    return grade_answer(
        kind, given, key, list(accepted), 1, prompt=prompt, instructions=instructions, **options,
    ).is_correct


@pytest.mark.parametrize("given, key", [
    ("did not like", "didn't like"),
    ("didn't like", "did not like"),
    ("have not seen", "haven't seen"),
    ("Have not seen", "haven’t seen"),
    ("will not go", "won't go"),
    ("cannot swim", "can't swim"),
    ("can not swim", "can't swim"),
    ("I am tired", "I'm tired"),
    ("they are", "they're"),
    ("we have been", "we've been"),
    ("he is living", "he's living"),
    ("he has lived", "he's lived"),
    ("she isn't", "she's not"),
    ("I would like", "I'd like"),
    ("didnʼt like", "didn't like"),
    ("didn't like.", "didn't like"),
])
def test_contraction_and_full_form_are_the_same_answer(given, key):
    assert correct(given, key)


@pytest.mark.parametrize("given, key", [
    ("did like", "didn't like"),
    ("does not like", "didn't like"),
    ("did not liked", "didn't like"),
    ("its", "it's"),
    ("Tom is", "Tom's"),
    ("he had lived", "he's lived"),
])
def test_different_grammar_stays_wrong(given, key):
    assert correct(given, key) is False


def test_accepted_answers_get_the_same_treatment():
    assert correct("did not enjoy", "didn't like", accepted=["didn't enjoy"])


def test_exercise_about_short_forms_still_wants_the_short_form():
    assert correct("do not", "don't", instructions="Write the short form.") is False
    assert correct("do not", "don't", prompt="contraction of do not: ___") is False


def test_error_correction_accepts_the_full_form():
    assert correct("She does not", "She doesn't", kind="error_correction")


EVER = "___ you ___ (ever send) a message to the wrong person?"


@pytest.mark.parametrize("given", ["Have, ever sent", "have,ever sent", "Have you, ever sent", "Have you ever sent, "])
def test_word_printed_between_blanks_may_be_in_the_key(given):
    assert correct(given, "Have you ever sent", prompt=EVER)


@pytest.mark.parametrize("given", ["Have, sent", "Has, ever sent", "ever sent, Have", "Have, ", ", ever sent"])
def test_printed_word_does_not_excuse_a_wrong_blank(given):
    assert correct(given, "Have you ever sent", prompt=EVER) is False


@pytest.mark.parametrize("key", ["Have / ever sent", "Have ... ever sent", "Have … ever sent", "Have; ever sent", "Have, ever sent"])
def test_key_may_separate_the_blanks_in_any_usual_way(key):
    assert correct("Have, ever sent", key, prompt=EVER)


def test_blanks_and_contractions_combine():
    assert correct("Did not, like", "Didn't you like", prompt="___ you ___ it?")


# ── what the result page shows ──────────────────────────────────────────────

OPTIONS = [{"value": "a", "label": "home early."}, {"value": "b", "label": "the TV."}]


@pytest.mark.parametrize("kind, prompt, rich, value, shown", [
    ("matching", "We went ___", {}, "a", "home early."),
    ("matching", "We went ___", {}, None, None),
    ("matching", "We went ___", {}, "z", "z"),
    ("gap_match", "Reply · Where?", {}, "b", "the TV."),
    # In a word gap "a" is the word itself, not reply a.
    ("gap_match", "I have ___ cat.", {}, "a", "a"),
    ("guided_input", "I have ___ cat.", {}, "a", "a"),
    # The letters of a replaced question may point at other options by now.
    ("matching", "We went ___", {"superseded": True}, "a", "a"),
])
def test_matching_answers_are_shown_as_text(kind, prompt, rich, value, shown):
    from app.services.grading import shown_answer
    assert shown_answer({"interaction": {"kind": kind, "options": OPTIONS}}, prompt, rich, value) == shown
