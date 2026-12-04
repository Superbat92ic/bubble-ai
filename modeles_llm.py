# -*- coding: utf-8 -*-
"""Les modèles de LM Studio : liste, chargement et nom affiché.

La liste est lue dans LM Studio : tout modèle téléchargé apparaît tout seul.
Un seul modèle de discussion reste chargé à la fois (PC sans carte graphique).
"""

import ctypes
import json
import os
import re
import subprocess
import threading
import urllib.request

import agent

MODELE_PAR_DEFAUT = agent.CLE_MODELE_LM_STUDIO     # qwen3.5-4b
CONTEXTE = 8192            # taille de mémoire demandée au chargement
PART_RAM_MAXIMUM = 0.80    # au-delà, le PC risque de se figer
DELAI_CHARGEMENT = 900

verrou_chargement = threading.Lock()

# (morceaux à trouver dans le nom du modèle, nom affiché)
NOMS_CONNUS = (
    (("qwen35", "4b"), "Qwen3.5 4B"),
    (("qwen25coder", "32b"), "Qwen2.5 Coder 32B"),
    (("qwen25coder", "14b"), "Qwen2.5 Coder 14B"),
    (("qwen25coder", "7b"), "Qwen2.5 Coder 7B"),
    (("qwen3vl", "4b", "heretic"), "Qwen3-VL 4B Heretic"),
    (("gemma3", "4b"), "Gemma 3 4B"),
    (("ministral", "3b"), "Ministral 3B (ancien Bubble)"),
)


def compact(texte):
    return re.sub(r"[^a-z0-9]", "", str(texte).lower())


def nom_affiche(cle, nom_lm_studio=""):
    texte = compact(cle) + " " + compact(nom_lm_studio)
    for morceaux, nom in NOMS_CONNUS:
        if all(m in texte for m in morceaux):
            return nom
    return nom_lm_studio or cle.split("/")[-1]


def ram_totale():
    """Mémoire vive du PC en octets, ou 0 si on ne sait pas."""
    try:
        if os.name == "nt":
            class Etat(ctypes.Structure):
                _fields_ = [("taille", ctypes.c_ulong), ("charge", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in
                    ("total", "libre", "tp", "lp", "tv", "lv", "etendu")]
            etat = Etat()
            etat.taille = ctypes.sizeof(Etat)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(etat))
            return int(etat.total)
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        return 0


def _lire_json(url, delai=4):
    with urllib.request.urlopen(url, timeout=delai) as reponse:
        return json.load(reponse)


def _racine():
    return agent.URL_LM_STUDIO.rsplit("/v1", 1)[0]


def _depuis_api():
    """API de LM Studio (versions récentes) : la plus complète."""
    resultat = []
    for m in _lire_json(_racine() + "/api/v1/models")["models"]:
        if m.get("type") != "llm":
            continue
        instances = [(i.get("id"), (i.get("config") or {}).get("context_length"))
                     for i in m.get("loaded_instances") or []]
        resultat.append({
            "cle": m["key"], "nom_lm": m.get("display_name") or "",
            "taille": m.get("size_bytes") or 0, "instances": instances,
            "vision": bool((m.get("capabilities") or {}).get("vision"))})
    return resultat


def _depuis_lms():
    """Pour un LM Studio plus ancien : commandes lms ls et lms ps."""
    executable = agent.trouver_commande_lms()
    charges = {}
    for i in json.loads(agent.executer_lms(executable, "ps", "--json", timeout=20)):
        cle = i.get("modelKey") or i.get("path")
        charges.setdefault(cle, []).append((i.get("identifier"), i.get("contextLength")))
    resultat = []
    for m in json.loads(agent.executer_lms(executable, "ls", "--json", timeout=30)):
        if m.get("type") not in (None, "llm"):
            continue
        cle = m.get("modelKey") or m.get("path")
        if not cle or "embed" in cle.lower():
            continue
        resultat.append({
            "cle": cle, "nom_lm": m.get("displayName") or "",
            "taille": m.get("sizeBytes") or 0, "instances": charges.get(cle, []),
            "vision": bool(m.get("vision"))})
    return resultat


def lister():
    """Liste des modèles téléchargés. Lève une erreur si LM Studio ne répond pas."""
    try:
        modeles = _depuis_api()
    except Exception as erreur_api:
        try:
            modeles = _depuis_lms()
        except Exception as erreur_lms:
            agent.journaliser(f"Liste des modèles impossible : {erreur_api} / {erreur_lms}")
            raise RuntimeError(
                "LM Studio ne répond pas. Il est peut-être encore en train de démarrer.")
    # Les modèles de dessin ne se chargent pas dans LM Studio : service séparé.
    modeles = [m for m in modeles if not re.search(r"diffusion|z[-_]?image", m["cle"].lower())]
    ram = ram_totale()
    for m in modeles:
        m["nom"] = nom_affiche(m["cle"], m.pop("nom_lm"))
        m["trop_lourd"] = bool(ram and not m["instances"]
                               and m["taille"] > ram * PART_RAM_MAXIMUM)
    modeles.sort(key=lambda m: (not est_defaut(m["cle"]), m["nom"].lower()))
    return modeles


def est_defaut(cle):
    return cle == MODELE_PAR_DEFAUT or agent.correspond_au_modele_qwen(cle)


def trouver(modeles, cle):
    """Le modèle demandé ; sans demande, Qwen3.5 puis le premier utilisable."""
    if cle:
        trouve = next((m for m in modeles if m["cle"] == cle), None)
        if trouve:
            return trouve
        raise RuntimeError(f"Le modèle « {cle} » n'est plus dans LM Studio. Choisis-en un autre.")
    for m in modeles:
        if est_defaut(m["cle"]):
            return m
    for m in modeles:
        if not m["trop_lourd"]:
            return m
    raise RuntimeError("Aucun modèle utilisable dans LM Studio.")


def assurer_charge(cle):
    """Charge le modèle si besoin. Renvoie (identifiant, contexte, modèle)."""
    with verrou_chargement:
        modeles = lister()
        modele = trouver(modeles, cle)
        if modele["instances"]:
            identifiant, contexte = modele["instances"][0]
            return identifiant, int(contexte or 4096), modele
        if modele["trop_lourd"]:
            raise RuntimeError(
                f"{modele['nom']} pèse {modele['taille'] / 1e9:.0f} Go : c'est trop pour la "
                f"mémoire de ce PC ({ram_totale() / 2**30:.0f} Go). Choisis un modèle plus petit.")
        executable = agent.trouver_commande_lms()
        # Libère la mémoire : un seul modèle de discussion à la fois.
        for autre in modeles:
            for identifiant, _ in autre["instances"]:
                try:
                    agent.executer_lms(executable, "unload", identifiant, timeout=60)
                except Exception as erreur:
                    agent.journaliser(f"Déchargement de {identifiant} : {erreur}")
        # "bubble-qwen35-4b" : le nom que l'assistant vocal connaît déjà.
        identifiant = "bubble-qwen35-4b" if est_defaut(modele["cle"]) else "bubble-chat"
        agent.journaliser(f"Chargement du modèle {modele['cle']}")
        try:
            agent.executer_lms(
                executable, "load", modele["cle"], "--context-length", str(CONTEXTE),
                "--gpu", "off", "--identifier", identifiant, timeout=DELAI_CHARGEMENT)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{modele['nom']} met trop de temps à se charger.")
        except RuntimeError as erreur:
            agent.journaliser(str(erreur))
            raise RuntimeError(
                f"LM Studio n'a pas pu charger {modele['nom']} (détail dans agent.log).")
        return identifiant, CONTEXTE, modele


def demarrer_serveur():
    """Démarre LM Studio et son serveur local, sans charger de modèle."""
    executable = agent.trouver_commande_lms()
    try:
        agent.executer_lms(executable, "daemon", "up", timeout=30)
    except Exception as erreur:
        agent.journaliser(f"Daemon LM Studio : {erreur}")
    if agent.obtenir_modeles_api() is None:
        try:
            agent.executer_lms(executable, "server", "start", "--port", "1234", timeout=30)
        except Exception as erreur:
            agent.journaliser(f"Serveur LM Studio : {erreur}")
