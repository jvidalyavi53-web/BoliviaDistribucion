# Atajo para Windows: .\bd.ps1 arriba | datos | verificar | estado | caida 6 | recuperar | ...
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $py (Join-Path $PSScriptRoot "scripts\bd.py") @args
exit $LASTEXITCODE
