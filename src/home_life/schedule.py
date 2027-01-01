"""Planned dates ("Termin am"), as opposed to deadlines.

A planned date is one text everywhere, in the API, the domain and the database:
"2027-01-31", or "2027-01-31T18:30" if the time is known. The time is household wall-clock
time without a zone.
"""

from __future__ import annotations

import re
from datetime import datetime

SCHEDULE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2})?$"


def check_schedule(text: str) -> str:
    if not re.fullmatch(SCHEDULE_PATTERN, text):
        raise ValueError("Must look like 2027-01-31 or 2027-01-31T18:30")
    datetime.fromisoformat(text)  # Rejects dates that do not exist.
    return text
