import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import product
from typing import Any

from app.services.exercise_registry import MANUAL_TASK_TYPES

TRUE_FALSE_ALIASES = {
    "t": "true",
    "true": "true",
    "f": "false",
    "false": "false",
    "n": "not given",
    "ni": "not given",
    "ng": "not given",
    "not given": "not given",
    "no information": "not given",
}


# Every attempt is reported out of 100. A single variant's questions already
# add up to 100, but random and level tests mix exercises from several
# variants, so their raw maximum is whatever those exercises happen to sum to.
SCORE_SCALE = 100.0

# Text task types whose multi-blank prompts ("g___ o___") render one input
# per blank in the exam runner, which submits the boxes joined as "go, out".
BLANK_JOINED_TYPES = frozenset({"gap_fill", "short_answer"})

# Text types where "did not" and "didn't" are the same answer.
CONTRACTION_TYPES = BLANK_JOINED_TYPES | {"error_correction"}

# Exercises that are *about* the short/full form keep the exact comparison.
FORM_MATTERS = re.compile(r"\b(contract(?:ion|ed)|(?:short|full|long) forms?|apostrophes?|punctuation)", re.I)

IRREGULAR_CONTRACTIONS = {"won't": "will not", "can't": "can not", "cannot": "can not", "shan't": "shall not", "let's": "let us"}
# After these words 's is "is"/"has" and 'd is "would"/"had". After any other
# word 's is usually a possessive ("Tom's car"), so it is left alone.
CONTRACTING_WORDS = (
    "i|you|he|she|it|we|they|that|this|there|here|what|who|where|when|why|how"
)
AMBIGUOUS_CONTRACTION = re.compile(rf"\b({CONTRACTING_WORDS})'(s|d)\b", re.I)
AMBIGUOUS_MEANINGS = {"s": ("is", "has"), "d": ("would", "had")}

BLANK = re.compile(r"_{2,}")
WORD = re.compile(r"[\w']+")
# "l___ at one o'clock": letters printed right before the blank start the word.
STARTED_BLANK = re.compile(r"(?<![^\W_])([^\W\d_]{1,3})(?=_{2,})")
KEY_SEPARATOR = re.compile(r"\s*(?:,|;|/|\.{2,}|…|_{2,})\s*")


@dataclass
class GradeResult:
    is_correct: bool | None
    points: float | None
    needs_review: bool = False


def normalize(value: Any, case_sensitive: bool = False, collapse_spaces: bool = True) -> Any:
    if isinstance(value, str):
        value = re.sub("[’‘ʼʻ´′`]", "'", value)
        value = re.sub(r"(?<=\w)[‐‑‒–—-](?=\w)", " ", value)
        value = value.strip()
        if collapse_spaces:
            value = re.sub(r"\s+", " ", value)
        normalized = value if case_sensitive else value.casefold()
        return TRUE_FALSE_ALIASES.get(normalized, normalized)
    if isinstance(value, list):
        return [normalize(item, case_sensitive, collapse_spaces) for item in value]
    if isinstance(value, dict):
        if "value" in value:
            return normalize(value["value"], case_sensitive, collapse_spaces)
        return {str(k): normalize(v, case_sensitive, collapse_spaces) for k, v in value.items()}
    return value


def scaled_score(earned: float, maximum: float) -> tuple[float, float, float]:
    """(score, max_score, percentage) for an attempt on the 100-point scale."""
    if not maximum:
        return 0.0, SCORE_SCALE, 0.0
    percentage = round(earned / maximum * 100, 2)
    return round(percentage * SCORE_SCALE / 100, 2), SCORE_SCALE, percentage


def shown_answer(task_metadata: dict | None, prompt: str, rich_content: dict | None, value: Any) -> Any:
    """A matching answer is stored as its option's letter; people reviewing the
    result need the option's text."""
    interaction = (task_metadata or {}).get("interaction") or {}
    kind = interaction.get("kind")
    lettered = kind in {"matching", "matching_headings"} or (kind == "gap_match" and prompt.startswith("Reply ·"))
    if not lettered or not isinstance(value, str) or (rich_content or {}).get("superseded"):
        return value
    for option in interaction.get("options") or []:
        if isinstance(option, dict) and str(option.get("value")).casefold() == value.strip().casefold():
            return option.get("label") or value
    return value


def unjoin_blanks(value: Any) -> Any:
    if isinstance(value, str):
        return re.sub(r"\s*,\s*", " ", value).strip()
    return value


def full_forms(text: str) -> set[str]:
    """Every reading of `text` with its contractions written out in full."""
    text = re.sub(r"\s+", " ", text).strip().rstrip(".!?").rstrip()
    for short, full in IRREGULAR_CONTRACTIONS.items():
        text = re.sub(rf"\b{short}\b", full, text, flags=re.I)
    for ending, full in (("n't", " not"), ("'m", " am"), ("'re", " are"), ("'ve", " have"), ("'ll", " will")):
        text = re.sub(rf"(?<=\w){ending}\b", full, text, flags=re.I)
    pieces = AMBIGUOUS_CONTRACTION.split(text)  # text, word, s|d, text, word, s|d, … text
    choices = [
        [f"{word} {meaning}" for meaning in AMBIGUOUS_MEANINGS[ending.casefold()]]
        for word, ending in zip(pieces[1::3], pieces[2::3])
    ]
    if len(choices) > 4:  # a whole paragraph — not a gap answer
        return {text}
    return {
        pieces[0] + "".join(word + after for word, after in zip(words, pieces[3::3]))
        for words in product(*choices)
    }


def same_blanks(given: str, key: str, prompt: str) -> bool:
    """Compare a multi-blank answer ("have, ever sent") with a key that also
    holds the words printed between the blanks ("have you ever sent") or
    separates the blanks its own way ("have / ever sent")."""
    between = BLANK.split(prompt)[1:-1]
    filled = [part.strip() for part in given.split(",")]
    if not between or len(filled) != len(between) + 1 or not all(filled):
        return False
    key_parts = KEY_SEPARATOR.split(key)
    if len(key_parts) == len(filled) and full_forms(" ".join(key_parts)) & full_forms(" ".join(filled)):
        return True
    sentence = filled[0] + "".join(f" {middle} {part}" for middle, part in zip(between, filled[1:]))
    return bool(full_forms(sentence) & full_forms(key))


def completed_words(given: str, prompt: str) -> list[str]:
    """Readings of an answer whose first letters are printed on the page: the
    student may type the whole word ("lunch") or only the rest ("unch")."""
    starts = []
    for blank in BLANK.finditer(prompt):
        printed = STARTED_BLANK.search(prompt[:blank.end()], max(0, blank.start() - 4))
        starts.append(printed.group(1) if printed else "")
    parts = [part.strip() for part in given.split(",")] if len(starts) > 1 else [given.strip()]
    if not any(starts) or len(parts) != len(starts) or not all(parts):
        return []
    readings = product(*[(part, start + part) if start else (part,) for part, start in zip(parts, starts)])
    return [", ".join(reading) for reading in readings][1:]


def same_words(given: str, target: str, other: str) -> bool:
    """`given` is the sentence `target`, give or take typos. The words in which
    `target` differs from `other` (the correction itself) must be exact."""
    for target_text in full_forms(target):
        wanted = WORD.findall(target_text)
        for other_text in full_forms(other):
            rest = WORD.findall(other_text)
            if wanted == rest:  # only the punctuation differs
                continue
            for given_text in full_forms(given):
                words = WORD.findall(given_text)
                if len(words) == len(wanted) and all(
                    word == want or (
                        want in rest and word not in rest and word[-1] == want[-1]
                        and SequenceMatcher(None, word, want).ratio() >= 0.75
                    )
                    for word, want in zip(words, wanted)
                ):
                    return True
    return False


def grade_correction(given: str, keys: list[str], prompt: str, points: float) -> GradeResult:
    """A rewritten sentence. It differs from the wrong one by a word or two, so
    being similar to the key proves nothing: the correction must be there."""
    if given in keys:
        return GradeResult(True, points)
    if prompt and given.rstrip(".!? ") == prompt.rstrip(".!? "):
        return GradeResult(False, 0)
    if any(same_words(given, key, prompt) for key in keys):
        return GradeResult(True, points)
    if any(same_words(given, prompt, key) for key in keys):
        return GradeResult(False, 0)
    if max(SequenceMatcher(None, given, key).ratio() for key in keys) >= 0.72:
        return GradeResult(None, None, True)
    return GradeResult(False, 0)


def grade_answer(
    question_type: str,
    student_answer: Any,
    correct_answer: Any,
    accepted_answers: list[Any],
    points: float,
    case_sensitive: bool = False,
    collapse_spaces: bool = True,
    prompt: str = "",
    instructions: str = "",
) -> GradeResult:
    if question_type in MANUAL_TASK_TYPES:
        return GradeResult(None, None, True)
    if correct_answer is None:
        return GradeResult(None, None, True)

    given = normalize(student_answer, case_sensitive, collapse_spaces)
    correct = normalize(correct_answer, case_sensitive, collapse_spaces)
    alternatives = [normalize(v, case_sensitive, collapse_spaces) for v in accepted_answers]

    if question_type in {"sentence_ordering", "word_ordering"}:
        if isinstance(given, list):
            given = " ".join(str(item) for item in given)
        if isinstance(correct, list):
            correct = " ".join(str(item) for item in correct)

    form_matters = bool(FORM_MATTERS.search(f"{prompt} {instructions}"))
    keys = [key for key in (correct, *alternatives) if isinstance(key, str)]
    if question_type in CONTRACTION_TYPES and not form_matters and isinstance(given, str) and given:
        spoken = full_forms(given)
        if any(spoken & full_forms(key) for key in keys):
            return GradeResult(True, points)

    if question_type == "error_correction" and isinstance(given, str) and isinstance(correct, str):
        return grade_correction(given, keys, normalize(prompt, case_sensitive, collapse_spaces), points)

    if question_type == "multi_select":
        matched = set(given or []) == set(correct or [])
    else:
        matched = given == correct or given in alternatives
        # One box per blank arrives comma-joined ("go, out") while answer keys
        # are usually written as plain text ("go out") — compare without the
        # separators before calling it wrong.
        if not matched and question_type in BLANK_JOINED_TYPES and isinstance(given, str) and "," in given:
            flat = unjoin_blanks(given)
            matched = flat == unjoin_blanks(correct) or flat in [unjoin_blanks(v) for v in alternatives]
            if not matched and not form_matters:
                spoken = full_forms(flat)
                printed = normalize(prompt, case_sensitive)
                matched = any(
                    spoken & full_forms(unjoin_blanks(key)) or same_blanks(given, key, printed)
                    for key in keys
                )
        if not matched and question_type in BLANK_JOINED_TYPES and isinstance(given, str):
            plain_prompt = STARTED_BLANK.sub("", prompt)
            matched = any(
                grade_answer(
                    question_type, reading, correct_answer, accepted_answers, points,
                    case_sensitive, collapse_spaces, plain_prompt, instructions,
                ).is_correct
                for reading in completed_words(given, prompt)
            )
    return GradeResult(matched, points if matched else 0)
