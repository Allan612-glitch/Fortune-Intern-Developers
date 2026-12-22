"""Fixed choices for FIN Connect events, and the ID made from a new item's title.

Programs and events themselves live in the database (fin_connect_programs and
fin_connect_events) and are written by admins on the admin Programs tab.
"""

import re
from typing import Literal

# The FIN Connect window that shows an event. Only "programs" events have a
# Register button; Lab and partner events keep their WhatsApp and email buttons.
EventArea = Literal["programs", "lab", "partners"]
# Must match eventIcons and tones in Frontend/src/components/landing/FinConnectSection.tsx.
EventIcon = Literal["cast", "chart", "pen", "cap", "net", "book", "code"]
EventTone = Literal["green", "navy", "blue", "orange", "wine", "gold"]

ID_LENGTH = 64


def slug_for(title: str, taken: set[str]) -> str:
    """A short, readable ID from a title, such as "graphic-design-seminar-2"."""
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[: ID_LENGTH - 4].strip("-") or "item"
    candidate, number = base, 2
    while candidate in taken:
        candidate = f"{base}-{number}"
        number += 1
    return candidate
