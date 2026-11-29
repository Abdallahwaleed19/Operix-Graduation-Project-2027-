"""TEMPORARY local copy of the Operix shared contract (README section 6).

The official ``shared/`` package (schemas.py, events.py, video_utils.py) does not exist yet. This folder reproduces
ONLY what the team README defines (Detection, Event, FrameResult, CVModule, plus a validator), so the fall-detection
module can be built and tested alone. Nothing here changes the contract.

How to replace it: when ``shared/schemas.py`` exists, nothing else has to change: ``src/_shared.py`` imports the official
classes first and falls back to this folder only if they are not found.
"""
