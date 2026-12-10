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
| LM Studio (cerveau de Bubble) | Oui (via winget) mais **il faut y télécharger un modèle** |
| Modèles de dessin Z-Image | **Non** : voir plus bas |
| ACE-Step (composition) | **Non** : voir plus bas |
| Home Assistant, Music Assistant | **Non** : à toi, si tu en as |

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

### 1. Dessin d'images : Z-Image

Sans ces fichiers, `/image` utilise Stable Diffusion 1.5 (plus ancien). Trois fichiers à placer dans `%APPDATA%\Bubble\sd\z-image` (≈ 6,5 Go au total) :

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

Ne renomme pas les fichiers : Bubble les reconnaît à leur nom (« z_image » + « turbo », `ae.safetensors`, « qwen3 » + « 4b »). Relance Bubble, puis essaie :

```
/image un poisson dans une rivière dorée
```

Le message de l'image indique le moteur utilisé (Z-Image ou Stable Diffusion 1.5). Variables facultatives : `BUBBLE_ZIMAGE=0` (désactiver Z-Image), `BUBBLE_ZIMAGE_PAS` (étapes), `BUBBLE_ZIMAGE_TAILLE` (taille).

### 2. Composition de musique : ACE-Step

Depuis le dossier `musique_ia` du dépôt :

```powershell
cd <dossier du dépôt>\musique_ia

# Installation : uv + ACE-Step + PyTorch (plusieurs Go, 10 à 20 min, une seule fois)
powershell -ExecutionPolicy Bypass -File .\1_installer_acestep.ps1

# Test hors Bubble (ferme Bubble et LM Studio avant). Les modèles se téléchargent au 1er lancement.
powershell -ExecutionPolicy Bypass -File .\2_tester_musique.ps1 -Duree 20
```

Ensuite, dis à Bubble : « génère-moi un morceau de rock de 20 secondes ». Les commandes utiles :

- « où en est ma musique ? »
- « joue mon dernier morceau »
- « télécharge mon dernier morceau »
- « ouvre le dossier de mes morceaux »

Les MP3 sont dans `%APPDATA%\Bubble\musique_ia\morceaux`.
Pour tout désinstaller : supprime `%LOCALAPPDATA%\Bubble\acestep`.

### 3. Home Assistant

L'assistant « Configurer Bubble » te demande l'adresse de Home Assistant et un jeton d'accès longue durée (dans ton profil Home Assistant). Pour le refaire plus tard : relance **Configurer Bubble** depuis le menu Démarrer.

### 4. Music Assistant (YouTube Music, etc.)

Installe Music Assistant, puis ajoute ton fournisseur de musique en suivant https://www.music-assistant.io/music-providers/youtube-music/ . Bubble s'y connecte via l'assistant de configuration.

### 5. Voix et visage

Dans l'assistant « Configurer Bubble », utilise les boutons **scan de la voix** et **scan du visage**. Tout reste dans `%APPDATA%\Bubble`, sur ton PC.

### 6. Applications Android et iOS

Les projets sont dans le dépôt. GitHub Actions les compile : onglet **Actions** du dépôt, lance le workflow Android (APK) ou iOS (IPA non signé, à installer avec AltStore ou Sideloadly). Dans l'app, entre l'adresse de Bubble (`https://<IP du PC>:8443`), l'identifiant `bubble` et le mot de passe. Bubble doit être lancé sur le PC.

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
