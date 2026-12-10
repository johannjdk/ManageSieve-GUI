# Build a portable Windows ZIP archive and an Inno Setup installer on a Windows x64 machine.
$ErrorActionPreference = "Stop"

if ($env:OS -ne "Windows_NT") {
    throw "This script must be run on Windows."
}

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$packageName = "managesieve-gui"
$version = ([regex]::Match(
    (Get-Content (Join-Path $projectRoot "pyproject.toml") -Raw),
    '(?m)^version = "([^"]+)"\r?$'
)).Groups[1].Value

if (-not $version) {
    throw "Could not read the project version from pyproject.toml."
}

$pythonCommand = if (Get-Command python -ErrorAction SilentlyContinue) {
    "python"
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    "py"
} else {
    throw "Python 3.11 or newer is required."
}
$pythonPrefix = if ($pythonCommand -eq "py") { @("-3") } else { @() }

$buildDir = Join-Path $projectRoot "build\windows"
$distDir = Join-Path $projectRoot "dist"
$workDir = Join-Path $buildDir "work"
$specDir = Join-Path $buildDir "spec"
$pyInstallerDist = Join-Path $buildDir "dist"
$iconFile = Join-Path $buildDir "managesieve-gui.ico"
$appDir = Join-Path $pyInstallerDist "ManageSieve GUI"
$archive = Join-Path $distDir "$packageName-$version-windows-x64-portable.zip"
$installerBaseName = "$packageName-$version-windows-x64-setup"
$installer = Join-Path $distDir "$installerBaseName.exe"
$issScript = Join-Path $projectRoot "packaging\windows\managesieve-gui.iss"
$licenseFile = Join-Path $projectRoot "LICENSE"

function Find-InnoSetupCompiler {
    $cmd = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }

    $candidates = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) {
            return $candidate
        }
    }

    return $null
}

$iscc = Find-InnoSetupCompiler
if (-not $iscc) {
    throw "Inno Setup 6 (ISCC.exe) is required to build the Windows installer. Install it via 'winget install JRSoftware.InnoSetup' or 'choco install innosetup'."
}

Remove-Item -Recurse -Force $buildDir -ErrorAction SilentlyContinue
Remove-Item -Force $archive, $installer -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $workDir, $specDir, $pyInstallerDist, $distDir | Out-Null

$iconConverter = @'
from pathlib import Path
from PIL import Image

source, destination = map(Path, __import__("sys").argv[1:])
image = Image.open(source).convert("RGBA")
image.save(destination, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
'@

Write-Host "==> Installing build dependencies" -ForegroundColor Cyan
& $pythonCommand @pythonPrefix -m pip install --upgrade pip
& $pythonCommand @pythonPrefix -m pip install $projectRoot pyinstaller Pillow
& $pythonCommand @pythonPrefix -c $iconConverter `
    (Join-Path $projectRoot "assets\managesieve-gui.png") $iconFile

Write-Host "==> Building ManageSieve GUI for Windows" -ForegroundColor Cyan
& $pythonCommand @pythonPrefix -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --name "ManageSieve GUI" `
    --icon $iconFile `
    --add-data "$(Join-Path $projectRoot 'assets');assets" `
    --distpath $pyInstallerDist `
    --workpath $workDir `
    --specpath $specDir `
    (Join-Path $projectRoot "run_managesieve.py")

if (-not (Test-Path (Join-Path $appDir "ManageSieve GUI.exe"))) {
    throw "PyInstaller did not produce ManageSieve GUI.exe."
}

Compress-Archive -Path $appDir -DestinationPath $archive -Force
Write-Host "==> Built portable archive: $archive" -ForegroundColor Green

Write-Host "==> Building Windows installer (Inno Setup)" -ForegroundColor Cyan
& $iscc `
    "/DAppVersion=$version" `
    "/DSourceDir=$appDir" `
    "/DOutputDir=$distDir" `
    "/DOutputBaseFilename=$installerBaseName" `
    "/DIconFile=$iconFile" `
    "/DLicenseFile=$licenseFile" `
    $issScript

if ($LASTEXITCODE -ne 0 -or -not (Test-Path $installer)) {
    throw "Inno Setup failed to produce $installer."
}

Write-Host "==> Built installer: $installer" -ForegroundColor Green
