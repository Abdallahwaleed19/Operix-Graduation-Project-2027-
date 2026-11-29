"""Single place where the shared Operix contract is imported.

Uses the official ``shared.schemas`` when it exists (later, in the team repository) and the temporary local copy otherwise.
No other file imports the contract directly, so replacing the temporary copy needs no other change.
"""
from __future__ import annotations

try:                                                         # official team package (does not exist yet)
    from shared.schemas import CVModule, Detection, Event, FrameResult      # type: ignore  # noqa: F401
    USING_OFFICIAL_SHARED = True
except ImportError:                                          # temporary local copy
    from .shared_compat.schemas import CVModule, Detection, Event, FrameResult  # noqa: F401
    USING_OFFICIAL_SHARED = False

from .shared_compat.schemas import SCHEMA_VERSION, validate_frame_result  # noqa: E402,F401  (the validator is ours either way)
