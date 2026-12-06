# -*- coding: utf-8 -*-
"""Musique créée par l'IA (ACE-Step 1.5, licence MIT) : « génère-moi un morceau de rock de 30 secondes ».

Sur un PC sans carte graphique, comptez environ 27 secondes de calcul par seconde de musique
(30 s de musique ≈ 14 minutes) : la génération tourne donc en arrière-plan, un seul morceau à la fois,
et Bubble prévient quand c'est prêt (petite notification dans la page). Rien ne sort du PC.
Installation : musique_ia\\1_installer_acestep.ps1 (dossier musique_ia)
"""
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request

APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DOSSIER = os.path.join(APPDATA, "Bubble", "musique_ia")
DOSSIER_MORCEAUX = os.path.join(DOSSIER, "morceaux")
FICHIER_ETAT = os.path.join(DOSSIER, "etat.json")
FICHIER_LISTE = os.path.join(DOSSIER, "morceaux.json")
SECONDES_PAR_SECONDE = 27          # mesuré sur un PC sans carte graphique
DUREE_DEFAUT, DUREE_MIN, DUREE_MAX = 30, 10, 60

verrou = threading.Lock()
_tache = {"actif": False, "annuler": False, "processus": None}


def _config():
    try:
        with open(os.path.join(APPDATA, "Bubble", "musique_ia.json"), encoding="utf-8-sig") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _code():
    return str(_config().get("code") or os.path.join(LOCAL, "Bubble", "acestep", "code"))


def _uv():
    import shutil
    choisi = str(_config().get("uv") or "")
    if choisi and os.path.isfile(choisi):
        return choisi
    for dossier in (os.path.join(os.path.expanduser("~"), ".local", "bin"),
                    os.path.join(os.path.expanduser("~"), ".cargo", "bin")):
        for nom in ("uv.exe", "uv"):
            if os.path.isfile(os.path.join(dossier, nom)):
                return os.path.join(dossier, nom)
    return shutil.which("uv")


def installe():
    return os.path.isdir(_code()) and bool(_uv())


def _port():
    return int(_config().get("port") or 8001)


def _lire(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defaut


def _ecrire(chemin, donnees):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    temporaire = chemin + ".tmp"
    with open(temporaire, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    os.replace(temporaire, chemin)


def etat():
    return _lire(FICHIER_ETAT, {"statut": "repos"})


def _maj(**champs):
    e = etat()
    e.update(champs)
    _ecrire(FICHIER_ETAT, e)


def morceaux():
    return [m for m in _lire(FICHIER_LISTE, []) if isinstance(m, dict) and os.path.isfile(chemin_morceau(m.get("fichier", "")) or "")]


def chemin_morceau(nom):
    """Chemin d'un morceau généré (nom de fichier simple uniquement), sinon None."""
    if not re.match(r"^[A-Za-z0-9_.-]+\.mp3$", str(nom or "")):
        return None
    chemin = os.path.join(DOSSIER_MORCEAUX, nom)
    return chemin if os.path.isfile(chemin) else None


# ---------------------------------------------------------------- la génération (en arrière-plan)

def _arreter_api():
    p = _tache["processus"]
    _tache["processus"] = None
    if p is not None and p.poll() is None:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                               creationflags=0x08000000, timeout=20)
            else:
                p.terminate()
                p.wait(timeout=5)
        except Exception:
            pass


def _appeler(chemin, donnees=None):
    requete = urllib.request.Request(
        f"http://127.0.0.1:{_port()}{chemin}", data=None if donnees is None else json.dumps(donnees).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _port_ouvert():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", _port())) == 0


def _liberer_memoire():
    try:
        import agent
        agent.executer_lms(agent.trouver_commande_lms(), "unload", "--all", timeout=30)
    except Exception:
        pass


def _notifier(texte):
    try:
        import outils_locaux
        outils_locaux.rappel_ajouter("🎵 " + texte, time.time(), "musique")
    except Exception:
        pass


def _travail(description, caption, duree, identifiant):
    pas = float(os.environ.get("BUBBLE_IA_ATTENTE", "5"))
    try:
        _maj(statut="demarrage", message="Je prépare ACE-Step (chargement des modèles)...")
        _liberer_memoire()
        os.makedirs(DOSSIER, exist_ok=True)
        environnement = dict(os.environ, ACESTEP_CONFIG_PATH="acestep-v15-turbo")
        journal = open(os.path.join(DOSSIER, "acestep.log"), "ab")
        _tache["processus"] = subprocess.Popen(
            [_uv(), "run", "acestep-api"], cwd=_code(), env=environnement, stdin=subprocess.DEVNULL,
            stdout=journal, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        limite = time.monotonic() + 30 * 60
        while not _port_ouvert():
            if _tache["annuler"]:
                raise InterruptedError
            if _tache["processus"].poll() is not None:
                raise RuntimeError("ACE-Step s'est arrêté au démarrage (voir musique_ia\\acestep.log).")
            if time.monotonic() > limite:
                raise RuntimeError("ACE-Step n'a pas démarré en 30 minutes.")
            time.sleep(pas)
        debut = time.monotonic()
        _maj(statut="en_cours", debut=time.time(), message="Je compose...")
        reponse = _appeler("/release_task", {
            "prompt": caption, "lyrics": "", "audio_duration": duree, "inference_steps": 8,
            "batch_size": 1, "thinking": False, "audio_format": "mp3"})
        tache = reponse["data"]["task_id"]
        while True:
            time.sleep(pas)
            if _tache["annuler"]:
                raise InterruptedError
            infos = _appeler("/query_result", {"task_id_list": [tache]})["data"][0]
            if infos["status"] == 1:
                break
            if infos["status"] == 2:
                raise RuntimeError("ACE-Step n'a pas réussi à composer ce morceau.")
            if time.monotonic() - debut > 2 * 3600:
                raise RuntimeError("Plus de 2 heures : arrêt.")
        resultat = infos["result"]
        resultat = json.loads(resultat) if isinstance(resultat, str) else resultat
        adresse = resultat[0]["file"]
        if not adresse.startswith("http"):
            adresse = f"http://127.0.0.1:{_port()}" + adresse
        os.makedirs(DOSSIER_MORCEAUX, exist_ok=True)
        nom = time.strftime("%Y%m%d-%H%M%S") + "-" + (re.sub(r"[^a-z0-9]+", "-", caption.lower()).strip("-")[:30] or "morceau") + ".mp3"
        with urllib.request.urlopen(adresse, timeout=300) as r, open(os.path.join(DOSSIER_MORCEAUX, nom), "wb") as f:
            f.write(r.read())
        liste = _lire(FICHIER_LISTE, [])
        liste.append({"fichier": nom, "titre": description[:80], "duree": duree, "date": time.time()})
        _ecrire(FICHIER_LISTE, liste[-100:])
        _maj(statut="termine", fichier=nom, message="Terminé.")
        _notifier(f"Ton morceau « {description[:50]} » est prêt. Dis « joue mon dernier morceau ».")
    except InterruptedError:
        _maj(statut="annule", message="Génération annulée.")
    except Exception as erreur:
        _maj(statut="echec", message=str(erreur)[:300])
        _notifier(f"La création du morceau a échoué : {str(erreur)[:120]}")
    finally:
        _arreter_api()
        with verrou:
            _tache["actif"] = False
            _tache["annuler"] = False


# ---------------------------------------------------------------- commandes

def _simple(texte):
    import unicodedata
    t = unicodedata.normalize("NFD", str(texte).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", t.replace("'", " "))).strip()


def _duree(s):
    m = re.search(r"\b(\d{1,3})\s*(?:s|sec|secs|seconde|secondes)\b", s)
    if m:
        return max(DUREE_MIN, min(DUREE_MAX, int(m.group(1))))
    m = re.search(r"\b(\d{1,2}|une?)\s*(?:min|mn|minute|minutes)\b", s)
    if m:
        n = 1 if m.group(1) in ("un", "une") else int(m.group(1))
        return max(DUREE_MIN, min(DUREE_MAX, n * 60))
    return DUREE_DEFAUT


def _minutes(duree):
    return max(1, round(duree * SECONDES_PAR_SECONDE / 60))


def traiter(original, s, vers_telephone, generer=None, jouer_sur_pc=None):
    """Renvoie (réponse, ordre_pour_la_page) ou None si ce n'est pas une demande de musique IA."""
    creation = re.match(
        r"^(?:peux tu |tu peux |s il te plait )?(?:compose|genere|generer|cree|creer|invente|fabrique|fais|produis)\s+"
        r"(?:moi\s+)?(?:une?\s+)?(?:nouvelle\s+)?(?:musique|chanson|morceau|melodie|instrumental|extrait|ambiance|bande son|jingle)\b(.*)$", s)
    if creation:
        if not installe():
            return ("Pour composer de la musique, il faut installer ACE-Step (gratuit, MIT) : lance "
                    "musique_ia\\1_installer_acestep.ps1 (dossier musique_ia), puis redis-moi ta demande.", None)
        with verrou:
            if _tache["actif"]:
                return ("Je compose déjà un morceau. Dis « où en est ma musique ? » pour suivre l'avancement, "
                        "ou « annule la génération ».", None)
            _tache.update(actif=True, annuler=False)
        duree = _duree(s)
        description = re.sub(r"\s+", " ", re.sub(r"^\s*(?:de|d|en|sur|:)\s+", "", creation.group(1).strip() or "")).strip()
        description = re.sub(r"\b(?:de\s+)?\d+\s*(?:s|sec|secs|secondes?|min|mn|minutes?)\b", "", description).strip() or "musique"
        caption = description
        if generer is not None:
            try:
                traduit = generer(
                    "Convert this request (in French) into a short English caption for a text-to-music model: genre, mood, "
                    "instruments, tempo. 25 words maximum, instrumental, no lyrics. Answer ONLY with the caption.\n\nRequest: "
                    + description).strip().strip("\"'«» \n")
                if 3 <= len(traduit) <= 400:
                    caption = traduit.splitlines()[0]
            except Exception:
                pass
        identifiant = str(int(time.time()))
        _ecrire(FICHIER_ETAT, {"statut": "demarrage", "id": identifiant, "description": description,
                               "caption": caption, "duree": duree, "debut": time.time(), "message": "Je démarre..."})
        threading.Thread(target=_travail, args=(description, caption, duree, identifiant), daemon=True).start()
        return (f"C'est parti : je compose « {description} » ({duree} s). Sur ce PC il faut environ "
                f"{_minutes(duree)} minutes, et je décharge le modèle de discussion pendant ce temps. "
                f"Je te préviens quand c'est prêt ; tu peux demander « où en est ma musique ? ».", None)

    if re.match(r"^(?:ou en est|ca en est ou|c est ou|etat de)\s+(?:la |ma |mon |le )?(?:musique|chanson|generation|creation|morceau|composition)", s):
        e = etat()
        if e.get("statut") in ("demarrage", "en_cours"):
            ecoule = (time.time() - float(e.get("debut") or time.time())) / 60
            prevu = _minutes(e.get("duree", DUREE_DEFAUT))
            if e.get("statut") == "demarrage":
                return ("Je prépare ACE-Step : chargement des modèles en mémoire (quelques minutes, davantage au "
                        f"tout premier lancement). {int(ecoule)} min écoulées.", None)
            if ecoule <= prevu:
                return (f"Je compose toujours « {e.get('description', '')} » : {int(ecoule)} min écoulées, "
                        f"environ {max(1, prevu - int(ecoule))} min restantes.", None)
            return (f"Ça prend un peu plus longtemps que prévu ({int(ecoule)} min pour une estimation de {prevu} min), "
                    "mais c'est normal : le PC calcule encore, surtout s'il est occupé ou si la mémoire est juste. "
                    "Je ne m'arrête que si ça dépasse 2 heures. Tu peux dire « annule la génération » si tu préfères.", None)
        if e.get("statut") == "termine":
            return (f"Ton dernier morceau « {e.get('description', '')} » est prêt : dis « joue mon dernier morceau ».", None)
        if e.get("statut") == "echec":
            return ("La dernière création a échoué : " + str(e.get("message", "")), None)
        return ("Je ne compose rien en ce moment.", None)

    if re.match(r"^(?:annule|arrete|stoppe|interromps)\s+(?:la |ma |mon )?(?:generation|creation|composition)\b", s):
        with verrou:
            if not _tache["actif"]:
                return ("Je ne compose rien en ce moment.", None)
            _tache["annuler"] = True
        return ("D'accord, j'arrête la composition.", None)

    if re.match(r"^(?:peux tu |tu peux |s il te plait )?(?:telecharge|telecharger|exporte|enregistre|sauvegarde|recupere)\s+(?:moi\s+)?(?:mon|ma|le|la)\s+"
                r"(?:(?:dernier|derniere|nouveau|nouvelle)\s+)?(?:morceau|musique|chanson|creation)\b", s):
        liste = morceaux()
        if not liste:
            return ("Je n'ai encore composé aucun morceau.", None)
        dernier = liste[-1]
        lien = "api/musique_ia/fichier?nom=" + urllib.parse.quote(dernier["fichier"]) + "&telecharger=1"
        return (f"Je télécharge « {dernier.get('titre', 'ton morceau')} » (MP3). Si rien ne se passe, "
                f"le fichier est dans : {DOSSIER_MORCEAUX}", {"telecharger": lien})
    if re.match(r"^(?:ouvre|affiche|montre)\s+(?:moi\s+)?(?:le |mon )?(?:dossier|repertoire)\s+(?:de |des )?(?:mes |mon |ma )?(?:morceaux|musiques|compositions|creations)", s):
        if vers_telephone:
            return (f"Les morceaux sont sur le PC, dans : {DOSSIER_MORCEAUX}. Dis « télécharge mon dernier morceau » "
                    "pour le recevoir ici.", None)
        os.makedirs(DOSSIER_MORCEAUX, exist_ok=True)
        try:
            os.startfile(DOSSIER_MORCEAUX)
        except (AttributeError, OSError):
            return (f"Tes morceaux sont dans : {DOSSIER_MORCEAUX}", None)
        return ("J'ouvre le dossier de tes morceaux.", None)

    lecture = re.match(r"^(?:peux tu |tu peux )?(?:joue|mets|met|lance|ecoute|passe)\s+(?:moi\s+)?(?:mon|ma|le|la)\s+"
                       r"(?:(?:dernier|derniere|nouveau|nouvelle)\s+)?(?:morceau|musique|chanson|creation)"
                       r"(?:\s+(?:genere|generee|cree|creee|compose|composee|ia))?\s*$", s)
    if lecture and re.search(r"dernier|derniere|nouveau|nouvelle|genere|cree|compose|\bia\b", s):
        liste = morceaux()
        if not liste:
            return ("Je n'ai encore composé aucun morceau. Dis par exemple « génère-moi un morceau de rock de 30 secondes ».", None)
        dernier = liste[-1]
        titre = dernier.get("titre", "Morceau")
        if vers_telephone:
            lien = "api/musique_ia/fichier?nom=" + urllib.parse.quote(dernier["fichier"])
            piste = {"titre": "🎵 " + titre, "url": lien, "dl": lien + "&telecharger=1"}
            return (f"Je lance « {titre} » sur ton téléphone.", {"pistes": [piste], "nom": titre})
        if jouer_sur_pc and jouer_sur_pc(chemin_morceau(dernier["fichier"])):
            return (f"Je lance « {titre} » sur ton PC.", None)
        return ("Je n'arrive pas à lancer la lecture sur le PC (mpv est-il installé ?).", None)
    return None
