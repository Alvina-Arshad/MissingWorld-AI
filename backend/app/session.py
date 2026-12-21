"""Per-browser session ids from the X-MW-Session header (no cookies)."""
from __future__ import annotations

import uuid
from typing import Optional


def valid_sid(x_mw_session: Optional[str]) -> bool:
    return bool(x_mw_session) and 8 <= len(x_mw_session) <= 64 and x_mw_session.replace("-", "").isalnum()


def sid_of(x_mw_session: Optional[str]) -> str:
    """Session id from the X-MW-Session header.

    A request without a valid header gets a fresh, throwaway session: nothing it
    uploads can be seen by any other request, and it never sees anyone else's data.
    """
    if not valid_sid(x_mw_session):
        return f"ephemeral-{uuid.uuid4().hex}"
    return x_mw_session
