# -*- coding: utf-8 -*-
"""Teste ACE-Step 1.5 : demande un morceau à son API locale, mesure le temps, enregistre le MP3.
Usage :  python tester_musique.py [durée_en_secondes] [description]
Aucune bibliothèque à installer (Python seul)."""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HOTE = os.environ.get("ACESTEP_URL", "http://127.0.0.1:8001")
duree = int(sys.argv[1]) if len(sys.argv) > 1 else 30
description = " ".join(sys.argv[2:]) or "energetic indie rock, electric guitars, driving drums, instrumental"
sortie = os.path.join(os.path.expanduser("~"), "Desktop", "test_acestep.mp3")


def appeler(chemin, donnees=None):
    requete = urllib.request.Request(
        HOTE + chemin, data=None if donnees is None else json.dumps(donnees).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


debut = time.monotonic()
reponse = appeler("/release_task", {
    "prompt": description, "lyrics": "", "audio_duration": duree,
    "inference_steps": 8, "batch_size": 1, "thinking": False, "audio_format": "mp3"})
tache = reponse["data"]["task_id"]
print(f"Tâche envoyée ({duree} s de musique) : {description}")

while True:
    time.sleep(5)
    infos = appeler("/query_result", {"task_id_list": [tache]})["data"][0]
    ecoule = time.monotonic() - debut
    if infos["status"] == 1:
        break
    if infos["status"] == 2:
        sys.exit(f"Échec après {ecoule:.0f} s : {infos.get('result')}")
    print(f"  ... en cours ({ecoule:.0f} s)", flush=True)
    if ecoule > 3600:
        sys.exit("Plus d'une heure : arrêt du test.")

resultat = infos["result"]
resultat = json.loads(resultat) if isinstance(resultat, str) else resultat
fichier = resultat[0]["file"]
adresse = fichier if fichier.startswith("http") else HOTE + fichier
with urllib.request.urlopen(adresse, timeout=120) as r, open(sortie, "wb") as f:
    f.write(r.read())
total = time.monotonic() - debut
print(f"\nTerminé : {duree} s de musique générés en {total:.0f} s ({total / duree:.1f} s par seconde de musique).")
print("Fichier :", sortie)
