# Génère un morceau de test avec ACE-Step 1.5 et mesure le temps. Le premier lancement télécharge les modèles.
# Usage :  .\2_tester_musique.ps1 [secondes] [description en anglais]
param([int]$Duree = 30, [string]$Description = "energetic indie rock, electric guitars, driving drums, instrumental")
$ErrorActionPreference = "Stop"
$ici = Split-Path -Parent $MyInvocation.MyCommand.Path
$code = Join-Path $env:LOCALAPPDATA "Bubble\acestep\code"
if (-not (Test-Path $code)) { throw "ACE-Step n'est pas installé : lance d'abord 1_installer_acestep.ps1" }
$env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
$env:ACESTEP_CONFIG_PATH = "acestep-v15-turbo"      # le modèle le plus léger (8 étapes)

$python = Join-Path $env:LOCALAPPDATA "Programs\Bubble\env\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = (Get-Command python -ErrorAction Stop).Source }

Write-Host "Démarrage d'ACE-Step (le 1er lancement télécharge les modèles : plusieurs Go)..."
$api = Start-Process -FilePath (Get-Command uv).Source -ArgumentList "run","acestep-api" -WorkingDirectory $code -WindowStyle Hidden -PassThru
try {
    $pret = $false
    for ($i = 0; $i -lt 360 -and -not $pret; $i++) {        # jusqu'à 30 minutes
        Start-Sleep -Seconds 5
        if ($api.HasExited) { throw "ACE-Step s'est arrêté (code $($api.ExitCode))." }
        try { $c = New-Object Net.Sockets.TcpClient; $c.Connect("127.0.0.1", 8001); $c.Close(); $pret = $true } catch { }
        if (-not $pret -and $i % 6 -eq 5) { Write-Host "  ... chargement ($([int](($i + 1) * 5 / 60)) min)" }
    }
    if (-not $pret) { throw "ACE-Step n'a pas démarré en 30 minutes." }
    Write-Host "ACE-Step est prêt. Génération de $Duree s de musique..."
    & $python (Join-Path $ici "tester_musique.py") $Duree $Description
    $mp3 = Join-Path ([Environment]::GetFolderPath("Desktop")) "test_acestep.mp3"
    if (Test-Path $mp3) { Start-Process $mp3 }
} finally {
    if ($api -and -not $api.HasExited) { & taskkill /PID $api.Id /T /F | Out-Null }
}
