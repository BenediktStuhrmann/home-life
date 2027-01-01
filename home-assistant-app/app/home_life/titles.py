from __future__ import annotations

MAX_TITLE_LENGTH = 200


def check_title(title: str) -> None:
    if not title.strip():
        raise ValueError("Title must not be blank")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"Title must be at most {MAX_TITLE_LENGTH} characters")


def normalize_title(title: str) -> str:
    """The form in which two titles count as the same."""
    return " ".join(title.split()).casefold()
