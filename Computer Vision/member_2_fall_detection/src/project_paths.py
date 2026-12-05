"""Single place that defines every folder used by the fall-detection module.

Why: notebooks, scripts and tests must all agree on where things live, and no path
is allowed to be hard-coded anywhere else.

Layout on Google Drive (created by ``ProjectPaths.make_dirs``)::

    MyDrive/operix-cv/
        member_2_fall_detection/      <- the code folder you upload (the Git-tracked part)
        datasets/gmdcsa24/            <- downloaded zip (kept so you never download twice)
        weights/                      <- model weights (NEVER committed to Git)
        runs/member2/                 <- generated outputs: logs, annotated videos, reports
        test_clips/                   <- our own recorded clips (shared with the team)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Union

PathLike = Union[str, Path]


@dataclass(frozen=True)
class ProjectPaths:
    drive_root: Path          # e.g. /content/drive/MyDrive/operix-cv
    local_data_root: Path     # fast local disk of the Colab VM, e.g. /content/data

    @property
    def code_dir(self) -> Path:
        return self.drive_root / "member_2_fall_detection"

    @property
    def datasets_dir(self) -> Path:
        return self.drive_root / "datasets"

    @property
    def weights_dir(self) -> Path:
        return self.drive_root / "weights"

    @property
    def runs_dir(self) -> Path:
        return self.drive_root / "runs" / "member2"

    @property
    def test_clips_dir(self) -> Path:
        return self.drive_root / "test_clips"

    @property
    def docs_dir(self) -> Path:
        return self.code_dir / "docs"

    @property
    def gmdcsa_zip(self) -> Path:
        return self.datasets_dir / "gmdcsa24" / "GMDCSA24-v2.1.zip"

    @property
    def gmdcsa_local(self) -> Path:
        """Where the zip is extracted (local disk: much faster than reading from Drive)."""
        return self.local_data_root / "gmdcsa24"

    @property
    def metadata_csv(self) -> Path:
        return self.runs_dir / "metadata" / "videos_metadata.csv"

    @property
    def metadata_annotated_csv(self) -> Path:
        """Videos + parsed annotations + dev/test split (created in notebook 02)."""
        return self.runs_dir / "metadata" / "videos_metadata_annotated.csv"

    @property
    def pose_dir(self) -> Path:
        return self.runs_dir / "pose_baseline"

    def make_dirs(self) -> None:
        for p in (self.datasets_dir / "gmdcsa24", self.weights_dir, self.runs_dir / "metadata", self.pose_dir,
                  self.test_clips_dir, self.local_data_root, self.docs_dir):
            p.mkdir(parents=True, exist_ok=True)


def get_paths(drive_root: PathLike = "/content/drive/MyDrive/operix-cv",
              local_data_root: PathLike = "/content/data") -> ProjectPaths:
    """Build the path object. Override the arguments to run outside Colab (e.g. on a laptop)."""
    return ProjectPaths(Path(drive_root), Path(local_data_root))
