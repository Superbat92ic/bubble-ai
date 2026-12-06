# Bubble

Assistant IA **local, en français**, pour Windows. Tout tourne sur ton PC : pas de compte, pas de cloud, pas d'abonnement.
Il fonctionne **hors ligne** (la recherche web et la musique en ligne sont des options).

## Ce que sait faire Bubble

- **Discuter** par écrit ou à la voix, avec mémoire des conversations.
- **Chercher sur Internet** (`/web`) : Wikipédia, Wikivoyage, Wiktionnaire, Wikidata, actualités (flux RSS), météo (Open-Meteo), sorties à Paris (Open Data Paris). SearXNG en option.
- **Outils locaux** : rappels et minuteurs, listes et notes, calculs, conversions, dates, agenda (`.ics`), recherche dans tes documents (`/doc`), aide à la traduction.
- **Musique** : radios et morceaux en ligne via mpv et yt-dlp, lecteurs Music Assistant si tu en as. Le son sort sur le PC, ou **directement sur ton téléphone** quand c'est lui qui demande (« joue Nirvana sur mon téléphone »).
- **Playlists par l'IA** : « fais-moi une playlist dans l'esprit de Nirvana et Blur », Bubble la construit et la lance.
- **Composition de musique originale** (hors ligne) avec ACE-Step : « génère-moi un morceau de rock de 30 secondes ». Le travail se fait en arrière-plan, Bubble prévient quand c'est prêt. Les morceaux sont enregistrés en MP3 et téléchargeables (« télécharge mon dernier morceau »).
- **Images hors ligne** (`/image`) avec stable-diffusion.cpp : Z-Image en priorité, Stable Diffusion 1.5 en secours.
- **Home Assistant** (facultatif) : commandes de la maison, minuteurs, calendriers.
- **Reconnaissance de la voix et du visage** (facultatif, tout reste sur ton PC).
- **Accès depuis le Wi-Fi** (téléphone, famille) : HTTPS, identifiant + mot de passe.
- **Applications Android et iOS** (projets inclus dans le dépôt, compilés avec GitHub Actions) : elles se connectent à Bubble, qui tourne sur ton PC.

## Installation (Windows 10/11)

1. Télécharge `Bubble_Installeur.exe` dans la section **Releases** du dépôt.
2. Lance-le. Windows peut afficher « éditeur inconnu » (l'installeur n'est pas signé) : *Informations complémentaires* puis *Exécuter quand même*.
3. L'installeur (sans droits administrateur) installe Python, les bibliothèques, mpv, yt-dlp et le dessin d'images, puis LM Studio. **Internet est nécessaire pendant l'installation.**
4. L'assistant « Configurer Bubble » s'ouvre : profil, Wi-Fi, Home Assistant, voix, visage, test d'image…
5. Dans **LM Studio**, télécharge un modèle (ex. Qwen3.5 4B) et active le serveur local.
6. Lance **Bubble** depuis le menu Démarrer ou le bureau.

Sans l'installeur : `.\Installer Bubble.cmd` (installeur 100 % PowerShell, sans Inno Setup).

### Composition de musique (facultatif)

La composition utilise ACE-Step, installé à part. Le dossier `musique_ia/` contient un kit pour l'installer et le tester :

```powershell
.\musique_ia\1_installer_acestep.ps1
.\musique_ia\2_tester_musique.ps1
```

Les modèles se téléchargent au premier lancement (plusieurs Go).

## Utilisation

- Sur le PC : la fenêtre Bubble s'ouvre toute seule. Quand tu la fermes ou que tu cliques sur « Arrêter », Bubble termine tous ses processus.
- Depuis un autre appareil du même Wi-Fi : bouton d'accès dans Bubble (adresse, identifiant `bubble`, mot de passe).
- Liste des commandes : bouton « Commandes » dans l'interface (`commandes.html`).
- Tes morceaux composés sont dans `%APPDATA%\Bubble\musique_ia\morceaux` (ou dis « ouvre le dossier de mes morceaux »).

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
