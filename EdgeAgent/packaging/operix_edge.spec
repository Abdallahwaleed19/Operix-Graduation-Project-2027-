# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for building Operix EdgeAgent as a commercial 1-click Windows binary.
Usage:
  pyinstaller EdgeAgent/packaging/operix_edge.spec --clean --noconfirm
"""
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parents[1]

a = Analysis(
    [str(ROOT / "EdgeAgent" / "app" / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "EdgeAgent" / "README.md"), "EdgeAgent"),
    ],
    hiddenimports=[
        "EdgeAgent.cv.ai_worker",
        "EdgeAgent.cv.model_sync",
        "EdgeAgent.cv.live_overlay",
        "AI.adapters.generic_custom_adapter",
        "AI.adapters.open_vocab_adapter",
        "AI.providers.open_vocab_provider",
        "AI.providers.ultralytics_provider",
        "AI.providers.fall_detection_provider",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OperixEdgeAgent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="OperixEdgeAgent",
)
