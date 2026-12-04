import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from person_tracking import selftest


def test_person_tracking_pipeline():
    selftest()
