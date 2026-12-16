"""Kinds of text and their translation instructions (ADR-188).

A ``[text_types]`` entry tags a namespace or collection as one of these kinds. The kind adds one instruction to the
prompt (next to the namespace file note), so marketing copy is rewritten idiomatically and legal text is kept exact.
The validators are the same for every kind.
"""

from __future__ import annotations

TEXT_TYPES: dict[str, str] = {
    "ui": (
        "Interface text: short and consistent with common software conventions in the target language; "
        "use the usual local wording for buttons, menus and messages."
    ),
    "marketing": (
        "Marketing copy: write it as a native copywriter in the target language would, not word for word. "
        "Restructure sentences freely and use idiomatic phrasing, but keep every claim, number and product name "
        "exactly; do not add claims."
    ),
    "legal": (
        "Legal text: translate precisely and completely. Keep every obligation, condition, number, date and defined "
        "term; no stylistic shortening, no paraphrase that changes meaning."
    ),
    "docs": (
        "Technical documentation: clear, plain sentences. Keep code, commands, file names, option names and product "
        "names unchanged."
    ),
}


def text_type_note(kind: str | None) -> str:
    """The instruction for ``kind``; empty for no kind."""
    return TEXT_TYPES.get(kind or "", "")
