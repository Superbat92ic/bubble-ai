# -*- coding: utf-8 -*-
"""Reconnaît les personnes enregistrées et écrit le nom dans etat_visage.txt."""

import os
import sys
import threading
import time

import numpy as np

import visages

ETAT_FICHIER = os.path.join(visages.DOSSIER, "etat_visage.txt")
CAMERA_FICHIER = os.path.join(visages.DOSSIER, "etat_camera.txt")
DELAI_RECONNEXION = 5

THRESHOLD_ENTREE = 0.40   # pour reconnaître quelqu'un
THRESHOLD_SORTIE = 0.35   # pour continuer à le reconnaître
TAUX_ENTREE = 0.60
TAUX_SORTIE = 0.40
STABILITE_NECESSAIRE = 2.0
INTERVALLE_ANALYSE = 1.0


def enregistrer_etat(etat):
    try:
        with open(ETAT_FICHIER, "w", encoding="utf-8") as fichier:
            fichier.write(etat)
    except OSError:
        pass


def signaler_camera(etat):
    try:
        with open(CAMERA_FICHIER, "w", encoding="utf-8") as fichier:
            fichier.write(etat)
    except OSError:
        pass


def decider(scores, etat_courant):
    """scores : une entrée {nom: score} par image contenant un visage."""
    if not scores:
        return "Personne"
    candidats = []
    for nom in scores[0]:
        valeurs = np.array([s[nom] for s in scores])
        deja = nom == etat_courant
        seuil = THRESHOLD_SORTIE if deja else THRESHOLD_ENTREE
        taux = TAUX_SORTIE if deja else TAUX_ENTREE
        if valeurs.mean() >= seuil and (valeurs >= seuil).mean() >= taux:
            candidats.append((float(valeurs.mean()), nom))
    return max(candidats)[1] if candidats else "Inconnu"


def surveiller_parent():
    # Le tuyau stdin se ferme quand agent.py disparaît.
    try:
        while os.read(0, 1024):
            pass
    except OSError:
        pass
    enregistrer_etat("Inconnu")
    os._exit(0)


def analyser_flux(reponse, detecteur, reconnaisseur, personnes):
    etat_courant = "Personne"
    candidat = None
    depuis = 0.0
    scores = []
    debut = time.monotonic()
    connectee = False

    for image in visages.lire_images(reponse):
        if not connectee:
            connectee = True
            signaler_camera("disponible")
            print("Reconnaissance active.", flush=True)

        hauteur, largeur = image.shape[:2]
        detecteur.setInputSize((largeur, hauteur))
        _, trouves = detecteur.detect(image)

        if trouves is not None and len(trouves) > 0:
            visage = visages.plus_grand_visage(trouves)
            empreinte = visages.calculer_empreinte(reconnaisseur, image, visage)
            scores.append({
                nom: visages.meilleur_score(reconnaisseur, empreinte, base)
                for nom, base in personnes.items()
            })

        maintenant = time.monotonic()
        if maintenant - debut < INTERVALLE_ANALYSE:
            continue

        resultat = decider(scores, etat_courant)
        scores = []
        debut = maintenant

        if resultat == etat_courant:
            candidat = None
        elif resultat != candidat:
            candidat, depuis = resultat, maintenant
        elif maintenant - depuis >= STABILITE_NECESSAIRE:
            print(f"CHANGEMENT : {etat_courant} -> {resultat}", flush=True)
            etat_courant, candidat = resultat, None
            enregistrer_etat(etat_courant)


def main():
    enregistrer_etat("Inconnu")
    if "--lie-au-parent" in sys.argv:
        threading.Thread(target=surveiller_parent, daemon=True).start()

    detecteur, reconnaisseur = visages.charger_modeles()
    personnes = visages.charger_personnes()
    print("Personnes connues :", ", ".join(personnes) or "aucune", flush=True)

    try:
        while True:
            reponse = None
            try:
                reponse = visages.ouvrir_flux()
                analyser_flux(reponse, detecteur, reconnaisseur, personnes)
            except Exception as erreur:
                print("Caméra indisponible :", erreur, flush=True)
            finally:
                if reponse is not None:
                    reponse.close()
            # Caméra perdue : identité inconnue, puis nouvel essai.
            enregistrer_etat("Inconnu")
            signaler_camera("indisponible")
            time.sleep(DELAI_RECONNEXION)
    except KeyboardInterrupt:
        print("Arrêt de la reconnaissance.", flush=True)
    finally:
        enregistrer_etat("Inconnu")


if __name__ == "__main__":
    main()
