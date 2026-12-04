# -*- coding: utf-8 -*-
"""Extensions Home Assistant de Bubble : Music Assistant, minuteurs, calendriers.

Aucun nouveau connecteur : tout passe par la fonction qui commande déjà la lampe
(agent.appeler_home_assistant : même adresse, même jeton, home_assistant.json) et par l'interrupteur
« Home Assistant » du menu. Si Home Assistant est absent ou injoignable, Bubble retombe sur ses
outils locaux (musique.py, rappels, agenda .ics).

Réglages facultatifs dans %APPDATA%\\Bubble\\ha_prefs.json (écrits aussi à la voix) :
  {"lecteur": "media_player.salon", "minuteur": "timer.bubble", "calendrier_ecriture": "calendar.perso",
   "calendriers": ["calendar.perso"]}
"""

import datetime
import json
import os
import re
import time
import urllib.error
import urllib.parse

APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
DOSSIER = os.path.join(APPDATA, "Bubble")
_appeler = None
_indisponible = None
_cache = {"mass": (0, None)}


def brancher(appeler, indisponible=None):
    """appeler(chemin, corps=None) -> JSON : la fonction Home Assistant existante de l'agent."""
    global _appeler, _indisponible
    _appeler, _indisponible = appeler, indisponible


def disponible():
    if _appeler is None or not os.path.exists(os.path.join(DOSSIER, "home_assistant.json")):
        return False
    try:
        return not (_indisponible and _indisponible())
    except Exception:
        return False


def _ha(chemin, corps=None):
    return _appeler(chemin, corps)


def _service(domaine, service, donnees, reponse=False):
    return _ha(f"/api/services/{domaine}/{service}" + ("?return_response" if reponse else ""), donnees)


def prefs():
    try:
        with open(os.path.join(DOSSIER, "ha_prefs.json"), encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def enregistrer_pref(cle, valeur):
    d = prefs()
    d[cle] = valeur
    os.makedirs(DOSSIER, exist_ok=True)
    with open(os.path.join(DOSSIER, "ha_prefs.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def _etats(domaine=None):
    etats = _ha("/api/states")
    return [e for e in etats if not domaine or str(e.get("entity_id", "")).startswith(domaine + ".")]


def _nom(e):
    return (e.get("attributes") or {}).get("friendly_name") or e.get("entity_id", "")


def _simple(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t).lower())
    return " ".join("".join(c if c.isalnum() else " " for c in t if unicodedata.category(c) != "Mn").split())


def _erreur(e):
    if isinstance(e, urllib.error.HTTPError):
        return {401: "Home Assistant refuse le jeton.", 404: "Home Assistant ne connaît pas ce service ou cet élément."}.get(
            e.code, f"Home Assistant a répondu par l'erreur {e.code}.")
    return "Home Assistant ne répond pas."


# ================================================================== MUSIC ASSISTANT

def lecteurs():
    """[(entity_id, nom, état)] : les lecteurs Music Assistant (à défaut, tous les media_player)."""
    tous = _etats("media_player")
    mass = [e for e in tous if "mass_player_type" in (e.get("attributes") or {})
            or "active_queue" in (e.get("attributes") or {})]
    return [(e["entity_id"], _nom(e), e.get("state")) for e in (mass or tous)]


def lecteur_actuel(liste=None):
    """Le lecteur choisi EXPLICITEMENT (« joue sur le salon »). Jamais d'enceinte devinée : par défaut
    la musique sort sur le PC (casque), pour ne réveiller personne."""
    liste = liste if liste is not None else lecteurs()
    choisi = prefs().get("lecteur")
    if not choisi or choisi == "pc":              # « ce PC » : le lecteur Music Assistant du PC, s'il est défini
        choisi = prefs().get("lecteur_pc")
    for ident, nom, etat in liste:
        if ident == choisi:
            return ident, nom
    return None, None


def choisir_lecteur(nom):
    liste = lecteurs()
    cle = _simple(nom)
    for ident, n, _ in liste:
        if cle and (cle in _simple(n) or cle in _simple(ident)):
            enregistrer_pref("lecteur", ident)
            return f"C'est noté, je joue maintenant sur « {n} »."
    return "Je ne trouve pas ce lecteur. Lecteurs : " + ", ".join(n for _, n, _ in liste) + "." if liste else \
        "Je ne vois aucun lecteur dans Home Assistant."


def definir_lecteur_pc(nom):
    """« utilise X comme lecteur de mon PC » : un lecteur Music Assistant qui sort sur ce PC."""
    cle = _simple(nom)
    for ident, n, _ in lecteurs():
        if cle and (cle in _simple(n) or cle in _simple(ident)):
            enregistrer_pref("lecteur_pc", ident)
            enregistrer_pref("lecteur", "pc")
            return f"C'est noté : « {n} » est le lecteur de ton PC. Par défaut, la musique passera par Music Assistant sur ce lecteur."
    return "Je ne trouve pas ce lecteur dans Music Assistant."


def _entree_mass():
    ancien = _cache["mass"]
    if ancien[1] and time.time() - ancien[0] < 600:
        return ancien[1]
    for e in _ha("/api/config/config_entries/entry"):
        if e.get("domain") == "music_assistant":
            _cache["mass"] = (time.time(), e["entry_id"])
            return e["entry_id"]
    raise RuntimeError("Music Assistant n'est pas installé dans Home Assistant.")


def _chercher_media(requete, type_media):
    d = _service("music_assistant", "search", {
        "config_entry_id": _entree_mass(), "name": requete, "media_type": [type_media], "limit": 5}, reponse=True)
    reponse = (d or {}).get("service_response") or {}
    cle = {"playlist": "playlists", "artist": "artists", "album": "albums", "track": "tracks", "radio": "radio"}[type_media]
    return reponse.get(cle) or []


def _nom_pc(liste):
    for i, n, _ in liste:
        if i == prefs().get("lecteur_pc"):
            return n
    return "?"


def musique_ha(action, argument=None):
    """Exécute une intention musicale via Home Assistant. None si non disponible (→ outils locaux)."""
    if not disponible():
        return None
    try:
        liste = lecteurs()
    except Exception:
        return None
    if not liste:
        return None
    ident, nom = lecteur_actuel(liste)
    try:
        if action == "lecteurs":
            return ("Lecteurs : ce PC" + (f" ({_nom_pc(liste)})" if prefs().get("lecteur_pc") else " (casque, via mpv)")
                    + (" (actuel)" if not ident or ident == prefs().get("lecteur_pc") else "") + ", "
                    + ", ".join(f"{n} [{i.split('.', 1)[-1]}]{' (actuel)' if i == ident else ''}" for i, n, _ in liste) + ".")
        if action == "choisir":
            return choisir_lecteur(argument)
        if not ident:
            return None                    # aucun lecteur choisi : ce PC
        if action in ("pause", "stop", "reprendre", "suivant", "precedent"):
            service = {"pause": "media_pause", "stop": "media_stop", "reprendre": "media_play",
                       "suivant": "media_next_track", "precedent": "media_previous_track"}[action]
            _service("media_player", service, {"entity_id": ident})
            return {"pause": "Musique en pause.", "stop": "J'ai arrêté la musique.", "reprendre": "C'est reparti.",
                    "suivant": "Morceau suivant.", "precedent": "Morceau précédent."}[action] + f" ({nom})"
        if action == "volume":
            niveau = max(0, min(100, int(argument)))
            _service("media_player", "volume_set", {"entity_id": ident, "volume_level": niveau / 100})
            return f"Volume à {niveau} % sur {nom}."
        if action in ("volume_plus", "volume_moins"):
            _service("media_player", "volume_up" if action == "volume_plus" else "volume_down", {"entity_id": ident})
            return "Volume " + ("augmenté" if action == "volume_plus" else "baissé") + f" sur {nom}."
        if action == "en_cours":
            for e in _etats("media_player"):
                if e["entity_id"] == ident:
                    a = e.get("attributes") or {}
                    if e.get("state") in ("playing", "paused") and a.get("media_title"):
                        return f"C'est « {a['media_title']} » de {a.get('media_artist', 'artiste inconnu')} sur {nom}."
            return "Rien ne joue pour l'instant."
        if action == "jouer":
            genre, requete = argument
            return _jouer_mass(ident, nom, genre, requete)
    except urllib.error.HTTPError as e:
        return _erreur(e) + (" Vérifie que Music Assistant est bien installé." if e.code == 404 else "")
    except Exception as e:
        return f"Music Assistant : {e}" if "Music Assistant" in str(e) else _erreur(e)
    return None


def _jouer_mass(ident, nom, genre, requete):
    type_media = {"playlist": "playlist", "radio": "radio", "musique": "artist"}.get(genre, "artist")
    requete = requete.strip()
    if not requete:
        return "Quelle musique ? Le nom d'une playlist, d'un artiste ou d'une radio."
    trouves = _chercher_media(requete, type_media)
    if not trouves and genre == "musique":
        type_media = "track"
        trouves = _chercher_media(requete, type_media)
    if not trouves and genre == "musique":
        type_media = "playlist"
        trouves = _chercher_media(requete, type_media)
    if not trouves:
        return f"Je ne trouve rien pour « {requete} » dans Music Assistant."
    premier = trouves[0]
    donnees = {"entity_id": ident, "media_id": premier.get("uri") or premier.get("name"),
               "media_type": type_media, "enqueue": "replace"}
    if type_media in ("artist", "track"):
        donnees["radio_mode"] = True            # enchaîne des morceaux similaires
    _service("music_assistant", "play_media", donnees)
    quoi = {"playlist": "la playlist", "artist": "l'artiste", "track": "le titre", "radio": "la radio"}[type_media]
    return f"Je lance {quoi} « {premier.get('name', requete)} » sur {nom}."


# ================================================================== MINUTEURS

def _hms(secondes):
    return "%02d:%02d:%02d" % (secondes // 3600, secondes % 3600 // 60, secondes % 60)


def minuteur_demarrer(secondes, objet=""):
    """Reflète le minuteur dans Home Assistant (le rappel local assure la notification de fin).
    Renvoie une courte note à ajouter à la réponse, ou ''."""
    if not disponible():
        return ""
    try:
        minuteurs = _etats("timer")
        if not minuteurs:
            return " (Astuce : crée une entrée « Minuteur » dans Home Assistant pour le voir aussi là-bas.)"
        libres = [e for e in minuteurs if e.get("state") == "idle"]
        prefere = prefs().get("minuteur")
        libres.sort(key=lambda e: e["entity_id"] != prefere)
        if not libres:
            return " (Tous tes minuteurs Home Assistant sont occupés ; crée-en un autre pour en lancer plusieurs.)"
        _service("timer", "start", {"entity_id": libres[0]["entity_id"], "duration": _hms(max(1, secondes))})
        return f" (Aussi dans Home Assistant : {_nom(libres[0])}.)"
    except Exception as e:
        return f" ({_erreur(e)} Minuteur local seulement.)"


def minuteurs_actifs():
    """Lignes décrivant les minuteurs Home Assistant en cours."""
    if not disponible():
        return []
    lignes = []
    try:
        for e in _etats("timer"):
            if e.get("state") == "active":
                fin = (e.get("attributes") or {}).get("finishes_at")
                reste = ""
                if fin:
                    delta = datetime.datetime.fromisoformat(fin) - datetime.datetime.now(
                        datetime.datetime.fromisoformat(fin).tzinfo)
                    reste = f" : encore {max(0, int(delta.total_seconds()) // 60)} min {max(0, int(delta.total_seconds())) % 60} s"
                lignes.append(f"{_nom(e)}{reste}")
            elif e.get("state") == "paused":
                lignes.append(f"{_nom(e)} (en pause)")
    except Exception:
        return []
    return lignes


def minuteurs_annuler():
    if not disponible():
        return 0
    n = 0
    try:
        for e in _etats("timer"):
            if e.get("state") in ("active", "paused"):
                _service("timer", "cancel", {"entity_id": e["entity_id"]})
                n += 1
    except Exception:
        pass
    return n


def minuteurs_pause(reprise=False):
    n = 0
    if not disponible():
        return 0
    try:
        for e in _etats("timer"):
            if e.get("state") == ("paused" if reprise else "active"):
                _service("timer", "start" if reprise else "pause", {"entity_id": e["entity_id"]})
                n += 1
    except Exception:
        pass
    return n


# ================================================================== CALENDRIERS

def calendriers():
    if not disponible():
        return []
    try:
        liste = _ha("/api/calendars")
    except Exception:
        return []
    filtre = prefs().get("calendriers")
    return [c for c in liste if not filtre or c.get("entity_id") in filtre]


def _en_local(valeur):
    """{"dateTime": ...} ou {"date": ...} -> (datetime local sans fuseau, journée entière)."""
    if not isinstance(valeur, dict):
        return None, False
    if valeur.get("dateTime"):
        d = datetime.datetime.fromisoformat(valeur["dateTime"].replace("Z", "+00:00"))
        return (d.astimezone().replace(tzinfo=None) if d.tzinfo else d), False
    if valeur.get("date"):
        return datetime.datetime.fromisoformat(valeur["date"]), True
    return None, False


def evenements(debut, fin):
    """[(datetime, journée_entière, titre, lieu)] sur [debut, fin] (dates). None si pas de calendrier HA."""
    liste = calendriers()
    if not liste:
        return None
    a = datetime.datetime.combine(debut, datetime.time.min).astimezone().astimezone(datetime.timezone.utc)
    b = datetime.datetime.combine(fin + datetime.timedelta(days=1), datetime.time.min).astimezone().astimezone(datetime.timezone.utc)
    resultats = []
    for c in liste:
        try:
            adresse = f"/api/calendars/{c['entity_id']}?" + urllib.parse.urlencode({
                "start": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": b.strftime("%Y-%m-%dT%H:%M:%SZ")})
            for ev in _ha(adresse):
                d, jour = _en_local(ev.get("start"))
                if d:
                    resultats.append((d, jour, str(ev.get("summary") or "(sans titre)"), str(ev.get("location") or "")))
        except Exception:
            continue
    return sorted(resultats, key=lambda r: r[0])


def ajouter_evenement(texte):
    """« ajoute un rendez-vous demain à 14h chez le dentiste ». None si pas de calendrier HA."""
    import outils_locaux as o
    liste = calendriers()
    if not liste:
        return None
    p = o.Phrase(texte)
    s = p.chaine
    maintenant = datetime.datetime.now()
    jour = None
    for m in re.finditer(r"\b(apres demain|demain|aujourd hui|ce soir)\b", s):
        jour = maintenant.date() + datetime.timedelta(days={"apres demain": 2, "demain": 1}.get(m.group(1), 0))
        p.masquer(m)
    if jour is None:
        m = re.search(r"\b(?:le\s+)?(\d{1,2}(?:er)?\s+(?:" + "|".join(o.MOIS) + r")(?:\s+\d{4})?|\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?)\b", s)
        if m:
            jour = o.lire_date(m.group(1), maintenant.date())
            p.masquer(m)
    if jour is None:
        m = re.search(r"\b(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?:\s+prochain)?\b", s)
        if m:
            avance = (o.JOURS.index(m.group(1)) - maintenant.weekday()) % 7 or 7
            jour = maintenant.date() + datetime.timedelta(days=avance)
            p.masquer(m)
    heure = o.HEURE.search(s)
    duree = 3600
    if heure:
        p.masquer(heure)
        h, mi = int(heure.group(1)), int(heure.group(2) or 0)
        if h > 23 or mi > 59:
            heure = None
    m = re.search(r"\bpendant\s+", s)
    if m:
        d = o.DUREE.match(s, m.end())
        if d:
            secondes, _ = o.lire_duree(d.group(0))
            if secondes:
                duree = secondes
                p.masquer(re.compile(r"pendant\s+" + re.escape(d.group(0))).search(s))
    if jour is None:
        return ("Pour quand ? Par exemple : « ajoute un rendez-vous demain à 14h chez le dentiste »."
                if heure else "Pour quel jour ? Par exemple : « ajoute un rendez-vous lundi à 10h : réunion »."
                )
    titre = _titre_evenement(p)
    cible = prefs().get("calendrier_ecriture") or liste[0]["entity_id"]
    donnees = {"entity_id": cible, "summary": titre or "Rendez-vous"}
    if heure:
        debut = datetime.datetime.combine(jour, datetime.time(h, mi))
        fin = debut + datetime.timedelta(seconds=duree)
        donnees["start_date_time"], donnees["end_date_time"] = debut.strftime("%Y-%m-%d %H:%M:%S"), fin.strftime("%Y-%m-%d %H:%M:%S")
        quand = f"{o.JOURS[jour.weekday()]} {jour.day}/{jour.month} à {h}h{mi:02d}"
    else:
        donnees["start_date"], donnees["end_date"] = jour.isoformat(), (jour + datetime.timedelta(days=1)).isoformat()
        quand = f"{o.JOURS[jour.weekday()]} {jour.day}/{jour.month} (toute la journée)"
    try:
        _service("calendar", "create_event", donnees)
    except urllib.error.HTTPError as e:
        return ("Ce calendrier n'accepte pas l'ajout d'événements (utilise un calendrier local ou Google). "
                if e.code in (400, 500) else _erreur(e))
    except Exception as e:
        return _erreur(e)
    return f"C'est ajouté à ton calendrier : « {donnees['summary']} », {quand}."


def _titre_evenement(p):
    commande = re.compile(r"^(?:ajoute|ajouter|cree|creer|mets|met|programme|planifie|rajoute|inscris|peux|tu|moi|"
                          r"un|une|a|mon|ma|mes|dans|sur|agenda|calendrier|rendez|vous|rdv|evenement|"
                          r"le|la|de|d|pour|chez|stp|s|il|te|plait|prochain|:)$")
    mots = [(m, o) for m, o, c in zip(p.mots, p.mots_origine, p.masque) if not c]
    while mots and commande.match(mots[0][0]):
        mots.pop(0)
    while mots and commande.match(mots[-1][0]):
        mots.pop()
    import outils_locaux
    return outils_locaux.apostrophes(" ".join(o for _, o in mots))[:120]
