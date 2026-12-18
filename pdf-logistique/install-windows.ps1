# pdf-logistique - installation sur Windows, sans Docker, sans droits administrateur.
# A executer depuis le dossier pdf-logistique :
#   powershell -ExecutionPolicy Bypass -File .\install-windows.ps1

$ErrorActionPreference = "Stop"

if (-not (Test-Path "mistral.json")) {
  Write-Host "ERREUR : lancez ce script depuis le dossier pdf-logistique (celui qui contient mistral.json)." -ForegroundColor Red
  exit 1
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "Installation d'uv (gestionnaire Python), dans votre profil utilisateur..."
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
}
if (-not (Get-Command bun -ErrorAction SilentlyContinue)) {
  Write-Host "Installation de bun (gestionnaire JavaScript), dans votre profil utilisateur..."
  powershell -c "irm bun.sh/install.ps1 | iex"
}
$env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.bun\bin;$env:Path"

Write-Host "Telechargement de Python et des dependances (quelques minutes)..."
$env:UV_CONCURRENT_DOWNLOADS = "4"
$env:UV_HTTP_TIMEOUT = "120"
uv sync --all-packages

Write-Host "Installation des dependances de l'interface web..."
bun install

Write-Host "Telechargement de Chromium, le navigateur automatise..."
uv run --all-packages playwright install chromium

Write-Host ""
Write-Host "Installation terminee." -ForegroundColor Green
Write-Host "Ensuite : remplissez .env (LOGI_SITE_URL, LOGI_SITE_LOGIN, LOGI_SITE_PASSWORD) puis lancez :"
Write-Host "  powershell -ExecutionPolicy Bypass -File .\start-windows.ps1"
