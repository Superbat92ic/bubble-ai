# Installe ACE-Step 1.5 (musique par IA, licence MIT) dans %LOCALAPPDATA%\Bubble\acestep.
# Prévoir plusieurs Go de téléchargement et 10 à 20 minutes. Sans droits administrateur.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$racine = Join-Path $env:LOCALAPPDATA "Bubble\acestep"
$code = Join-Path $racine "code"
New-Item -ItemType Directory -Force -Path $racine | Out-Null

# 1) uv : l'outil (gratuit) qui installe Python et les dépendances d'ACE-Step
$env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installation de uv..."
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv introuvable après installation." }

# 2) le code d'ACE-Step (archive GitHub, pas besoin de git)
if (-not (Test-Path (Join-Path $code "pyproject.toml"))) {
    Write-Host "Téléchargement d'ACE-Step 1.5..."
    $zip = Join-Path $env:TEMP "acestep.zip"
    Invoke-WebRequest "https://github.com/ACE-Step/ACE-Step-1.5/archive/refs/heads/main.zip" -OutFile $zip -UseBasicParsing
    $tmp = Join-Path $env:TEMP "acestep_extrait"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $zip -DestinationPath $tmp -Force
    if (Test-Path $code) { Remove-Item $code -Recurse -Force }
    Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $code
    Remove-Item $zip -Force
}

# 3) dépendances (long : PyTorch pèse plusieurs Go)
Write-Host "Installation des dépendances (patience)..."
Push-Location $code
uv sync
Pop-Location
Write-Host "`nTerminé. Lance maintenant 2_tester_musique.ps1"
