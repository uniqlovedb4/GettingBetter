$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Push-Location $root
try {
    # Prefer a project venv when one exists; otherwise use the Python on PATH.
    $py = if (Test-Path (Join-Path $root ".venv/Scripts/python.exe")) {
        Join-Path $root ".venv/Scripts/python.exe"
    } else {
        "python"
    }

    # The icon is generated, not committed: one master drawing downsampled to
    # every size Windows asks for. Regenerating it here keeps it in sync.
    & $py packaging/make_icon.py packaging/mimic.ico

    & $py -m pip install --upgrade pip
    & $py -m pip install -e ".[dev]" pyinstaller
    & $py -m PyInstaller --noconfirm --clean packaging/mimic.spec

    $stage = Join-Path $root "packaging/release"
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    Copy-Item (Join-Path $root "dist/Mimic.exe") $stage -Force
    Copy-Item (Join-Path $root "packaging/README.txt") $stage -Force

    $version = (& $py -c "import mimic_gui; print(mimic_gui.__version__)").Trim()
    $zip = Join-Path $root "Mimic-v$version-windows-x64.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    # ZipFile, not Compress-Archive: PowerShell 5.1's Compress-Archive silently
    # drops dotfiles and rewrites entry paths. The zip must hold exactly the two
    # files, at the archive root.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory(
        $stage,
        $zip,
        [System.IO.Compression.CompressionLevel]::Optimal,
        $false
    )
    Write-Host "Built $zip"
} finally {
    Pop-Location
}
