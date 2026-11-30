$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    if ($pythonLauncher) {
        & py -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 non trovato. Installarlo e riaprire PowerShell.' }
    }
    elseif ($pythonCommand -and $pythonCommand.Source -notlike '*\WindowsApps\python.exe') {
        $pythonVersion = & $pythonCommand.Source --version 2>$null
        if ($LASTEXITCODE -ne 0 -or $pythonVersion -notmatch '^Python 3\.12\.') {
            throw 'Serve Python 3.12 a 64 bit. Installarlo e riaprire PowerShell.'
        }
        & $pythonCommand.Source -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Creazione dell’ambiente Python non riuscita.' }
    }
    else {
        throw 'Python non è installato (è attivo solo il collegamento al Microsoft Store). Installare Python 3.12 a 64 bit e riaprire PowerShell.'
    }
}
if (-not (Test-Path $venvPython)) { throw 'Non trovo il Python dell’ambiente .venv. Eliminare la cartella .venv e riprovare.' }
& $venvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Installazione delle librerie non riuscita. Controllare la connessione e riprovare.' }
& $venvPython -m ps5_frame_analyzer
if ($LASTEXITCODE -ne 0) { throw 'L’applicazione si è chiusa con un errore; consultare ps5-frame-analyzer.log.' }
