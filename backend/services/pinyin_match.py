"""Fuzzy pinyin comparison used to grade a user's recitation against the source text.

The comparison intentionally ignores tone and a set of commonly-confused sound
pairs (front/back nasal, retroflex/dental, l/n) so that regional-accent
pronunciation isn't marked wrong when the underlying character is correct.
"""

from dataclasses import dataclass
from typing import Optional

from pypinyin import Style, pinyin

# Each group of substrings is treated as interchangeable when they appear as a
# prefix (initial) or suffix (final) of a syllable. Applied longest-match-first.
_INITIAL_CONFUSION_GROUPS = [
    {"zh", "z"},
    {"ch", "c"},
    {"sh", "s"},
    {"l", "n"},
]

_FINAL_CONFUSION_GROUPS = [
    {"in", "ing"},
    {"en", "eng"},
    {"an", "ang"},
]


def _canonical_group_member(groups: list[set[str]], token: str) -> str:
    for group in groups:
        if token in group:
            return min(group)  # stable representative
    return token


def normalize_syllable(syllable: str) -> str:
    """Collapse a toneless pinyin syllable to a canonical form for fuzzy matching."""
    remaining = syllable
    initial = ""
    for group in _INITIAL_CONFUSION_GROUPS:
        for member in sorted(group, key=len, reverse=True):
            if remaining.startswith(member):
                initial = _canonical_group_member(_INITIAL_CONFUSION_GROUPS, member)
                remaining = remaining[len(member):]
                break
        if initial:
            break

    final = remaining
    for group in _FINAL_CONFUSION_GROUPS:
        for member in sorted(group, key=len, reverse=True):
            if remaining.endswith(member):
                final = _canonical_group_member(_FINAL_CONFUSION_GROUPS, member)
                break
        if final != remaining:
            break

    return initial + final


def text_to_normalized_pinyin(text: str) -> list[str]:
    """Return one normalized (toneless, confusion-collapsed) syllable per character."""
    raw = pinyin(text, style=Style.NORMAL, heteronym=False, errors="default")
    return [normalize_syllable(item[0]) for item in raw]


def _is_hanzi(ch: str) -> bool:
    return "一" <= ch <= "鿿"


@dataclass
class CharResult:
    char: str
    correct: bool
    recognized_char: Optional[str]
    graded: bool = True  # False for punctuation/whitespace pass-through — not counted in accuracy


@dataclass
class MatchResult:
    per_char: list[CharResult]
    accuracy: float
    result: str  # "correct" | "partial" | "wrong"


def _align(reference: list[str], hypothesis: list[str]) -> list[tuple[Optional[int], Optional[int]]]:
    """Levenshtein alignment between reference and hypothesis syllable sequences.

    Returns a list of (ref_index, hyp_index) pairs, either of which may be None
    to represent a deletion/insertion, in reference order.
    """
    n, m = len(reference), len(hypothesis)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i
    for j in range(1, m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if reference[i - 1] == hypothesis[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,       # deletion (ref char has no match)
                dp[i][j - 1] + 1,       # insertion (extra hyp char)
                dp[i - 1][j - 1] + cost,  # substitution / match
            )

    i, j = n, m
    path: list[tuple[Optional[int], Optional[int]]] = []
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (0 if reference[i - 1] == hypothesis[j - 1] else 1):
            path.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            path.append((i - 1, None))
            i -= 1
        else:
            path.append((None, j - 1))
            j -= 1
    path.reverse()
    return path


def compare(reference_text: str, recognized_text: str) -> MatchResult:
    """Compare recognized speech text against the reference segment text.

    Punctuation/whitespace in the reference is passed through ungraded (spoken
    recitation has no punctuation, so it should never count against accuracy).
    Alignment among the remaining hanzi is done in pinyin space so a
    dropped/extra character doesn't cascade into misaligning everything after it.
    """
    ref_chars_all = list(reference_text)
    hanzi_positions = [i for i, c in enumerate(ref_chars_all) if _is_hanzi(c)]
    ref_hanzi_text = "".join(ref_chars_all[i] for i in hanzi_positions)

    hyp_chars_all = list(recognized_text)
    hyp_hanzi_positions = [i for i, c in enumerate(hyp_chars_all) if _is_hanzi(c)]
    hyp_hanzi_text = "".join(hyp_chars_all[i] for i in hyp_hanzi_positions)

    ref_pinyin = text_to_normalized_pinyin(ref_hanzi_text)
    hyp_pinyin = text_to_normalized_pinyin(hyp_hanzi_text)

    path = _align(ref_pinyin, hyp_pinyin)

    hanzi_results: dict[int, CharResult] = {}
    correct_count = 0
    for ref_idx, hyp_idx in path:
        if ref_idx is None:
            continue  # extra character the user inserted; doesn't count against the reference
        char = ref_hanzi_text[ref_idx]
        if hyp_idx is None:
            hanzi_results[ref_idx] = CharResult(char=char, correct=False, recognized_char=None)
            continue
        matched = ref_pinyin[ref_idx] == hyp_pinyin[hyp_idx]
        if matched:
            correct_count += 1
        hanzi_results[ref_idx] = CharResult(char=char, correct=matched, recognized_char=hyp_hanzi_text[hyp_idx])

    # Re-assemble in original reference order, splicing punctuation back in as
    # ungraded pass-through so the caller can still render the full clause.
    per_char: list[CharResult] = []
    hanzi_cursor = 0
    for i, char in enumerate(ref_chars_all):
        if hanzi_cursor < len(hanzi_positions) and hanzi_positions[hanzi_cursor] == i:
            per_char.append(hanzi_results.get(hanzi_cursor, CharResult(char=char, correct=False, recognized_char=None)))
            hanzi_cursor += 1
        else:
            per_char.append(CharResult(char=char, correct=True, recognized_char=None, graded=False))

    total = len(hanzi_positions)
    accuracy = correct_count / total if total else 0.0

    if accuracy >= 0.95:
        result = "correct"
    elif accuracy >= 0.6:
        result = "partial"
    else:
        result = "wrong"

    return MatchResult(per_char=per_char, accuracy=accuracy, result=result)
