# Installe les composants de Bubble (Python + environnement, mpv, yt-dlp, LM Studio).
# Lancé automatiquement par l'installeur. Peut être relancé sans risque.
param([Parameter(Mandatory=$true)][string]$Dossier)
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$donnees = Join-Path $env:APPDATA "Bubble"
New-Item -ItemType Directory -Force -Path $donnees | Out-Null
$log = Join-Path $donnees "installation.log"
"=== Installation $(Get-Date) ===" | Out-File $log -Encoding utf8
function Ecrire($m) { "$(Get-Date -Format HH:mm:ss) $m" | Out-File $log -Append -Encoding utf8 }
$resume = @()

# ---------- 1. Python ----------
function Trouver-Python {
    foreach ($v in "3.12","3.11","3.10") {
        try {
            $p = & py "-$v" -c "import sys;print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $p) { return $p.Trim() }
        } catch {}
    }
    foreach ($c in "python") {
        try {
            $v = & $c -c "import sys;print('%d.%d' % sys.version_info[:2]);print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $v) {
                $l = @($v)
                if ($l[0] -in "3.10","3.11","3.12") { return $l[1].Trim() }
            }
        } catch {}
    }
    return $null
}
$python = Trouver-Python
if (-not $python) {
    Ecrire "Python absent : installation via winget"
    try {
        & winget install --id Python.Python.3.12 -e --scope user --silent --accept-package-agreements --accept-source-agreements 2>&1 | Out-File $log -Append -Encoding utf8
    } catch { Ecrire "winget a échoué : $_" }
    $python = Trouver-Python
    if (-not $python) {
        $essai = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        if (Test-Path $essai) { $python = $essai }
    }
}
$env_ = Join-Path $Dossier "env"
$pyenv = Join-Path $env_ "Scripts\python.exe"
if (-not $python) {
    $resume += "Python 3.12 introuvable : installe-le depuis python.org (cocher 'Add to PATH') puis relance l'installeur."
} else {
    Ecrire "Python : $python"
    if (-not (Test-Path $pyenv)) {
        & $python -m venv $env_ 2>&1 | Out-File $log -Append -Encoding utf8
    }
    if (Test-Path $pyenv) {
        $req = Join-Path $Dossier "installeur\requirements.txt"
        & $pyenv -m pip install --upgrade pip 2>&1 | Out-File $log -Append -Encoding utf8
        & $pyenv -m pip install -r $req 2>&1 | Out-File $log -Append -Encoding utf8
        if ($LASTEXITCODE -ne 0) {
            Ecrire "Installation groupée en échec : paquet par paquet"
            foreach ($l in Get-Content $req) {
                $l = $l.Trim()
                if ($l -and -not $l.StartsWith("#")) {
                    & $pyenv -m pip install $l 2>&1 | Out-File $log -Append -Encoding utf8
                    if ($LASTEXITCODE -ne 0) { $resume += "Paquet Python non installé : $l" }
                }
            }
        }
    } else { $resume += "Environnement Python non créé (voir installation.log)." }
}

# ---------- 2. mpv + yt-dlp ----------
$mpvDir = Join-Path $Dossier "mpv"
$mpvExe = Join-Path $mpvDir "mpv.exe"
if (-not (Test-Path $mpvExe)) {
    try {
        New-Item -ItemType Directory -Force -Path $mpvDir | Out-Null
        $rel = Invoke-RestMethod "https://api.github.com/repos/shinchiro/mpv-winbuild-cmake/releases/latest" -Headers @{ "User-Agent" = "Bubble" }
        $asset = $rel.assets | Where-Object { $_.name -match '^mpv-x86_64-\d{8}-git-.*\.7z$' } | Select-Object -First 1
        if (-not $asset) { throw "archive mpv introuvable" }
        $arc = Join-Path $env:TEMP $asset.name
        Invoke-WebRequest $asset.browser_download_url -OutFile $arc -UseBasicParsing
        & tar -xf $arc -C $mpvDir 2>&1 | Out-File $log -Append -Encoding utf8
        Remove-Item $arc -ErrorAction SilentlyContinue
    } catch { Ecrire "mpv : $_" }
}
if (Test-Path $mpvExe) {
    try {
        Invoke-WebRequest "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe" -OutFile (Join-Path $mpvDir "yt-dlp.exe") -UseBasicParsing
    } catch { Ecrire "yt-dlp : $_"; $resume += "yt-dlp non téléchargé (la recherche de musique ne marchera pas)." }
    # enregistre le chemin de mpv dans musique.json (sans écraser le reste)
    $cfg = Join-Path $donnees "musique.json"
    $d = @{}
    if (Test-Path $cfg) {
        try { (Get-Content $cfg -Raw -Encoding utf8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $d[$_.Name] = $_.Value } } catch {}
    }
    $d["mpv"] = $mpvExe
    [IO.File]::WriteAllText($cfg, ($d | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding($false)))
} else {
    $resume += "mpv non installé : la musique sur le PC ne marchera pas (voir installation.log)."
}

# ---------- 3. LM Studio ----------
$lms = Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"
$lmsApp = Join-Path $env:LOCALAPPDATA "Programs\LM Studio\LM Studio.exe"
if (-not (Test-Path $lms) -and -not (Test-Path $lmsApp)) {
    $ok = $false
    try {
        & winget install --id ElementLabs.LMStudio -e --silent --accept-package-agreements --accept-source-agreements 2>&1 | Out-File $log -Append -Encoding utf8
        $ok = ($LASTEXITCODE -eq 0)
    } catch { Ecrire "LM Studio : $_" }
    if (-not $ok) {
        Start-Process "https://lmstudio.ai"
        $resume += "LM Studio : télécharge-le sur lmstudio.ai (page ouverte), lance-le une fois, puis charge un modèle."
    } else {
        $resume += "LM Studio installé : ouvre-le une fois et télécharge un modèle (ex. Qwen)."
    }
}

# ---------- Fin ----------
Add-Type -AssemblyName System.Windows.Forms
if ($resume.Count -eq 0) { $msg = "Bubble est prêt. Lance-le depuis le menu Démarrer." }
else { $msg = "Bubble est installé, mais :`n`n- " + ($resume -join "`n- ") + "`n`nDétails : $log" }
[void][System.Windows.Forms.MessageBox]::Show($msg, "Installation de Bubble")
