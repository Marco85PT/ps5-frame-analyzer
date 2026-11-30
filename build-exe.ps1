$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    throw 'Ambiente .venv non trovato. Avviare prima run.ps1 oppure creare un ambiente con Python 3.12.'
}

& $venvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Installazione strumenti di packaging non riuscita.' }

& $venvPython -m PyInstaller --noconfirm --clean --windowed --onedir `
    --name PS5FrameAnalyzer `
    --collect-all windows_capture `
    --hidden-import win32gui `
    --hidden-import win32con `
    .\ps5_frame_analyzer\__main__.py
if ($LASTEXITCODE -ne 0) { throw 'Creazione EXE non riuscita.' }

Write-Host ''
Write-Host 'EXE creato: dist\PS5FrameAnalyzer\PS5FrameAnalyzer.exe'
