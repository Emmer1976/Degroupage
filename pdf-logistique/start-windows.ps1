# pdf-logistique - lancement sur Windows, sans Docker, sans CLI Mistral.
# A executer depuis le dossier pdf-logistique :
#   powershell -ExecutionPolicy Bypass -File .\start-windows.ps1
# L'API s'ouvre dans une seconde fenetre (port 3000) ; l'interface s'ouvre ici (port 3001).

$ErrorActionPreference = "Stop"

if (-not (Test-Path "mistral.json")) {
  Write-Host "ERREUR : lancez ce script depuis le dossier pdf-logistique (celui qui contient mistral.json)." -ForegroundColor Red
  exit 1
}

$env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.bun\bin;$env:Path"

Write-Host "Preparation de la base de donnees SQLite..."
uv run --all-packages python -m cli migrations

Write-Host "Demarrage de l'API (port 3000) dans une nouvelle fenetre..."
Start-Process powershell -WorkingDirectory $PWD -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', 'uv run --all-packages python -m api.dev'

Write-Host "Demarrage de l'interface web (port 3001) dans cette fenetre..."
Write-Host "Quand vous voyez 'Local: http://localhost:3001', ouvrez http://localhost:3001 dans votre navigateur."
Push-Location apps/web
bun run dev
Pop-Location
