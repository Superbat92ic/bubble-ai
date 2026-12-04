# Bubble

Assistant IA **local, en français**, pour Windows. Tout tourne sur ton PC : pas de compte, pas de cloud, pas d'abonnement.
Il fonctionne **hors ligne** (la recherche web et la musique en ligne sont des options).

## Ce que sait faire Bubble

- **Discuter** par écrit (page de chat) ou à la voix, avec mémoire des conversations.
- **Chercher sur Internet** (`/web`) : Wikipédia, Wikivoyage, Wiktionnaire, Wikidata, actualités (flux RSS), météo (Open-Meteo), sorties à Paris (Open Data Paris). SearXNG en option.
- **Outils locaux** : rappels et minuteurs, listes et notes, calculs, conversions, dates, agenda (`.ics`), recherche dans tes documents (`/doc`), aide à la traduction.
- **Musique** sur le PC (casque) via mpv et yt-dlp, radios en ligne, et lecteurs Music Assistant si tu en as.
- **Home Assistant** (facultatif) : commandes de la maison, minuteurs, calendriers.
- **Images hors ligne** (`/image`) avec stable-diffusion.cpp.
- **Reconnaissance de la voix et du visage** (facultatif, tout reste sur ton PC).
- **Accès depuis le Wi-Fi** (téléphone, famille) : HTTPS, identifiant + mot de passe.

## Installation (Windows 10/11)

1. Télécharge `Bubble_Installeur.exe` dans la section **Releases** du dépôt.
2. Lance-le. Windows peut afficher « éditeur inconnu » (l'installeur n'est pas signé) : *Informations complémentaires* puis *Exécuter quand même*.
3. L'installeur (sans droits administrateur) installe Python, les bibliothèques, mpv, yt-dlp et le dessin d'images, puis LM Studio. **Internet est nécessaire pendant l'installation.**
4. L'assistant « Configurer Bubble » s'ouvre : profil, Wi-Fi, Home Assistant, voix, visage, test d'image…
5. Dans **LM Studio**, télécharge un modèle (ex. Qwen3.5 4B) et active le serveur local.
6. Lance **Bubble** depuis le menu Démarrer ou le bureau.

Sans l'installeur : `.\Installer Bubble.cmd` (installeur 100 % PowerShell, sans Inno Setup).

## Utilisation

- Sur le PC : la fenêtre Bubble s'ouvre toute seule.
- Depuis un autre appareil du même Wi-Fi : bouton d'accès dans Bubble (adresse, identifiant `bubble`, mot de passe).
- Liste des commandes : bouton « Commandes » dans l'interface (`commandes.html`).

## Vie privée et sécurité

- Les données (conversations, voix, visages, mots de passe) restent dans `%APPDATA%\Bubble`, jamais dans le code.
- Le serveur Wi-Fi est protégé par mot de passe et chiffré (certificat personnel). **Ne l'expose jamais directement sur Internet** ; pour un accès à distance, utilise un VPN (WireGuard, Tailscale).

## Construire l'installeur soi-même

```powershell
# Inno Setup (usage commercial : licence à acheter) -> installeur\construire_installeur.ps1
# Ou l'installeur gratuit sans compilateur : "Installer Bubble.cmd"
```

## Composants et licences

Bubble est sous licence **MIT** (voir `LICENSE`). Il s'appuie sur des logiciels tiers qui ont chacun leur licence :
mpv, yt-dlp, stable-diffusion.cpp, Parakeet / onnx-asr, Piper, sherpa-onnx, OpenCV, etc.
**LM Studio** est gratuit mais non open source : il n'est pas inclus, il se télécharge séparément.
Les modèles d'IA (Qwen, Stable Diffusion…) ont leurs propres licences : vérifie-les avant de les redistribuer.

## État du projet

Prototype personnel, développé sans pouvoir tout tester sur toutes les configurations. Les retours et corrections sont bienvenus (*Issues* / *Pull requests*).
