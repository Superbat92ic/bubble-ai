# À lancer sur TON PC : prépare une copie propre de Bubble et construit Bubble_Installeur.exe
# Prérequis : Inno Setup 7 (gratuit) -> https://jrsoftware.org/isdl.php
param([string]$Source = "C:\Users\bapti\bubble_complet")
$ici = Split-Path -Parent $MyInvocation.MyCommand.Path
$stage = Join-Path $ici "staging"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null

# Exclusions : environnement, outils téléchargés, gros modèles, DONNÉES PERSONNELLES (visages, voix)
$dossiersExclus = @("__pycache__","env","mpv","build","dist","visages","voix_connues","installeur",".git")
$fichiersExclus = @("*.log","*.gguf","*.safetensors","*.zip","*.7z","*.bat","*.spec","Bubble.exe","launcher.py","face_database.npy","etat_visage.txt","etat_camera.txt","*.npy")
robocopy $Source $stage /E /XD $dossiersExclus /XF $fichiersExclus /NFL /NDL /NJH /NJS | Out-Null

# Copie les fichiers de l'installeur à côté du .iss si on les lance depuis le dossier Source
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe","${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe","$env:ProgramFiles\Inno Setup 7\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { Write-Host "Inno Setup introuvable. Installe-le (jrsoftware.org/isdl.php) puis relance."; exit 1 }
Push-Location $ici
& $iscc "Bubble.iss"
Pop-Location
Write-Host "`nTerminé : $ici\sortie\Bubble_Installeur.exe"

