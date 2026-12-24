"""V53: the translation is written in another language (hard reject, ADR-173).

Three kinds of evidence, strongest first. All language knowledge comes from the
locale profiles (ADR-49); text the source already holds (names, language samples)
is never evidence.

1. A Han, kana or Hangul letter in a locale that is not written with them.
2. A non-Latin locale whose translation has no letter of its own script.
3. A Latin locale with more function words of another language, or words spelled
   with letters its alphabet lacks, than function words of its own.
"""

from __future__ import annotations

import re
from functools import lru_cache

from .latin_tokens import SCREAMING_SNAKE_RE, strip_icu_spans
from .locales import all_profiles, profile
from .scripts import char_script

__all__ = ["check_wrong_language"]

_WORD_RE = re.compile(r"[^\W\d_]+")
_CJK_LOCALES = ("zh", "ja", "ko", "yue")
# Too close to tell apart by function words.
_SIBLINGS = ({"da", "nb", "nn", "no"}, {"cs", "sk"}, {"hr", "sr", "bs"}, {"id", "ms"})
_PROSE_WORDS = 3


def _words(text: str) -> list[str]:
    cleaned = SCREAMING_SNAKE_RE.sub(" ", strip_icu_spans(text or ""))
    return [w for w in _WORD_RE.findall(cleaned) if len(w) > 1 or w.islower()]


def _base(locale: str) -> str:
    return locale.replace("_", "-").split("-")[0].lower()


@lru_cache(maxsize=256)
def _foreign_words(locale: str) -> tuple[tuple[str, frozenset[str]], ...]:
    """``(language, its function words that are not the target's)`` for each other language."""
    base = _base(locale)
    own = profile(locale).stopwords
    close = next((group for group in _SIBLINGS if base in group), {base})
    return tuple(
        (p.code, p.stopwords - own)
        for p in all_profiles()
        if p.stopwords and p.script == "latin" and _base(p.code) not in close
    )


@lru_cache(maxsize=256)
def _languages_of_words(locale: str) -> dict[str, tuple[int, ...]]:
    """``word -> positions in _foreign_words``: one lookup per word instead of one pass per language."""
    out: dict[str, tuple[int, ...]] = {}
    for i, (_code, words) in enumerate(_foreign_words(locale)):
        for word in words:
            if len(word) > 1:
                out[word] = (*out.get(word, ()), i)
    return out


@lru_cache(maxsize=1)
def _known_letters() -> frozenset[str]:
    return frozenset("".join(p.letters for p in all_profiles()))


def _odd_words(words: list[str], source_words: set[str], target) -> set[str]:
    """Words spelled with letters the target's alphabet lacks."""
    if not target.letters:
        return set()
    alphabet = set(target.letters)
    # Capitalised words may be names (Wrocław), so only lowercase ones count.
    return {
        w for w in words
        if w.islower() and w not in source_words
        and any(c in _known_letters() and c not in alphabet for c in w)
    }


def _sibling_language(source_words: set[str], words: list[str], base: str) -> str | None:
    """A close sibling whose marker words appear while none of the target's do."""
    group = next((g for g in _SIBLINGS if base in g), None)
    if not group:
        return None
    new = {w.casefold() for w in words} - source_words
    own = profile(base).markers
    if not own or new & own:
        return None
    for code in sorted(group - {base}):
        if len(new & (profile(code).markers - own)) >= 2:
            return code
    return None


def check_wrong_language(source: str, translated: str, locale: str) -> str | None:
    """The reason ``translated`` is not in ``locale``'s language, or None."""
    base = _base(locale)
    if base == "en" or locale.lower().endswith("-xx"):
        return None
    if base not in _CJK_LOCALES and not translated.isascii():
        stray = [c for c in translated if c.isalpha() and char_script(c) == "cjk" and c not in source]
        if stray:
            return f"wrong language for {locale}: Chinese/Japanese/Korean text {''.join(stray[:8])!r}"

    if translated.strip() == source.strip():
        return None  # an untranslated copy is reported as "identical", not as V53

    target = profile(locale)
    source_words = {w.casefold() for w in _words(source)}
    words = _words(translated)
    if len(words) < _PROSE_WORDS and target.segmented:
        return None

    sibling = _sibling_language(source_words, words, base)
    if sibling:
        return f"wrong language for {locale}: reads like {sibling}"

    if target.script != "latin":
        letters = [c for c in strip_icu_spans(translated) if c.isalpha()]
        if any(char_script(c) == target.script for c in letters):
            # Same script, another alphabet (Russian in Ukrainian or Bulgarian).
            odd = _odd_words(words, source_words, target)
            if len(odd) >= 2:
                return f"wrong language for {locale}: letters it does not use in {sorted(odd)[:5]}"
            return None
        # Names and identifiers copied from the source stay Latin; prose does not.
        foreign = [w for w in words if w.islower() and len(w) > 1]
        if len(foreign) >= 2:
            return f"wrong language for {locale}: no {target.script} letters"
        return None

    lowered = [w.casefold() for w in words if not (len(w) > 1 and w.isupper())]
    new = [w for w in lowered if w not in source_words]
    odd = _odd_words(words, source_words, target)
    best_code = ""
    best: set[str] = set()
    best_all: frozenset[str] = frozenset()
    languages = _languages_of_words(locale)
    found: dict[int, set[str]] = {}
    for w in new:
        for i in languages.get(w, ()):
            found.setdefault(i, set()).add(w)
    if found:
        first = max(sorted(found), key=lambda i: len(found[i]))  # the first of the languages with the most hits
        best_code = _foreign_words(locale)[first][0]
        best, best_all = found[first], profile(best_code).stopwords
    # Only words the other language lacks count for the target: "para" proves neither es nor pt.
    own = sum(w in target.stopwords and w not in best_all for w in lowered)
    evidence = best | odd if target.stopwords else odd
    if len(evidence) >= 2 and len(evidence) > own and any(len(w) > 2 for w in evidence):
        like = f" (reads like {best_code})" if len(best) >= 2 else ""
        return f"wrong language for {locale}{like}: {sorted(evidence)[:5]}"
    return None
