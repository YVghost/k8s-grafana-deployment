$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/../.venv/Scripts/python.exe" "$PSScriptRoot/lab.py" deploy
if ($LASTEXITCODE -ne 0) { throw 'Despliegue fallido' }
