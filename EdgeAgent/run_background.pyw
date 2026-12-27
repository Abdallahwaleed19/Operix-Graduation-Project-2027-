"""
Silent windowless launcher for the Operix Edge Agent on Windows (pythonw.exe).
Used by Windows Task Scheduler / Startup auto-start so cameras stream automatically
whenever powered on without opening a PowerShell window or running manual commands.
"""
import os
from pathlib import Path
import sys

_EDGE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _EDGE_DIR.parent

if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

os.chdir(str(_REPO_ROOT))
os.environ.setdefault("EDGE_BACKGROUND_LOG", "true")

from EdgeAgent.app.main import main

if __name__ == "__main__":
    main()
