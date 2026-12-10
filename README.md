# Bubble

Assistant IA **local, en français**, pour Windows. Tout tourne sur ton PC : pas de compte, pas de cloud, pas d'abonnement.
Il fonctionne **hors ligne** (la recherche web et la musique en ligne sont des options).

## Ce que sait faire Bubble

- **Discuter** par écrit ou à la voix, avec mémoire des conversations.
- **Chercher sur Internet** (`/web`) : Wikipédia, Wikivoyage, Wiktionnaire, Wikidata, actualités (flux RSS), météo (Open-Meteo), sorties à Paris (Open Data Paris). SearXNG en option.
- **Outils locaux** : rappels et minuteurs, listes et notes, calculs, conversions, dates, agenda (`.ics`), recherche dans tes documents (`/doc`), aide à la traduction.
- **Musique** : radios et morceaux en ligne via mpv et yt-dlp, lecteurs Music Assistant si tu en as. Le son sort sur le PC, ou **directement sur ton téléphone** quand c'est lui qui demande (« joue Nirvana sur mon téléphone »).
- **Playlists par l'IA** : « fais-moi une playlist dans l'esprit de Nirvana et Blur ».
- **Composition de musique originale** (hors ligne) avec ACE-Step : « génère-moi un morceau de rock de 30 secondes ». Travail en arrière-plan, Bubble prévient quand c'est prêt. MP3 téléchargeables (« télécharge mon dernier morceau »).
- **Images hors ligne** (`/image`) avec stable-diffusion.cpp : Z-Image en priorité, Stable Diffusion 1.5 en secours.
- **Home Assistant** (facultatif) : commandes de la maison, minuteurs, calendriers.
- **Reconnaissance de la voix et du visage** (facultatif, tout reste sur ton PC).
- **Accès depuis le Wi-Fi** (téléphone, famille) : HTTPS, identifiant + mot de passe.
- **Applications Android et iOS** (projets inclus dans le dépôt, compilés avec GitHub Actions) : elles se connectent à Bubble, qui tourne sur ton PC.

## Ce qui est inclus, ce qui est à installer

| Élément | Installé par l'installeur ? |
|---|---|
| Bubble, Python, bibliothèques | Oui |
| mpv, yt-dlp (musique) | Oui |
| sd-cli (programme de dessin) | Oui |
| LM Studio (cerveau de Bubble) | Oui (via winget), mais **il faut y télécharger un modèle** |
| Modèles de dessin Z-Image | **Non** : voir « Extensions » |
| ACE-Step (composition) | **Non** : voir « Extensions » |
| Home Assistant, Music Assistant | **Non** : à toi, si tu en as |

Sans ACE-Step, Bubble répond « il faut installer ACE-Step » quand tu lui demandes de composer. Sans les modèles Z-Image, `/image` utilise Stable Diffusion 1.5.

## Installation (Windows 10/11)

1. Télécharge `Bubble_Installeur.exe` dans la section **Releases** du dépôt.
2. Lance-le. Windows peut afficher « éditeur inconnu » (l'installeur n'est pas signé) : *Informations complémentaires* puis *Exécuter quand même*.
3. L'installeur (sans droits administrateur) installe Python, les bibliothèques, mpv, yt-dlp, le programme de dessin et LM Studio. **Internet est nécessaire pendant l'installation.**
4. L'assistant « Configurer Bubble » s'ouvre : profil, Wi-Fi, Home Assistant, voix, visage, test d'image…
5. Dans **LM Studio**, télécharge un modèle (ex. Qwen3.5 4B) et active le serveur local.
6. Lance **Bubble** depuis le menu Démarrer ou le bureau.

Sans l'installeur : `.\Installer Bubble.cmd` (installeur 100 % PowerShell, sans Inno Setup).

Si LM Studio n'a pas été installé automatiquement :

```powershell
winget install --id ElementLabs.LMStudio -e
```

(ou télécharge-le sur https://lmstudio.ai/)

## Extensions facultatives

Toutes les commandes ci-dessous sont **autonomes** : copie-colle-les dans PowerShell, sur n'importe quel PC, sans avoir le dossier du dépôt. Pas besoin d'être administrateur. Après l'installation d'une extension, **ferme complètement Bubble et relance-le**.

### 1. Composition de musique : ACE-Step

Environ 10 à 20 minutes et plusieurs Go (une seule fois).

```powershell
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$racine = "$env:LOCALAPPDATA\Bubble\acestep"; $code = "$racine\code"
New-Item -ItemType Directory -Force $racine | Out-Null

# uv : installe Python et les dépendances
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

# Code d'ACE-Step
if (-not (Test-Path "$code\pyproject.toml")) {
  Invoke-WebRequest "https://github.com/ACE-Step/ACE-Step-1.5/archive/refs/heads/main.zip" -OutFile "$env:TEMP\acestep.zip" -UseBasicParsing
  Remove-Item "$env:TEMP\acestep_extrait" -Recurse -Force -ErrorAction SilentlyContinue
  Expand-Archive "$env:TEMP\acestep.zip" "$env:TEMP\acestep_extrait" -Force
  Remove-Item $code -Recurse -Force -ErrorAction SilentlyContinue
  Move-Item (Get-ChildItem "$env:TEMP\acestep_extrait" -Directory | Select-Object -First 1).FullName $code
}

# Dépendances (long : PyTorch)
cd $code; uv sync
Write-Host "Terminé."
```

Les modèles musicaux (plusieurs Go) se téléchargent au **premier morceau** : le premier essai est donc long.

Ensuite, dis à Bubble : « génère-moi un morceau de rock de 20 secondes ». Commandes utiles :

- « où en est ma musique ? »
- « joue mon dernier morceau »
- « télécharge mon dernier morceau »
- « ouvre le dossier de mes morceaux »

Les MP3 sont dans `%APPDATA%\Bubble\musique_ia\morceaux`.
Pour tout désinstaller : supprime `%LOCALAPPDATA%\Bubble\acestep`.

Le dossier `musique_ia/` du dépôt contient aussi un script de test (`2_tester_musique.ps1`) qui mesure la vitesse de ton PC, hors Bubble.

### 2. Dessin d'images : Z-Image

Trois fichiers à placer dans `%APPDATA%\Bubble\sd\z-image` (≈ 6,5 Go au total) :

```powershell
$d = "$env:APPDATA\Bubble\sd\z-image"
New-Item -ItemType Directory -Force $d | Out-Null
cd $d

# Modèle de dessin (≈ 3,7 Go, version Q4_0)
curl.exe -L -o z_image_turbo-Q4_0.gguf "https://huggingface.co/leejet/Z-Image-Turbo-GGUF/resolve/main/z_image_turbo-Q4_0.gguf"

# VAE (≈ 300 Mo)
curl.exe -L -o ae.safetensors "https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors"

# Lecteur de texte Qwen3 4B (≈ 2,5 Go)
curl.exe -L -o Qwen3-4B-Instruct-2507-Q4_K_M.gguf "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
```

Ne renomme pas les fichiers : Bubble les reconnaît à leur nom. Test :

```
/image un poisson dans une rivière dorée
```

Le message de l'image indique le moteur utilisé (Z-Image ou Stable Diffusion 1.5).

**Si le dessin ne marche pas du tout**, vérifie que le programme `sd-cli` est bien là :

```powershell
Test-Path "$env:LOCALAPPDATA\Programs\Bubble\sd\sd-cli.exe"
```

Si la réponse est `False`, télécharge-le :

```powershell
$sd = "$env:LOCALAPPDATA\Programs\Bubble\sd"
New-Item -ItemType Directory -Force $sd | Out-Null
$r = Invoke-RestMethod "https://api.github.com/repos/leejet/stable-diffusion.cpp/releases/latest"
$a = $r.assets | Where-Object { $_.name -like "*bin-win-cpu-x64*" -or $_.name -like "*bin-win-avx2-x64*" } | Select-Object -First 1
Invoke-WebRequest $a.browser_download_url -OutFile "$env:TEMP\sd.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\sd.zip" $sd -Force
```

### 3. Home Assistant

L'assistant « Configurer Bubble » te demande l'adresse de Home Assistant et un jeton d'accès longue durée (dans ton profil Home Assistant). Pour le refaire plus tard : relance **Configurer Bubble** depuis le menu Démarrer.

### 4. Music Assistant (YouTube Music, etc.)

Installe Music Assistant, puis ajoute ton fournisseur de musique en suivant https://www.music-assistant.io/music-providers/youtube-music/ . Bubble s'y connecte via l'assistant de configuration.

### 5. Voix et visage

Dans l'assistant « Configurer Bubble », utilise les boutons **scan de la voix** et **scan du visage**. Tout reste dans `%APPDATA%\Bubble`, sur ton PC.

### 6. Applications Android et iOS

Les projets sont dans le dépôt. GitHub Actions les compile : onglet **Actions** du dépôt, lance le workflow Android (APK) ou iOS (IPA non signé, à installer avec AltStore ou Sideloadly). Dans l'app, entre l'adresse de Bubble (affichée dans le bouton « Accès » de Bubble), l'identifiant `bubble` et le mot de passe. Bubble doit être lancé sur le PC.

## Utilisation

- Sur le PC : la fenêtre Bubble s'ouvre toute seule. Quand tu la fermes ou que tu cliques sur « Arrêter », Bubble termine tous ses processus.
- Depuis un autre appareil du même Wi-Fi : bouton d'accès dans Bubble (adresse, identifiant `bubble`, mot de passe).
- Liste des commandes : bouton « Commandes » dans l'interface (`commandes.html`).

## Performances

Bubble est pensé pour un PC modeste, **sans carte graphique dédiée** (testé sur un Intel i5 13e génération, 16 Go de RAM). Dans ce cas, certaines fonctions sont lentes :

| Fonction | Ordre de grandeur sur ce PC |
|---|---|
| Image (Z-Image) | plusieurs minutes |
| Morceau de 30 s | environ 14 minutes |

Avec une carte graphique, c'est beaucoup plus rapide.

## Vie privée et sécurité

- Les données (conversations, voix, visages, mots de passe) restent dans `%APPDATA%\Bubble`, jamais dans le code.
- Le serveur Wi-Fi est protégé par mot de passe et chiffré (certificat personnel). **Ne l'expose jamais directement sur Internet** ; pour un accès à distance, utilise un VPN (WireGuard, Tailscale).
- Ne publie jamais ton dossier de données (photos, voix, mots de passe) : le `.gitignore` du dépôt l'exclut.

## Construire l'installeur soi-même

```powershell
# Avec Inno Setup (gratuit pour un usage personnel, licence payante pour un usage commercial)
.\installeur\construire_installeur.ps1 -Source <dossier de Bubble>

# Ou l'installeur gratuit sans compilateur : "Installer Bubble.cmd"
```

## Composants et licences

Bubble est sous licence **MIT** (voir `LICENSE`). Il s'appuie sur des logiciels tiers qui ont chacun leur licence :
mpv, yt-dlp, stable-diffusion.cpp, ACE-Step, Parakeet / onnx-asr, Piper, sherpa-onnx, OpenCV, etc.
**LM Studio** est gratuit mais non open source : il n'est pas inclus, il se télécharge séparément.
Les modèles d'IA (Qwen, Z-Image, Stable Diffusion, ACE-Step…) ont leurs propres licences : vérifie-les avant de les redistribuer.

## État du projet

Prototype personnel, développé sans pouvoir tout tester sur toutes les configurations. Les applications Android et iOS sont encore peu testées : le téléchargement des MP3 y est notamment à finaliser (il fonctionne depuis un navigateur). Les retours et corrections sont bienvenus (*Issues* / *Pull requests*).
