# -*- coding: utf-8 -*-
"""Choisit les informations de Home Assistant utiles à une question.

Lecture seule. Tout envoyer à Qwen serait trop long : on ne garde que les
appareils qui concernent la question.
"""

import unicodedata
from datetime import datetime

LIGNES_MAXIMUM = 20
CARACTERES_MAXIMUM = 1800

# Seuls ces types peuvent être lus. Les personnes, la géolocalisation,
# les caméras, etc. ne sont jamais transmis.
DOMAINES_LUS = {"sensor", "binary_sensor", "weather", "switch", "light",
                "media_player", "climate", "cover", "fan", "sun"}
# Capteurs de téléphone qui révéleraient une position ou le réseau.
NOMS_EXCLUS = ("geocod", "location", "localisation", "position", "ssid", "bssid",
               "adresse", "address", "latitude", "longitude")
# Pour cacher des appareils en plus, ajoute un morceau de leur identifiant ici.
ENTITES_MASQUEES = []

MOTS_SUJETS = {
    "meteo": {"meteo", "dehors", "exterieur", "exterieure", "pluie", "pleut", "pleuvoir",
              "pleuvra", "vent", "neige", "neiger", "nuageux", "nuages", "soleil",
              "prevision", "previsions", "parapluie", "orage", "brouillard",
              "temperature", "humidite", "degre", "degres", "chaud", "froid"},
    "station": {"temperature", "humidite", "degre", "degres", "station", "vapeur",
                "steam", "capteur", "capteurs", "thermometre", "chaud", "froid"},
    "imprimante": {"toner", "toners", "tonner", "encre", "imprimante", "cartouche",
                   "cartouches", "impression", "imprimer", "brother"},
    "energie": {"consommation", "conso", "consomme", "electricite", "energie",
                "electrique", "puissance", "courant", "tension", "watt", "watts",
                "kwh", "compteur"},
    "internet": {"internet", "livebox", "wifi", "connexion", "debit",
                 "telechargement", "televersement"},
    "mouvement": {"mouvement", "mouvements", "detecteur", "presence"},
    "medias": {"tele", "television", "tv", "musique", "enceinte", "enceintes",
               "chromecast"},
}
PHRASES_METEO = ("quel temps", "temps qu il fait", "temps dehors", "temps fera",
                 "temps demain", "fait il beau", "il fait beau", "fera t il beau")
MOTS_PREVISION = {"demain", "prevision", "previsions", "semaine", "weekend", "apres",
                  "fera", "pleuvra", "jours", "prochains"}
# Mots trop courants pour désigner un appareil précis.
MOTS_COURANTS = {
    "bubble", "quel", "quelle", "quels", "quelles", "maison", "niveau", "etat",
    "fait", "donne", "donnes", "avec", "dans", "pour", "etre", "est", "elle", "tout",
    "toute", "combien", "comment", "peux", "veux", "sais", "dire", "merci", "salut",
    "bonjour", "aujourd", "demain", "soir", "matin", "temps", "alors", "aussi",
    "encore", "sensor", "esp32", "series", "vitesse", "station", "meteo", "chose",
    "actif", "active", "moins", "plus"
}
SOURCES = {
    "meteo": "Météo EXTÉRIEURE (service météo de Home Assistant)",
    "station": "Capteurs de la station ESP32 de la maison (pas la météo dehors)",
    "imprimante": "Imprimante",
    "energie": "Mesures électriques",
    "internet": "Box Internet",
    "mouvement": "Détecteurs",
    "medias": "Appareils multimédias",
    "autre": "Autres appareils",
}
NOTES = {
    "energie": ("Chaque mesure ne concerne que l'appareil de son nom. Ne la présente "
                "pas comme le total de la maison, et n'additionne rien. Une "
                "consommation en kWh est un cumul, pas forcément celle du jour."),
    "imprimante": ("Si deux capteurs donnent des niveaux différents pour la même "
                   "couleur, cite les deux."),
}
CONDITIONS = {
    "clear-night": "nuit claire", "cloudy": "nuageux", "exceptional": "exceptionnel",
    "fog": "brouillard", "hail": "grêle", "lightning": "orage",
    "lightning-rainy": "orage et pluie", "partlycloudy": "partiellement nuageux",
    "pouring": "forte pluie", "rainy": "pluie", "snowy": "neige",
    "snowy-rainy": "pluie et neige", "sunny": "ensoleillé", "windy": "venteux",
    "windy-variant": "venteux et nuageux"
}
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def mots_de(texte):
    texte = unicodedata.normalize("NFD", str(texte).lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return "".join(c if c.isalnum() else " " for c in texte).split()


def sujets(question):
    mots = mots_de(question)
    trouves = [s for s, liste in MOTS_SUJETS.items() if liste & set(mots)]
    if "meteo" not in trouves and any(p in " ".join(mots) for p in PHRASES_METEO):
        trouves.insert(0, "meteo")
    # "dehors" : la station de la maison n'est pas concernée.
    if {"dehors", "exterieur", "exterieure"} & set(mots) and "station" in trouves:
        trouves.remove("station")
    return trouves


def analyser(question, precedente=""):
    """(sujets, mots précis, texte utilisé). Suit les questions du genre « et demain ? »."""
    trouves = sujets(question)
    mots = mots_de(question)
    if not trouves and precedente and mots[:1] == ["et"] and len(mots) <= 8:
        trouves = sujets(precedente)
        question = precedente + " " + question
    precis = {m for m in mots_de(question) if len(m) >= 4} - MOTS_COURANTS
    return trouves, precis, question


def veut_prevision(question):
    return bool(MOTS_PREVISION & set(mots_de(question)))


def lisible(entite):
    identifiant = entite.get("entity_id", "")
    if identifiant.split(".")[0] not in DOMAINES_LUS:
        return False
    nom = str(entite.get("attributes", {}).get("friendly_name", ""))
    cle = "".join(mots_de(identifiant + " " + nom))
    return not any(interdit in cle for interdit in NOMS_EXCLUS) \
        and not any(m in identifiant for m in ENTITES_MASQUEES)


def correspond(sujet, entite, capteurs_station):
    identifiant = entite["entity_id"]
    domaine = identifiant.split(".")[0]
    attributs = entite.get("attributes", {})
    classe = attributs.get("device_class")
    texte = " ".join(mots_de(identifiant + " " + str(attributs.get("friendly_name", ""))))
    station = identifiant in capteurs_station
    if sujet == "station":
        return station
    if station:
        return False
    if sujet == "meteo":
        return domaine == "weather"
    if sujet == "imprimante":
        return any(m in texte for m in ("toner", "brother", "imprimante", "printer",
                                        "dcp", "encre", "cartridge"))
    if sujet == "energie":
        return classe in ("energy", "power", "current", "voltage")
    if sujet == "internet":
        return any(m in texte for m in ("livebox", "download", "upload", "internet"))
    if sujet == "mouvement":
        return classe in ("motion", "occupancy", "presence")
    if sujet == "medias":
        return domaine == "media_player"
    return False


def decrire(entite):
    identifiant = entite["entity_id"]
    domaine = identifiant.split(".")[0]
    attributs = entite.get("attributes", {})
    # Les noms viennent de Home Assistant : une seule ligne, longueur limitée.
    nom = " ".join(str(attributs.get("friendly_name") or identifiant).split())[:60]
    valeur = " ".join(str(entite.get("state", "unknown")).split())[:60]
    if valeur in ("unavailable", "unknown", ""):
        return f"- {nom} : indisponible"
    if domaine == "weather":
        details = [CONDITIONS.get(valeur, valeur)]
        for cle, libelle, unite in (
                ("temperature", "température", attributs.get("temperature_unit", "°C")),
                ("humidity", "humidité", "%"),
                ("wind_speed", "vent", attributs.get("wind_speed_unit", ""))):
            if attributs.get(cle) is not None:
                details.append(f"{libelle} {attributs[cle]} {unite}".strip())
        return f"- {nom} : " + ", ".join(details)
    if valeur in ("on", "off"):
        if attributs.get("device_class") in ("motion", "occupancy", "presence"):
            valeur = "détecté" if valeur == "on" else "non détecté"
        elif domaine in ("switch", "light", "fan", "media_player"):
            valeur = "allumé" if valeur == "on" else "éteint"
    unite = str(attributs.get("unit_of_measurement", ""))[:15]
    return f"- {nom} : {valeur} {unite}".rstrip()


def selectionner(etats, trouves, precis, capteurs_station, autorises=None):
    """Texte à donner à Qwen. autorises : limite les sujets (None = tout)."""
    lisibles = [e for e in etats if lisible(e)
                and (autorises is None or e["entity_id"] in capteurs_station)]

    groupes = {}
    deja = set()
    for sujet in trouves:
        groupe = [e for e in lisibles if correspond(sujet, e, capteurs_station)]
        # Les appareils nommés dans la question passent en premier.
        groupe.sort(key=lambda e: -score(e, precis))
        groupes[sujet] = groupe
        deja.update(e["entity_id"] for e in groupe)
    if not trouves and autorises is None:
        autres = [e for e in lisibles if score(e, precis) > 0]
        autres.sort(key=lambda e: -score(e, precis))
        groupes["autre"] = autres[:8]

    # Chacun son tour, pour qu'un sujet n'écrase pas les autres.
    choisies = {sujet: [] for sujet in groupes}
    total = nombre = 0
    coupe = False
    for rang in range(max((len(g) for g in groupes.values()), default=0)):
        for sujet, groupe in groupes.items():
            if rang >= len(groupe):
                continue
            ligne = decrire(groupe[rang])
            if nombre >= LIGNES_MAXIMUM or total + len(ligne) > CARACTERES_MAXIMUM:
                coupe = True
                continue
            choisies[sujet].append(ligne)
            total += len(ligne)
            nombre += 1

    blocs = []
    for sujet, lignes in choisies.items():
        if lignes:
            bloc = SOURCES[sujet] + " :\n" + "\n".join(lignes)
            if sujet in NOTES:
                bloc += "\n(" + NOTES[sujet] + ")"
            blocs.append(bloc)
        elif sujet != "autre" and (autorises is None or sujet in autorises):
            blocs.append(SOURCES[sujet] + " : aucune information trouvée.")
    if coupe:
        blocs.append("(Liste raccourcie : d'autres appareils existent.)")
    return "\n\n".join(blocs)


def score(entite, precis):
    mots = set(mots_de(entite["entity_id"].split(".", 1)[1] + " "
                       + str(entite.get("attributes", {}).get("friendly_name", ""))))
    return len(precis & mots)


def decrire_previsions(previsions, unite="°C"):
    lignes = []
    for jour in previsions[:5]:
        try:
            date = datetime.fromisoformat(
                str(jour["datetime"]).replace("Z", "+00:00")).astimezone()
        except (KeyError, ValueError):
            continue
        details = [CONDITIONS.get(jour.get("condition"), str(jour.get("condition", "")))]
        if jour.get("templow") is not None:
            details.append(f"minimum {jour['templow']} {unite}")
        if jour.get("temperature") is not None:
            details.append(f"maximum {jour['temperature']} {unite}")
        if jour.get("precipitation_probability") is not None:
            details.append(f"risque de pluie {jour['precipitation_probability']} %")
        elif jour.get("precipitation") is not None:
            details.append(f"précipitations {jour['precipitation']} mm")
        lignes.append(f"- {JOURS[date.weekday()]} {date:%d/%m} : " + ", ".join(details))
    return "\n".join(lignes)
