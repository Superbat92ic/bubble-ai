# -*- coding: utf-8 -*-
"""Musique pour Bubble : YouTube Music (application de bureau ou site), dossier de musique
local, radios. Le son sort sur la sortie audio par défaut de Windows (enceinte connectée ou
haut-parleurs du PC) : change-la dans Windows pour choisir l'enceinte.

Réglages dans %APPDATA%\\Bubble\\musique.json (tout est facultatif) :
  {"adresse_api": "http://127.0.0.1:26538",      # plugin « API Server » de l'appli YouTube Music
   "jeton": "",                                   # seulement si l'API demande une autorisation
   "dossier": "C:\\\\Users\\\\TOI\\\\Music",         # ta musique locale
   "playlists": {"sport": "https://music.youtube.com/playlist?list=..."}}
Les playlists s'enregistrent aussi à la voix : « enregistre ma playlist sport : <adresse> ».
"""

import json
import os
import random
import shutil
import socket
import subprocess
import threading
import time
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

import compositeur

APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
DOSSIER = os.path.join(APPDATA, "Bubble")
HOTES_AUTORISES = ("music.youtube.com", "www.youtube.com", "youtube.com", "youtu.be", "m.youtube.com")
AUDIO = (".mp3", ".flac", ".ogg", ".opus", ".m4a", ".wav", ".aac", ".wma")
RADIOS = ("https://all.api.radio-browser.info", "https://de1.api.radio-browser.info")
ouvrir = webbrowser.open            # remplaçable dans les tests
TUYAU_MPV = r"\\.\pipe\bubble-mpv" if os.name == "nt" else os.path.join(DOSSIER, "mpv.sock")
_mpv = {"processus": None}
CONSEIL_MPV = ("Pour que la musique démarre toute seule sur ton PC (et sorte dans ton casque), installe mpv et "
               "yt-dlp (gratuits, open source), puis relance Bubble.")


# ---------------------------------------------------------------- lecture sur ce PC (mpv)
# mpv joue sur la sortie audio par défaut de Windows (ton casque, si c'est lui). Aucune enceinte de la
# maison n'est utilisée tant que tu n'as pas dit « joue sur <enceinte> ».

def trouver_mpv():
    voulu = str(configuration().get("mpv") or "").strip()
    if voulu and os.path.isfile(voulu):
        return voulu
    trouve = shutil.which("mpv")
    if trouve:
        return trouve
    for racine in (os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", ""),
                   os.path.join(os.environ.get("USERPROFILE", ""), "scoop", "apps")):
        for sous in ("mpv\\mpv.exe", "Programs\\mpv\\mpv.exe", "mpv\\current\\mpv.exe"):
            chemin = os.path.join(racine, sous) if racine else ""
            if chemin and os.path.isfile(chemin):
                return chemin
    return None


def mpv_actif():
    p = _mpv["processus"]
    return p is not None and p.poll() is None


def mpv_arreter():
    p = _mpv["processus"]
    if p is not None and p.poll() is None:
        try:
            p.terminate()
            p.wait(timeout=3)
        except Exception:
            pass
    _mpv["processus"] = None


def mpv_lancer(sources, melange=False):
    """Lance la lecture sur ce PC. True si mpv tourne encore après 2 secondes."""
    programme = trouver_mpv()
    if not programme:
        return False
    mpv_arreter()
    if os.name != "nt":
        try:
            os.remove(TUYAU_MPV)
        except OSError:
            pass
    os.makedirs(DOSSIER, exist_ok=True)
    journal = os.path.join(DOSSIER, "mpv.log")
    options = [programme, "--no-video", "--force-window=no", "--msg-level=all=warn",
               "--log-file=" + journal, "--input-ipc-server=" + TUYAU_MPV,
               "--volume=" + str(int(configuration().get("volume_defaut", 60)))]
    ytdlp = os.path.join(os.path.dirname(programme), "yt-dlp.exe" if os.name == "nt" else "yt-dlp")
    if os.path.isfile(ytdlp):
        options.append("--script-opts=ytdl_hook-ytdl_path=" + ytdlp)
    if melange:
        options.append("--shuffle")
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        _mpv["processus"] = subprocess.Popen(options + list(sources), stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             creationflags=drapeaux, cwd=os.path.dirname(programme))
    except OSError:
        return False
    time.sleep(3)
    return mpv_actif()


def dernieres_erreurs_mpv():
    try:
        with open(os.path.join(DOSSIER, "mpv.log"), encoding="utf-8", errors="replace") as f:
            lignes = [l.strip() for l in f.read().splitlines() if l.strip()]
        return " | ".join(lignes[-3:])[:300]
    except OSError:
        return ""


def mpv_commande(*arguments):
    """Envoie une commande à mpv et renvoie sa réponse (dict), ou None."""
    message = (json.dumps({"command": list(arguments)}) + "\n").encode()
    try:
        if os.name == "nt":
            with open(TUYAU_MPV, "r+b", buffering=0) as t:
                t.write(message)
                return json.loads(t.readline().decode("utf-8", "replace") or "{}")
        with socket.socket(socket.AF_UNIX) as t:
            t.settimeout(2)
            t.connect(TUYAU_MPV)
            t.sendall(message)
            for ligne in t.makefile("rb"):
                d = json.loads(ligne.decode("utf-8", "replace"))
                if "error" in d:
                    return d
    except (OSError, ValueError):
        return None
    return None


def _mpv_ou(action, argument, repli):
    """Si une lecture mpv est en cours, on la pilote ; sinon on essaie l'appli YouTube Music (API)."""
    if not mpv_actif():
        return repli()
    if action == "pause":
        mpv_commande("set_property", "pause", True)
        return "Musique en pause."
    if action == "reprendre":
        mpv_commande("set_property", "pause", False)
        return "C'est reparti."
    if action == "suivant":
        mpv_commande("playlist-next")
        return "Morceau suivant."
    if action == "precedent":
        mpv_commande("playlist-prev")
        return "Morceau précédent."
    if action == "stop":
        mpv_arreter()
        return "J'ai arrêté la musique."
    if action == "volume":
        mpv_commande("set_property", "volume", int(argument))
        return f"Volume de la musique à {int(argument)} %."
    if action in ("volume_plus", "volume_moins"):
        mpv_commande("add", "volume", 10 if action == "volume_plus" else -10)
        return "Volume " + ("augmenté." if action == "volume_plus" else "baissé.")
    if action == "en_cours":
        d = mpv_commande("get_property", "media-title")
        titre = (d or {}).get("data")
        return f"C'est « {titre} »." if titre else "Je ne sais pas ce qui joue."
    return repli()


def _fichier():
    return os.path.join(DOSSIER, "musique.json")


def configuration():
    try:
        with open(_fichier(), encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _enregistrer(config):
    os.makedirs(DOSSIER, exist_ok=True)
    with open(_fichier(), "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=1)


def simple(texte):
    t = unicodedata.normalize("NFD", str(texte).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() else " " for c in t).split())


def _url_autorisee(url):
    a = urllib.parse.urlparse(url)
    return a.scheme == "https" and a.hostname in HOTES_AUTORISES


# ---------------------------------------------------------------- API de l'appli YouTube Music

def api(methode, chemin, corps=None):
    config = configuration()
    base = str(config.get("adresse_api") or "http://127.0.0.1:26538").rstrip("/")
    if urllib.parse.urlparse(base).hostname not in ("127.0.0.1", "localhost"):
        raise RuntimeError("L'API doit être sur ce PC (127.0.0.1).")
    entetes = {"Content-Type": "application/json"}
    if config.get("jeton"):
        entetes["Authorization"] = "Bearer " + str(config["jeton"])
    requete = urllib.request.Request(base + chemin, method=methode, headers=entetes,
                                     data=json.dumps(corps).encode() if corps is not None else (b"{}" if methode == "POST" else None))
    with urllib.request.urlopen(requete, timeout=3) as r:
        brut = r.read(200_000)
    try:
        return json.loads(brut.decode("utf-8", "replace")) if brut else {}
    except ValueError:
        return {}


MESSAGE_API = ("Je n'arrive pas à piloter YouTube Music. Ouvre l'appli, puis dans ses réglages "
               "(Plugins) active « API Server » avec l'autorisation « aucune » (ou mets son jeton dans musique.json).")


def _controle(chemin, corps=None, ok="C'est fait."):
    try:
        api("POST", chemin, corps)
        return ok
    except urllib.error.HTTPError as e:
        return MESSAGE_API if e.code in (401, 403) else f"YouTube Music a refusé la commande (erreur {e.code})."
    except Exception:
        return MESSAGE_API if configuration().get("adresse_api") else "Aucune musique n'est en cours sur ce PC."


# ---------------------------------------------------------------- lecture

def _ouvrir_adresse(url, quoi, melange=False):
    if not _url_autorisee(url):
        return "Cette adresse n'est pas une adresse YouTube Music."
    if mpv_lancer([url], melange):
        return f"Je lance {quoi} sur ton PC."
    ouvrir(url)
    return (f"J'ouvre {quoi} dans ton navigateur ; appuie sur lecture si besoin. " + CONSEIL_MPV) \
        if not trouver_mpv() else (f"J'ai ouvert {quoi} dans ton navigateur : mpv n'a pas démarré. Détail : "
                                   + (dernieres_erreurs_mpv() or "aucun (voir mpv.log dans %APPDATA%\\Bubble)"))


def _musique_locale(requete):
    dossier = str(configuration().get("dossier") or "").strip()
    if not dossier or not os.path.isdir(dossier):
        return None
    mots = [m for m in simple(requete).split() if len(m) > 1]
    trouves = []
    for racine, _, noms in os.walk(dossier):
        for nom in noms:
            if nom.lower().endswith(AUDIO):
                complet = os.path.join(racine, nom)
                if not mots or all(m in simple(os.path.relpath(complet, dossier)) for m in mots):
                    trouves.append(complet)
                if len(trouves) >= 500:
                    break
    return trouves


def _lancer_liste(adresses, nom):
    if mpv_lancer(adresses):
        return f"Je lance {nom} sur ton PC."
    os.makedirs(DOSSIER, exist_ok=True)
    chemin = os.path.join(DOSSIER, "bubble_lecture.m3u8")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n" + "\n".join(adresses) + "\n")
    ouvrir(chemin)
    return f"Je lance {nom} dans ton lecteur de musique par défaut."


def _radio(nom):
    for base in RADIOS:
        try:
            requete = urllib.request.Request(
                base + "/json/stations/search?" + urllib.parse.urlencode(
                    {"name": nom, "limit": 5, "order": "clickcount", "reverse": "true", "hidebroken": "true"}),
                headers={"User-Agent": "Bubble/1.0"})
            with urllib.request.urlopen(requete, timeout=4) as r:
                stations = json.loads(r.read(300_000).decode("utf-8", "replace"))
        except Exception:
            continue
        for s in stations:
            flux = str(s.get("url_resolved") or "")
            if flux.startswith(("http://", "https://")):
                return _lancer_liste([flux], f"la radio {s.get('name', nom)}")
        return f"Je ne trouve pas de radio « {nom} »."
    return "Je n'arrive pas à joindre l'annuaire de radios (pas de connexion ?)."


def jouer(demande, genre):
    """genre : "playlist", "musique" ou "radio"."""
    if _client_actif():
        return _client_jouer(demande, genre)
    config = configuration()
    playlists = {simple(k): v for k, v in (config.get("playlists") or {}).items() if isinstance(v, str)}
    cle = simple(demande)
    if genre == "radio":
        return _radio(demande.strip() or "france inter") if demande.strip() else "Quelle radio ? Par exemple : « mets la radio FIP »."
    if cle in playlists:
        return _ouvrir_adresse(playlists[cle], f"ta playlist {demande.strip()}")
    for nom, url in playlists.items():
        if cle and nom in cle:
            return _ouvrir_adresse(url, f"ta playlist {nom}")
    if genre == "musique" and not cle:
        reste = _musique_locale("")
        if reste:
            random.shuffle(reste)
            return _lancer_liste(reste[:200], "ta musique en aléatoire")
        return "Quelle musique ? Un artiste, un titre, ou le nom d'une de tes playlists."
    if genre == "playlist" and not cle:
        return "Quelle playlist ? Dis son nom (« mes playlists » pour les voir)."
    local = _musique_locale(demande)
    if local:
        random.shuffle(local)
        return _lancer_liste(local[:200], f"ta musique « {demande.strip()} » ({min(len(local), 200)} morceaux)")
    if mpv_lancer(["ytdl://ytsearch10:" + demande.strip()]):
        return f"Je lance « {demande.strip()} » sur ton PC."
    if trouver_mpv():
        return ("mpv n'a pas réussi à jouer. Détail : " + (dernieres_erreurs_mpv() or "aucun")
                + " (journal : %APPDATA%\\Bubble\\mpv.log)")
    adresse = "https://music.youtube.com/search?" + urllib.parse.urlencode({"q": demande.strip()})
    return _ouvrir_adresse(adresse, f"la recherche « {demande.strip()} »")


def _en_cours():
    try:
        d = api("GET", "/api/v1/song")
    except Exception:
        return MESSAGE_API if configuration().get("adresse_api") else "Aucune musique n'est en cours sur ce PC."
    titre = d.get("title") or d.get("alt") or ""
    artiste = d.get("artist") or ""
    return f"C'est « {titre} » de {artiste}." if titre else "Rien ne joue pour l'instant."


# ---------------------------------------------------------------- reconnaissance des phrases

MUSIQUE = r"(?:musique|morceau|chanson|titre|lecture|son)"


# ---------------------------------------------------------------- musique sur l'appareil qui appelle Bubble
# Depuis un téléphone (ou tout navigateur autre que la page du PC), la musique est jouée PAR la page de
# cet appareil : le serveur trouve les pistes (yt-dlp) et relaie le son ; la page lit, met en pause, etc.

contexte = threading.local()     # .client (bool) : la demande vient d'un autre appareil ; .lecture : ordre pour la page
_CACHE_URL = {}                  # ref -> (adresse du flux, heure)
_VERROU_URL = threading.Lock()
_REF_RECHERCHE = re.compile(r"^ytsearch1:[^\r\n]{2,120}$")     # « Artiste - Titre », résolu au moment de jouer
_REF_OK = re.compile(r"^https://(?:(?:www|music|m)\.youtube\.com/watch\?v=|youtu\.be/)[A-Za-z0-9_-]{11}$")
TEXTES_CLIENT = {"pause": "Musique en pause.", "stop": "J'ai arrêté la musique.", "reprendre": "C'est reparti.",
                 "suivant": "Morceau suivant.", "precedent": "Morceau précédent.", "volume_plus": "Plus fort.",
                 "volume_moins": "Moins fort.", "en_cours": "Le titre en cours est affiché sous la barre de saisie."}
MESSAGE_YTDLP = ("Pour jouer la musique sur ton téléphone, il faut yt-dlp (l'installeur de Bubble le met avec mpv). "
                 "Sinon, dis « joue ... sur mon PC ».")


def _client_actif():
    return bool(getattr(contexte, "client", False))


def _envoyer_page(lecture, reponse):
    contexte.lecture = lecture
    return reponse


def trouver_ytdlp():
    choisi = str(configuration().get("ytdlp") or "")
    if choisi and os.path.isfile(choisi):
        return choisi
    mpv = trouver_mpv()
    if mpv:
        for nom in ("yt-dlp.exe", "yt-dlp"):
            chemin = os.path.join(os.path.dirname(mpv), nom)
            if os.path.isfile(chemin):
                return chemin
    return shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")


def _ytdlp(arguments, delai):
    exe = trouver_ytdlp()
    if not exe:
        raise FileNotFoundError("yt-dlp")
    drapeaux = 0x08000000 if os.name == "nt" else 0          # pas de fenêtre noire
    r = subprocess.run([exe, "--no-warnings", *arguments], capture_output=True, timeout=delai,
                       creationflags=drapeaux)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[-300:] or "yt-dlp a échoué")
    return r.stdout.decode("utf-8", "replace")


def _pistes_ytdlp(source, maximum=30):
    """[{titre, ref}] d'une recherche (ytsearch10:...) ou d'une playlist / vidéo YouTube."""
    donnees = json.loads(_ytdlp(["--flat-playlist", "-J", "--playlist-end", str(maximum), source], 60))
    entrees = donnees.get("entries") or [donnees]
    pistes = []
    for e in entrees:
        if not isinstance(e, dict):
            continue
        identifiant = str(e.get("id") or "")
        if len(identifiant) != 11:
            continue
        pistes.append({"titre": str(e.get("title") or "Morceau")[:120],
                       "ref": "https://www.youtube.com/watch?v=" + identifiant})
    return pistes[:maximum]


def url_audio(ref):
    """Adresse directe du flux audio d'un morceau YouTube (mise en cache 20 min)."""
    if not (_REF_OK.match(str(ref or "")) or _REF_RECHERCHE.match(str(ref or ""))):
        raise ValueError("Référence de morceau refusée.")
    with _VERROU_URL:
        connu = _CACHE_URL.get(ref)
        if connu and time.time() - connu[1] < 1200:
            return connu[0]
        sortie = _ytdlp(["-g", "-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist", ref], 60)
        for ligne in sortie.splitlines():
            if ligne.startswith(("https://", "http://")):
                _CACHE_URL[ref] = (ligne.strip(), time.time())
                return ligne.strip()
    raise RuntimeError("Aucun flux audio trouvé.")


def _client_jouer(demande, genre):
    demande = demande.strip()
    config = configuration()
    playlists = {simple(k): v for k, v in (config.get("playlists") or {}).items() if isinstance(v, str)}
    cle = simple(demande)
    if genre == "radio":
        if not demande:
            return "Quelle radio ? Par exemple : « mets la radio FIP »."
        for base in RADIOS:
            try:
                requete = urllib.request.Request(
                    base + "/json/stations/search?" + urllib.parse.urlencode(
                        {"name": demande, "limit": 5, "order": "clickcount", "reverse": "true", "hidebroken": "true"}),
                    headers={"User-Agent": "Bubble/1.0"})
                with urllib.request.urlopen(requete, timeout=4) as r:
                    stations = json.loads(r.read(300_000).decode("utf-8", "replace"))
            except Exception:
                continue
            for st in stations:
                flux = str(st.get("url_resolved") or "")
                if flux.startswith("https://"):       # la page est en HTTPS : pas de flux http
                    nom = str(st.get("name") or demande)
                    return _envoyer_page({"pistes": [{"titre": nom, "url": flux}], "nom": nom},
                                         f"Je lance la radio {nom} sur ton téléphone.")
            return f"Je ne trouve pas de radio « {demande} » en HTTPS."
        return "Je n'arrive pas à joindre l'annuaire de radios (pas de connexion ?)."
    source, nom = None, demande
    if cle in playlists:
        source, nom = playlists[cle], f"ta playlist {demande}"
    else:
        for n, url in playlists.items():
            if cle and n in cle:
                source, nom = url, f"ta playlist {n}"
                break
    if source is None:
        if not cle:
            return ("Quelle musique ? Un artiste, un titre, ou le nom d'une de tes playlists."
                    if genre == "musique" else "Quelle playlist ? Dis son nom (« mes playlists » pour les voir).")
        source, nom = "ytsearch10:" + demande, f"« {demande} »"
    elif not _url_autorisee(source):
        return "Cette adresse n'est pas une adresse YouTube Music."
    try:
        pistes = _pistes_ytdlp(source)
    except FileNotFoundError:
        return MESSAGE_YTDLP
    except Exception as erreur:
        return f"Je n'arrive pas à trouver cette musique ({str(erreur)[:120]})."
    if not pistes:
        return f"Je ne trouve rien pour {nom}."
    return _envoyer_page({"pistes": pistes, "nom": nom}, f"Je lance {nom} sur ton téléphone.")


def _client_controle(action, argument=None):
    if action == "volume":
        return _envoyer_page({"commande": "volume", "valeur": argument}, f"Volume de la musique à {argument} %.")
    return _envoyer_page({"commande": action}, TEXTES_CLIENT.get(action, "C'est fait."))


# ---------------------------------------------------------------- playlist créée par l'IA

CONSIGNE_PLAYLIST = ("Tu es un expert en musique. Crée une playlist de 12 morceaux réels, dans l'esprit de la demande "
                     "ci-dessous. Mets d'abord les morceaux cités par la personne, puis des morceaux proches d'autres "
                     "artistes (pas tous du même groupe). Réponds UNIQUEMENT par une liste, un morceau par ligne, au "
                     "format « Artiste - Titre », sans numéro ni commentaire.\n\nDemande : ")


def lire_liste(texte):
    """Extrait les lignes « Artiste - Titre » de la réponse du modèle."""
    morceaux, vus = [], set()
    for ligne in str(texte or "").splitlines():
        ligne = re.sub(r"^\s*(?:\d+\s*[.)]|[-*•])\s*", "", ligne).replace("**", "").strip().strip("\"«»“”'` ")
        ligne = re.sub(r"\s+[–—]\s+", " - ", ligne)
        if " - " not in ligne or not 4 <= len(ligne) <= 100 or ligne.endswith(":"):
            continue
        cle = simple(ligne)
        if cle not in vus:
            vus.add(cle)
            morceaux.append(ligne)
    return morceaux[:15]


def _playlist_ia(original):
    generer = getattr(contexte, "generer", None)
    if generer is None:
        return "Pour que je crée une playlist, utilise le chat de Bubble (page ou appli)."
    try:
        morceaux = lire_liste(generer(CONSIGNE_PLAYLIST + original))
    except Exception as erreur:
        return f"Je n'ai pas pu composer la playlist ({str(erreur)[:100]})."
    if len(morceaux) < 3:
        return "Je n'ai pas réussi à composer une liste propre. Réessaie, ou cite un ou deux morceaux de plus."
    liste = "\n".join(f"{i}. {m}" for i, m in enumerate(morceaux, 1))
    entete = f"Voici ta playlist ({len(morceaux)} morceaux) :\n{liste}\n\n"
    if re.search(r"\b(?:sans la (?:jouer|lancer)|ne la (?:joue|lance) pas|juste la liste|seulement la liste)\b", simple(original)):
        return entete.strip()
    if _client_actif():
        pistes = [{"titre": m, "ref": "ytsearch1:" + m} for m in morceaux]
        if not trouver_ytdlp():
            return entete + MESSAGE_YTDLP
        return _envoyer_page({"pistes": pistes, "nom": "ta playlist"}, entete + "Je la lance sur ton téléphone.")
    if mpv_lancer(["ytdl://ytsearch1:" + m for m in morceaux]):
        return entete + "Je la lance sur ton PC."
    return entete + ("mpv n'a pas démarré : " + (dernieres_erreurs_mpv() or "voir mpv.log") if trouver_mpv() else CONSEIL_MPV)


def _lecteur_pc_nom():
    try:
        import ha_extensions
        return ha_extensions.prefs().get("lecteur_pc", "")
    except Exception:
        return ""


def _ha(action, argument=None):
    try:
        import ha_extensions
        return ha_extensions.musique_ha(action, argument)
    except Exception:
        return None


def _ou_local(ha_action, argument, local):
    """Une enceinte Home Assistant seulement si tu l'as choisie (« joue sur le salon ») ;
    sinon ce PC : lecture mpv en cours, ou l'appli YouTube Music."""
    if _client_actif():
        if ha_action == "jouer":
            return jouer(argument[1], argument[0])
        return _client_controle(ha_action, argument)
    reponse = _ha(ha_action, argument)
    if reponse is not None:
        return reponse
    if ha_action in ("pause", "reprendre", "suivant", "precedent", "stop", "volume", "volume_plus",
                     "volume_moins", "en_cours"):
        return _mpv_ou(ha_action, argument, local if local else (lambda: None))
    return local()


def traiter(texte):
    original = str(texte or "").strip()
    if not original or len(original) > 250:
        return None
    s = simple(original)
    venait_du_telephone = _client_actif()
    m_tel = re.match(r"^(.*?)\s*\b(?:sur|dans|avec|vers)\s+(?:mon |ma |ce |cet |cette |le |la |l )?"
                     r"(?:telephone|portable|mobile|iphone|android|appareil|smartphone|tablette|ipad)$", s)
    if m_tel and re.search(r"\b(?:mets|met|joue|lance|ecoute|passe|musique|radio|playlist)\b", m_tel.group(1)):
        contexte.client = True
        reste = re.sub(r"^(?:peux tu |tu peux |s il te plait )?(?:joue|mets|met|lance|ecoute|passe)"
                       r"(?:\s+moi|\s+nous)?\s*(?:la musique|le son|de la musique|tout)?\s*", "", m_tel.group(1)).strip()
        if not reste:
            return "D'accord. Dis par exemple « joue du Queen » : depuis ce téléphone, la musique sort sur ce téléphone."
        s = m_tel.group(1).strip()
        venait_du_telephone = True
    if re.match(r"^(?:peux tu |tu peux |s il te plait )?(?:cree|creer|fais|fait|prepare|preparer|genere|generer|invente|compose|"
                r"construis|propose|monte)(?:\s+moi)?\s+(?:une?\s+)?(?:nouvelle\s+)?playlist\b", s):
        return _playlist_ia(original)
    ia = compositeur.traiter(original, s, _client_actif(), getattr(contexte, "generer", None),
                            lambda chemin: bool(chemin) and mpv_lancer([chemin]))
    if ia is not None:
        return _envoyer_page(ia[1], ia[0]) if ia[1] else ia[0]
    m = re.match(r"^(?:enregistre|memorise|retiens|ajoute|sauvegarde)\s+(?:la |ma |une )?playlist\s+(.+?)\s*(?:est|:)?\s*(https?://\S+)\s*$",
                 re.sub(r"[’']", " ", original), re.IGNORECASE)
    if m:
        nom, url = simple(m.group(1)), m.group(2).strip()
        if not _url_autorisee(url):
            return "Je n'enregistre que des adresses YouTube Music ou YouTube (https)."
        config = configuration()
        config.setdefault("playlists", {})[nom] = url
        _enregistrer(config)
        return f"Playlist « {nom} » enregistrée. Dis « mets la playlist {nom} »."
    if re.match(r"^(?:mes playlists|quelles (?:sont mes )?playlists|liste (?:de )?(?:mes )?playlists)$", s):
        noms = sorted((configuration().get("playlists") or {}))
        return ("Tes playlists : " + ", ".join(noms) + ".") if noms else \
            "Aucune playlist enregistrée. Dis : « enregistre ma playlist sport : » suivi de l'adresse YouTube Music."
    if re.match(r"^(?:quels sont mes (?:lecteurs|enceintes)|quels lecteurs|quelles enceintes|mes (?:lecteurs|enceintes)|liste (?:des |de mes )?(?:lecteurs|enceintes))$", s):
        return _ha("lecteurs") or "Je ne vois aucun lecteur Music Assistant (Home Assistant n'est pas configuré ou ne répond pas)."
    m = re.match(r"^(?:definis|utilise|choisis|selectionne|considere|regle)\s+(?:le lecteur |l enceinte |le |la |l )?(.+?)\s+comme\s+"
                 r"(?:le |la |mon |ma |l )?(?:lecteur |enceinte |sortie )?(?:de |du |d )?(?:mon |ce |l )?(?:pc|ordi|ordinateur)$", s)
    if m:
        try:
            import ha_extensions
            return ha_extensions.definir_lecteur_pc(m.group(1))
        except Exception:
            return "Home Assistant ne répond pas."
    m_pc = re.match(r"^(.*?)\s*\b(?:sur|dans|avec|vers)\s+(?:mon |le |ce |l |mes |les )?"
                    r"(?:pc|ordi|ordinateur|casque|ecouteurs?|haut parleurs? du pc)$", s)
    if m_pc:
        reste = re.sub(r"^(?:peux tu |tu peux |s il te plait )?(?:joue|mets|met|lance|utilise|choisis|selectionne|passe|change)"
                       r"(?:\s+moi|\s+nous)?\s*(?:la musique|le son|de la musique|tout)?\s*", "", m_pc.group(1)).strip()
        if venait_du_telephone:
            contexte.client = False            # « sur mon PC » dit depuis le téléphone : on joue sur le PC
            if not reste:
                return "Pour jouer sur le PC, dis par exemple « joue Queen sur mon PC »."
        if not reste:                          # « mets la musique sur mon casque » : on choisit la sortie
            try:
                import ha_extensions
                ha_extensions.enregistrer_pref("lecteur", "pc")
            except Exception:
                pass
            return ("D'accord : la musique sort sur ton PC (dans ton casque s'il est branché), pas sur les enceintes de la maison."
                    + (" (Lecteur Music Assistant du PC : " + _lecteur_pc_nom() + ".)" if _lecteur_pc_nom() else ""))
        s = m_pc.group(1).strip()              # « joue Queen sur mon pc » : on joue Queen (sur le PC, comme toujours)
        try:
            import ha_extensions
            ha_extensions.enregistrer_pref("lecteur", "pc")
        except Exception:
            pass
    m = re.match(r"^(?:joue|mets|met|lance|utilise|choisis|selectionne|passe sur|change pour)\s+(?:la musique |le son |de la musique )?"
                 r"(?:sur|dans|avec|le lecteur|l enceinte|la enceinte)\s+(?:le lecteur |l enceinte |la |le |l )?(.+)$", s) \
        or re.match(r"^(?:utilise|choisis|selectionne)\s+(?:le lecteur |l enceinte )(.+)$", s)
    if m and not re.search(r"youtube|you tube", m.group(1)):
        reponse = _ha("choisir", m.group(1).strip())
        if reponse:
            return reponse
    m = re.match(r"^(?:peux tu |tu peux |s il te plait )?(?:mets|met|mettre|joue|jouer|lance|lancer|demarre|ecoute|passe)\s+"
                 r"(?:moi\s+|nous\s+)?(?:de la |de l |du |des |la |le |ma |mon |une |un |un peu de )?"
                 r"(playlist|musique|radio|chanson|morceau|titre|album)\s*(?:de |du |des |d |sur |qui s appelle )?(.*)$", s)
    if m:
        genre = "playlist" if m.group(1) == "playlist" else "radio" if m.group(1) == "radio" else "musique"
        reste = re.sub(r"\s+(?:sur youtube music|sur youtube|stp|s il te plait)$", "", m.group(2)).strip()
        if m.group(1) in ("titre", "morceau", "chanson", "album") and re.match(r"^(?:suivant|suivante|precedent|precedente)", reste):
            return None
        return _ou_local("jouer", (genre, reste), lambda: jouer(reste, genre))
    m = re.match(r"^(?:mets|met|joue|lance)\s+(.+?)\s+sur\s+(?:youtube music|youtube|you tube music)$", s)
    if m:
        return jouer(m.group(1), "musique")
    m = re.match(r"^(?:peux tu |tu peux |s il te plait )?(?:joue|jouer|ecoute)(?:\s+moi|\s+nous)?\s+(?:la |le |du |de la |des |l )?(.{2,80})$", s)
    if m and not re.match(r"^(?:suivant|precedent|pause|au |sur )", m.group(1)):
        return _ou_local("jouer", ("musique", m.group(1).strip()), lambda: jouer(m.group(1).strip(), "musique"))
    if re.search(r"\b(?:morceau|chanson|titre|musique)\s+(?:suivant|suivante)\b|^(?:suivant|suivante|passe (?:ce|cette) (?:morceau|chanson|titre)|"
                 r"passe au (?:morceau|titre) suivant|musique suivante)$", s):
        return _ou_local("suivant", None, lambda: _controle("/api/v1/next", ok="Morceau suivant."))
    if re.search(r"\b(?:morceau|chanson|titre|musique)\s+(?:precedent|precedente)\b|^(?:precedent|precedente)$", s):
        return _ou_local("precedent", None, lambda: _controle("/api/v1/previous", ok="Morceau précédent."))
    if re.search(r"\b(?:mets en pause|pause)\b.*\b" + MUSIQUE + r"\b|\b" + MUSIQUE + r"\b.*\bpause\b|^pause la musique$", s):
        return _ou_local("pause", None, lambda: _controle("/api/v1/pause", ok="Musique en pause."))
    if re.search(r"\b(?:arrete|stoppe|coupe|eteins|eteint)\b.*\b(?:musique|morceau|chanson|lecture)\b", s):
        return _ou_local("stop", None, lambda: _controle("/api/v1/pause", ok="J'ai arrêté la musique."))
    if re.search(r"\b(?:reprends|reprend|relance|remets|remet|continue)\b.*\b(?:musique|morceau|chanson|lecture)\b", s):
        return _ou_local("reprendre", None, lambda: _controle("/api/v1/play", ok="C'est reparti."))
    m = re.search(r"\b(?:volume|son)\b.*\b(?:musique|lecture)\b.*?(\d{1,3})\b|\b(?:musique|lecture)\b.*\b(?:volume|son)\b.*?(\d{1,3})\b"
                  r"|^(?:mets|met|regle|passe)\s+le volume (?:a|sur)\s+(\d{1,3})(?:\s*(?:pour cent|%))?$", s)
    if m:
        niveau = max(0, min(100, int(next(g for g in m.groups() if g))))
        return _ou_local("volume", niveau, lambda: _controle("/api/v1/volume", {"volume": niveau}, ok=f"Volume de la musique à {niveau} %."))
    if re.match(r"^(?:monte|augmente|plus fort|mets plus fort)\b.*\b(?:volume|son|musique)?$", s) and re.search(r"\b(?:volume|son|musique|plus fort)\b", s):
        reponse = _ou_local("volume_plus", None, lambda: None)
        if reponse:
            return reponse
    if re.match(r"^(?:baisse|diminue|moins fort|mets moins fort)\b", s) and re.search(r"\b(?:volume|son|musique|moins fort)\b", s):
        reponse = _ou_local("volume_moins", None, lambda: None)
        if reponse:
            return reponse
    if re.match(r"^(?:qu est ce qui joue|quelle est cette (?:musique|chanson)|c est quoi cette (?:musique|chanson)|"
                r"qu est ce que j ecoute|quel est ce (?:titre|morceau))$", s):
        return _ou_local("en_cours", None, _en_cours)
    return None
