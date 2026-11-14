$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/../.venv/Scripts/python.exe" "$PSScriptRoot/lab.py" demo
if ($LASTEXITCODE -ne 0) { throw 'Demostración fallida' }
