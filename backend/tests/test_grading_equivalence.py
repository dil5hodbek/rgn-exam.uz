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


# ── words whose first letters are printed ("l___ at one o'clock") ───────────

FIRST_LETTER = "Complete the sentences with the correct words. The first letter is given."


@pytest.mark.parametrize("prompt, key, given, correct", [
    ("We usually have l___ at one o'clock.", "lunch", "lunch", True),
    ("We usually have l___ at one o'clock.", "lunch", "unch", True),
    ("I have a sh___ every morning.", "shower", "ower", True),
    ("Children shouldn't drink s__ d____.", "soft drinks", "oft, rinks", True),
    ("Children shouldn't drink s__ d____.", "soft drinks", "soft, rinks", True),
    ("Do you g___ o___ with your friends?", "go out", "o, ut", True),
    ("We usually have l___ at one o'clock.", "lunch", "inner", False),
    ("We usually have l___ at one o'clock.", "lunch", "", False),
    ("We usually have l___ at one o'clock.", "lunch", "l", False),
    # A word standing before the blank is not part of the answer.
    ("Have a ___ day.", "alone", "lone", False),
    ("I eat fast food ___.", "food", "", False),
])
def test_the_rest_of_a_started_word_counts(prompt, key, given, correct):
    result = grade_answer("gap_fill", given, key, [], 1, prompt=prompt, instructions=FIRST_LETTER)
    assert result.is_correct is correct


@pytest.mark.parametrize(("given", "prompt", "key", "verdict"), [
    # Copied unchanged, or copied with a slip of the finger: nothing was corrected.
    ("Every student in the class have completed the task.", "Every student in the class have completed the task.",
     "Every student in the class has completed the task.", False),
    ("every studnet in the class have completed the task", "Every student in the class have completed the task.",
     "Every student in the class has completed the task.", False),
    ("He didn't pass the exam, nevertheless he was very well prepared.", "He didn't pass the exam, nevertheless he was very well prepared.",
     "He didn't pass the exam. Nevertheless, he was very well prepared.", False),
    # Corrected, with a typo in a word that was not the point of the sentence.
    ("Every studnet in the class has completed the task.", "Every student in the class have completed the task.",
     "Every student in the class has completed the task.", True),
    ("It is important to learn English for future succes.", "It is important to learning English for future success.",
     "It is important to learn English for future success.", True),
    # Another correction than the key: a person decides, it is never credited blindly.
    ("It was James that broke the window during the game.", "It was James which broke the window during the game.",
     "It was James who broke the window during the game.", None),
    ("Something else entirely.", "It was James which broke the window during the game.",
     "It was James who broke the window during the game.", False),
])
def test_error_correction_needs_the_correction(given, prompt, key, verdict):
    assert grade_answer("error_correction", given, key, [], 1, prompt=prompt).is_correct is verdict


def test_error_correction_tolerates_a_typo_in_an_accepted_answer():
    assert grade_answer(
        "error_correction", "It was James that broke the wnidow during the game.",
        "It was James who broke the window during the game.", ["It was James that broke the window during the game."], 1,
        prompt="It was James which broke the window during the game.",
    ).is_correct is True


def test_word_order_must_be_right():
    assert grade_answer(
        "error_correction", "They always do their the homework in evening.", "They always do their homework in the evening.",
        [], 1, prompt="always they their homework in do evening the.",
    ).is_correct is not True
