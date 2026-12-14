$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:COMMIT_SHA = git rev-parse HEAD
& .\.venv\Scripts\python.exe -m waitress --listen=0.0.0.0:5000 app:app