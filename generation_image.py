# -*- coding: utf-8 -*-
"""Service de génération d'images de Bubble : Stable Diffusion 1.5 sur le processeur.

Utilisé par toutes les versions de Bubble (Bubble.exe, chat PC, Wi-Fi). Ce module
ne dépend pas d'agent.py. Le modèle ne passe PAS par LM Studio : il est lancé par
le programme « sd-cli » de stable-diffusion.cpp.

Installation (une fois) :
  1. Télécharge sur https://github.com/leejet/stable-diffusion.cpp/releases le
     fichier  sd-master-...-bin-win-cpu-x64.zip  (le plus récent).
  2. Extrais-le dans le dossier  sd  de Bubble (dossier sd du programme),
     de sorte que sd\\sd-cli.exe existe (sd.exe sur d'anciennes versions : accepté).
  3. Le modèle .gguf de LM Studio est retrouvé tout seul.

Réglages possibles (variables d'environnement) : BUBBLE_SD (programme),
BUBBLE_SD_MODELE (fichier .gguf), BUBBLE_SD_PAS (étapes, 20 par défaut).
"""

import glob
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
import uuid

DOSSIER_APP = os.path.dirname(os.path.abspath(__file__))
APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
DOSSIER_IMAGES = os.path.join(APPDATA, "Bubble", "images")

TAILLE = 512                 # SD 1.5 est entraîné pour 512 x 512
PAS = int(os.environ.get("BUBBLE_SD_PAS", "20"))
DELAI_MAXIMUM = 60 * 60       # Z-Image sur processeur seul peut prendre 20 à 30 minutes
TAILLE_ZIMAGE = int(os.environ.get("BUBBLE_ZIMAGE_TAILLE", "512"))   # 384 : environ 2 fois plus rapide
NEGATIF = ("lowres, blurry, bad anatomy, bad hands, extra fingers, deformed, "
           "text, watermark, signature, cropped, out of frame, tiny subject, distant, empty background, oversaturated, "
           "worst quality, low quality")
STYLE = "highly detailed, sharp focus, natural colors, subject centered and filling most of the frame"

verrou = threading.Lock()


class ErreurImage(Exception):
    """Message prêt à être montré à la personne."""

    def __init__(self, message, memoire=False):
        super().__init__(message)
        self.memoire = memoire      # le programme de dessin manque de mémoire


# ---------------------------------------------------------------- demande

VERBES = r"(?:genere|generer|cree|creer|fais|faire|dessine|dessiner|peins|peindre|produis|realise)"
NOMS = r"(?:image|photo|illustration|dessin|peinture|affiche|logo|portrait|wallpaper|fond d ecran)s?"
SUJET = r"(?:de |d |du |des |de la |de l |montrant |avec |qui )?"
DEMANDES = (
    re.compile(r"^(?:(?:salut|ok|hey|bubble)\s+)*(?:(?:peux tu|pourrais tu|tu peux|veux tu)\s+)?"
               r"(?:me\s+|moi\s+)?" + VERBES + r"(?:\s+moi)?\s+(?:une?\s+|l\s+)?" + NOMS +
               r"\s*" + SUJET + r"(.*)$"),
    re.compile(r"^(?:(?:salut|ok|hey|bubble)\s+)*(?:(?:peux tu|pourrais tu|tu peux)\s+)?"
               r"dessine(?:\s+moi)?\s+(.+)$"),
    re.compile(r"^/(?:image|img|dessine)\s*(.*)$"),
)


def simplifier(texte):
    texte = unicodedata.normalize("NFD", str(texte).lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    if texte.strip().startswith("/"):
        return "/" + " ".join("".join(c if c.isalnum() else " " for c in texte.strip()[1:]).split())
    return " ".join("".join(c if c.isalnum() else " " for c in texte).split())


def detecter_demande(texte):
    """None si ce n'est pas une demande d'image, sinon le sujet (peut être vide)."""
    if len(texte) > 400:
        return None
    phrase = simplifier(texte)
    for motif in DEMANDES:
        trouve = motif.match(phrase)
        if trouve:
            return _sujet_original(texte, trouve.group(1))
    return None


def _sujet_original(texte, sujet_simplifie):
    """Le sujet avec ses accents : on garde la fin de la phrase d'origine."""
    mots = " ".join(texte.split())
    nombre = len(sujet_simplifie.split())
    reste = mots.split(" ")
    sujet = " ".join(reste[len(reste) - nombre:]).strip(" .!?\"'«»") if nombre else ""
    return re.sub(r"^(?:d['’]|de |du |des )", "", sujet, flags=re.IGNORECASE)


CONSIGNE_PROMPT = (
    "Tu écris des prompts pour Stable Diffusion 1.5. Réponds UNIQUEMENT par le prompt, en "
    "anglais, sous forme de mots-clés séparés par des virgules (30 mots maximum) : le sujet, "
    "le décor, la lumière, le style. Attention aux couleurs : « roux » pour un animal = "
    "orange ginger (surtout pas « red »). Le sujet doit remplir une bonne partie de l'image : "
    "cadrage moyen (« medium shot », « subject centered, filling the frame »), ni gros plan "
    "extrême, ni plan large où le sujet devient minuscule. "
    "N'écris ni phrase d'explication ni guillemets.")


def nettoyer_prompt(texte, sujet):
    texte = " ".join(str(texte).replace("\n", " ").split()).strip(" \"'`")
    texte = re.sub(r"^(?:prompt|positive prompt)\s*:\s*", "", texte, flags=re.IGNORECASE)
    if not texte or len(texte) < 3:
        texte = sujet                    # le modèle n'a rien donné : sujet tel quel
    return texte[:350]


CONSIGNE_PROMPT_ZIMAGE = (
    "Tu écris des prompts pour Z-Image, un modèle d'images récent. Réponds UNIQUEMENT par le prompt, "
    "en anglais : une à trois phrases qui décrivent précisément le sujet, son apparence, le décor, "
    "la lumière et le style (photo, illustration, pixel art...). Respecte exactement la demande, "
    "sans rien ajouter d'inventé. Le sujet est bien visible et remplit une bonne partie de l'image. "
    "N'écris ni explication ni guillemets.")


def prompt_anglais(sujet, ecrire):
    """ecrire(consigne, texte) -> réponse du modèle de discussion."""
    try:
        consigne = CONSIGNE_PROMPT_ZIMAGE if _moteur_zimage() else CONSIGNE_PROMPT
        return nettoyer_prompt(ecrire(consigne, f"Demande : {sujet}\n\nPrompt :"), sujet)
    except Exception:
        return nettoyer_prompt("", sujet)


# ---------------------------------------------------------------- programme et modèle

def _cherche(dossiers, noms):
    for dossier in dossiers:
        for racine, sous_dossiers, fichiers in os.walk(dossier):
            if racine[len(dossier):].count(os.sep) > 2:
                sous_dossiers[:] = []
                continue
            for nom in noms:
                if nom in fichiers:
                    return os.path.join(racine, nom)
    return None


def trouver_sd():
    voulu = os.environ.get("BUBBLE_SD")
    if voulu and os.path.isfile(voulu):
        return voulu
    chemin = _cherche([os.path.join(DOSSIER_APP, "sd"), os.path.join(APPDATA, "Bubble", "sd")],
                      ["sd-cli.exe", "sd.exe", "sd-cli", "sd"])
    if chemin:
        return chemin
    raise ErreurImage(
        "Le programme de dessin n'est pas installé. Télécharge « sd-master-…-bin-win-cpu-x64.zip » "
        "sur github.com/leejet/stable-diffusion.cpp/releases et extrais-le dans le dossier « sd » "
        "de Bubble (sd\\sd-cli.exe).")


def trouver_modele():
    voulu = os.environ.get("BUBBLE_SD_MODELE")
    if voulu and os.path.isfile(voulu):
        return voulu
    accueil = os.path.expanduser("~")
    motifs = [os.path.join(DOSSIER_APP, "sd", "**", "*.gguf"),
              os.path.join(DOSSIER_APP, "sd", "**", "*.safetensors"),
              os.path.join(accueil, ".lmstudio", "models", "**", "stable-diffusion-v1-5*.gguf"),
              os.path.join(accueil, ".cache", "lm-studio", "models", "**", "stable-diffusion-v1-5*.gguf")]
    for motif in motifs:
        # Jamais les fichiers de Z-Image (même dossier sd) : autre modèle.
        trouves = sorted(f for f in glob.glob(motif, recursive=True)
                         if not re.search(r"z[-_]?image|qwen|encoder|vae|^ae\.", os.path.basename(f).lower()))
        if trouves:
            return trouves[0]
    raise ErreurImage("Le modèle de dessin est introuvable (stable-diffusion-v1-5…gguf). "
                      "Mets-le dans le dossier « sd » de Bubble.")


PAS_ZIMAGE = int(os.environ.get("BUBBLE_ZIMAGE_PAS", "8"))


def _fichiers(racines, profondeur=5):
    for racine in racines:
        for dossier, sous, noms in os.walk(racine):
            if dossier[len(racine):].count(os.sep) >= profondeur:
                sous[:] = []
            for nom in noms:
                yield nom.lower(), os.path.join(dossier, nom)


def _moteur_zimage():
    """Z-Image-Turbo : (modèle, vae, texte) si les 3 fichiers sont là, sinon None.

    Dossier : sd\\z-image (ou n'importe où dans sd). L'encodeur de texte (Qwen3 4B) peut
    aussi être celui téléchargé dans LM Studio.
    """
    if os.environ.get("BUBBLE_ZIMAGE") == "0":
        return None
    # sd du programme, puis %APPDATA%\\Bubble\\sd (survit aux mises à jour et à la réinstallation)
    sd = [os.path.join(DOSSIER_APP, "sd"), os.path.join(APPDATA, "Bubble", "sd")]
    lm = [os.path.join(os.path.expanduser("~"), ".lmstudio", "models"),
          os.path.join(os.path.expanduser("~"), ".cache", "lm-studio", "models")]
    modele = vae = texte = None
    for nom, chemin in _fichiers(sd):
        if nom.endswith(".gguf") and re.search(r"z[-_]?image", nom) and "turbo" in nom \
                and not re.search(r"qwen|encoder|abliterated", nom):
            modele = modele or chemin
        elif nom in ("ae.safetensors", "ae.sft"):
            vae = vae or chemin
    candidats = []
    for nom, chemin in _fichiers(sd + lm):
        # Qwen3 4B, mais PAS Qwen3.5 ni Qwen3-VL (autres modèles, autres tenseurs).
        if nom.endswith(".gguf") and re.search(r"qwen3(?![.\d])", nom) and "4b" in nom \
                and not re.search(r"mmproj|vl|coder", nom) \
                and not re.search(r"z[-_]?image[-_]turbo[-_]q\d", nom):
            candidats.append((0 if chemin.startswith(tuple(sd)) else 1,
                              0 if re.search(r"z[-_]?image", nom) else 1, chemin))
    if candidats:
        texte = min(candidats)[2]
    if modele and vae and texte:
        return modele, vae, texte
    return None


def moteur_actuel():
    """Les arguments du moteur de dessin : Z-Image si installé, sinon SD 1.5."""
    zimage = _moteur_zimage()
    if zimage:
        return "zimage", ["--diffusion-model", zimage[0], "--vae", zimage[1], "--llm", zimage[2],
                          "--cfg-scale", "1.0", "--offload-to-cpu", "--diffusion-fa",
                          "--steps", str(PAS_ZIMAGE)]
    return "sd15", ["-m", trouver_modele(), "-n", NEGATIF, "--steps", str(PAS),
                    "--cfg-scale", "7", "--sampling-method", "euler_a"]


def disponible():
    """(vrai/faux, explication)"""
    try:
        trouver_sd()
        if not _moteur_zimage():
            trouver_modele()
        return True, ""
    except ErreurImage as erreur:
        return False, str(erreur)


# ---------------------------------------------------------------- génération

def generer(prompt, progression=None, graine=None, taille=TAILLE, extra=(), moteur=None):
    """Dessine l'image et renvoie le chemin du PNG.

    progression(étape, total) est appelée pendant le calcul ; elle peut lever une
    exception pour tout arrêter (le programme de dessin est alors fermé).
    """
    programme = trouver_sd()
    nom_moteur, arguments = (moteur or moteur_actuel())
    if nom_moteur == "zimage":
        taille = min(taille, TAILLE_ZIMAGE)
    os.makedirs(DOSSIER_IMAGES, exist_ok=True)
    sortie = os.path.join(DOSSIER_IMAGES, uuid.uuid4().hex + ".png")
    # Z-Image plante souvent APRÈS les étapes (8/8), au décodage final de l'image, faute de mémoire :
    # le décodage par morceaux (--vae-tiling) évite ça sur un PC sans carte graphique.
    extra = list(extra)
    if nom_moteur == "zimage" and "--vae-tiling" not in extra and accepte(programme, "--vae-tiling"):
        extra.append("--vae-tiling")
    commande = [programme, *arguments,
                "-p", prompt if nom_moteur == "zimage" else f"{prompt}, {STYLE}",
                "-o", sortie, "-W", str(taille), "-H", str(taille),
                "-t", str(max(2, min(8, (os.cpu_count() or 4) - 1))),
                "--seed", str(graine if graine is not None else int(time.time()) % 2**31),
                *extra]
    # Une seule image à la fois : le processeur est déjà bien occupé.
    while not verrou.acquire(timeout=1):
        if progression:
            progression(0, 0)
    processus = None
    try:
        processus = subprocess.Popen(
            commande, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=os.path.dirname(programme),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        minuteur = threading.Timer(DELAI_MAXIMUM, processus.kill)
        minuteur.start()
        fin, derniere = "", (0, PAS)
        try:
            while True:
                morceau = processus.stdout.read1(2048)
                if not morceau:
                    break
                fin = (fin + morceau.decode("utf-8", "replace"))[-4000:]
                etapes = re.findall(r"(\d+)/(\d+)\s*-", fin[-300:])
                if etapes:
                    nouvelle = (int(etapes[-1][0]), int(etapes[-1][1]))
                    if nouvelle != derniere and nouvelle[1] >= nouvelle[0]:
                        derniere = nouvelle
                        if progression:
                            progression(*derniere)
        finally:
            minuteur.cancel()
        processus.wait()
        if processus.returncode != 0 or not os.path.isfile(sortie):
            fin = " ".join(fin.replace("\r", "\n").split("\n")[-4:])[-400:]
            if processus.returncode in (-9, 137) or "killed" in fin.lower():
                raise ErreurImage("Le dessin a pris trop de temps : arrêté.")
            raise ErreurImage(
                "Le dessin a échoué (code " + str(processus.returncode) + "). Détail : " + fin,
                memoire=bool(re.search(
                    r"capacity exceeded|out of memory|workspace allocation|weight preparation|bad_alloc|memory|"
                    r"compute failed|prompt encoding failed|\(graph\) failed",
                    fin, flags=re.IGNORECASE)))
        DERNIER_MOTEUR[0] = nom_moteur
        return sortie
    except BaseException:
        if processus and processus.poll() is None:
            processus.kill()
            processus.wait()
        raise
    finally:
        verrou.release()


DERNIER_MOTEUR = [None]     # moteur qui a réellement dessiné la dernière image ("zimage" ou "sd15")

_options = {}


def accepte(programme, option):
    """Ce programme de dessin connaît-il cette option ? (lu dans son aide)"""
    if programme not in _options:
        try:
            sortie = subprocess.run(
                [programme, "--help"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                cwd=os.path.dirname(programme),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _options[programme] = (sortie.stdout + sortie.stderr).decode("utf-8", "replace")
        except Exception:
            _options[programme] = ""
    return option in _options[programme]


def generer_avec_secours(prompt, progression=None, liberer=None, journal=None, avant=False):
    """Comme generer, mais réessaie avec moins de mémoire si le programme en manque.

    liberer() : libère de la mémoire (ex. décharger le modèle de discussion de LM Studio).
    avant=True : libère AVANT le premier essai (Z-Image a besoin de beaucoup de RAM).
    """
    libere = []

    def liberer_une_fois():
        if liberer and not libere:
            libere.append(1)
            try:
                liberer()
            except Exception as erreur:
                if journal:
                    journal(f"Mémoire non libérée : {erreur}")

    sd15 = lambda: ("sd15", ["-m", trouver_modele(), "-n", NEGATIF, "--steps", str(PAS),
                             "--cfg-scale", "7", "--sampling-method", "euler_a"])
    if avant:
        liberer_une_fois()
    try:
        return generer(prompt, progression)
    except ErreurImage as erreur:
        premiere = erreur
        if not erreur.memoire and _moteur_zimage():
            try:
                moteur = sd15()
            except ErreurImage:
                raise erreur
            if journal:
                journal(f"Z-Image a échoué ({erreur}) : essai avec SD 1.5")
            liberer_une_fois()
            try:
                return generer(prompt, progression, moteur=moteur)
            except ErreurImage as erreur2:
                if not erreur2.memoire:
                    raise
        elif not erreur.memoire:
            raise
    if journal:
        journal("Dessin : manque de mémoire, nouvel essai")
    liberer_une_fois()
    extra = ["--auto-fit", "off"] if accepte(trouver_sd(), "--auto-fit") else []
    try:
        return generer(prompt, progression, extra=extra)
    except ErreurImage as erreur:
        if not erreur.memoire:
            raise
    if journal:
        journal("Dessin : nouvel essai en 384 x 384")
    try:
        return generer(prompt, progression, taille=384, extra=extra)
    except ErreurImage as erreur:
        if _moteur_zimage():            # dernier recours : SD 1.5, bien plus léger
            try:
                moteur = sd15()
                if journal:
                    journal(f"Z-Image impossible sur ce PC ({erreur}) : SD 1.5")
                return generer(prompt, progression, moteur=moteur)
            except ErreurImage:
                pass
        raise ErreurImage(
            "Le programme de dessin manque de mémoire, même en petit. Ferme d'autres programmes "
            "(navigateur...) et réessaie. Détail : " + str(erreur), memoire=True) from premiere
