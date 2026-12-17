"""PyInstaller spec for the frozen Mimic executable.

One spec covers every platform: PyInstaller appends ``.exe`` on Windows and
emits a plain ``Mimic`` binary on Linux, so the same command works everywhere::

    pyinstaller --noconfirm --clean packaging/mimic.spec

``console=False`` is the point of the whole file. Mimic is a windowed app; a
console window flashing up behind the GUI on Windows is the bug this build has
to avoid, and PyInstaller's default is a console app. Startup failures land in
``mimic_error.log`` beside the exe plus a ``MessageBoxW`` dialog, because a
windowed build has nowhere else to print.

``customtkinter`` ships its theme JSON and fonts as package data, not as Python
modules, so ``collect_all`` is required or the frozen app dies on first import
with ``FileNotFoundError: .../themes/dark-blue.json``. Pillow needs the same
treatment for its ``.pyd`` image codecs.

UPX is off. It corrupts some Windows C extensions and buys nothing worth the
support cost.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - injected by PyInstaller
SRC = ROOT / "src"

datas: list[tuple[str, str]] = []
binaries: list[tuple[str, str]] = []
hiddenimports: list[str] = []

# customtkinter: theme JSON, fonts, and its own lazy-loaded submodules.
ctk_datas, ctk_binaries, ctk_hidden = collect_all("customtkinter")
datas += ctk_datas
binaries += ctk_binaries
hiddenimports += ctk_hidden

# Pillow: native codec extensions and the plugins loaded by name at runtime.
pil_datas, pil_binaries, pil_hidden = collect_all("PIL")
datas += pil_datas
binaries += pil_binaries
hiddenimports += pil_hidden

# Imported by name inside functions, so static analysis never sees them.
hiddenimports += [
    "mimic_gui.cli",
    "mimic_gui.core.engine",
    "mimic_gui.core.rebuild",
    "mimic_gui.ui.window",
    "encodings.idna",
    "json",
    "urllib.request",
]

a = Analysis(
    [str(SRC / "mimic_gui" / "__main__.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "mypy", "ruff", "tkinter.test", "test", "unittest"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Mimic",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "packaging" / "mimic.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)
