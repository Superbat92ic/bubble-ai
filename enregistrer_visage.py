# -*- coding: utf-8 -*-
"""
Enregistre un visage automatiquement depuis la caméra ESP32.
FERME BUBBLE AVANT (la caméra n'accepte souvent qu'une connexion).

  python enregistrer_visage.py               enregistrer quelqu'un
  python enregistrer_visage.py --liste       voir les personnes connues
  python enregistrer_visage.py --supprimer "Marie"
"""

import os
import re
import sys
import time

import cv2
import numpy as np

import visages

NOMBRE_PHOTOS = 20
INTERVALLE = 0.6        # secondes entre deux captures
TAILLE_MINIMUM = 80     # largeur minimale du visage en pixels
CONFIANCE_MINIMUM = 0.85
DUREE_MAXIMUM = 120

CONSIGNES = [
    "Regarde la caméra bien en face.",
    "Tourne légèrement la tête à gauche.",
    "Tourne légèrement la tête à droite.",
    "Lève et baisse un peu le menton.",
    "Souris ou change d'expression.",
]


def nom_valide(nom):
    return (
        bool(re.fullmatch(r"[\w \-()']{1,40}", nom))
        and nom.lower() not in visages.NOMS_RESERVES
    )


def chemin(nom):
    return os.path.join(visages.DOSSIER_VISAGES, nom + ".npy")


def lister():
    for nom, base in visages.charger_personnes().items():
        print(f"- {nom} : {len(base)} empreintes")


def supprimer(nom):
    if nom_valide(nom) and os.path.isfile(chemin(nom)):
        os.remove(chemin(nom))
        print(f"{nom} supprimé.")
    else:
        print("Aucun fichier à ce nom dans le dossier 'visages'.")


def capturer():
    detecteur, reconnaisseur = visages.charger_modeles()
    reponse = visages.ouvrir_flux()
    empreintes = []
    debut = time.monotonic()
    derniere = 0.0
    consigne = -1
    apercu = True
    try:
        for image in visages.lire_images(reponse):
            hauteur, largeur = image.shape[:2]
            detecteur.setInputSize((largeur, hauteur))
            _, trouves = detecteur.detect(image)
            nombre = 0 if trouves is None else len(trouves)

            etape = len(empreintes) * len(CONSIGNES) // NOMBRE_PHOTOS
            if etape != consigne:
                consigne = etape
                print(">>", CONSIGNES[etape], flush=True)
                derniere = time.monotonic() + 1.0   # temps de bouger

            # Une seule personne visible, pour ne pas mélanger les visages.
            if (nombre == 1 and time.monotonic() - derniere >= INTERVALLE
                    and trouves[0][2] >= TAILLE_MINIMUM
                    and trouves[0][-1] >= CONFIANCE_MINIMUM):
                empreintes.append(
                    visages.calculer_empreinte(reconnaisseur, image, trouves[0]).reshape(-1))
                derniere = time.monotonic()
                print(f"   capture {len(empreintes)}/{NOMBRE_PHOTOS}", flush=True)

            if apercu:
                try:
                    vue = image.copy()
                    for v in ([] if trouves is None else trouves):
                        x, y, l, h = (int(a) for a in v[:4])
                        cv2.rectangle(vue, (x, y), (x + l, y + h), (0, 255, 0), 2)
                    cv2.imshow("Enregistrement (Q pour annuler)", vue)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        return []
                except cv2.error:
                    apercu = False

            if len(empreintes) >= NOMBRE_PHOTOS:
                break
            if time.monotonic() - debut > DUREE_MAXIMUM:
                print("Temps écoulé. Vérifie la lumière et la distance.")
                break
    finally:
        reponse.close()
        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass
    return empreintes


def main():
    if "--liste" in sys.argv:
        return lister()
    if "--supprimer" in sys.argv:
        position = sys.argv.index("--supprimer") + 1
        return supprimer(sys.argv[position] if position < len(sys.argv) else "")

    nom = input("Nom de la personne : ").strip()
    if not nom_valide(nom):
        print("Nom refusé : lettres, chiffres, espaces, - ( ) ' uniquement.")
        return
    # Réutilise l'orthographe existante (Windows ignore les majuscules).
    for existant in visages.charger_personnes():
        if existant.lower() == nom.lower():
            nom = existant
    if input(f"{nom} est d'accord pour enregistrer son visage ? (oui/non) ").strip().lower() != "oui":
        print("Annulé.")
        return

    print("Une seule personne devant la caméra.")
    empreintes = capturer()
    if len(empreintes) < 10:
        print(f"Seulement {len(empreintes)} captures : rien n'est enregistré.")
        return

    os.makedirs(visages.DOSSIER_VISAGES, exist_ok=True)
    nouvelles = np.stack(empreintes)
    if os.path.isfile(chemin(nom)):
        nouvelles = np.concatenate([np.load(chemin(nom)), nouvelles])[-100:]
    np.save(chemin(nom), nouvelles)
    print(f"{nom} enregistré. Seules des empreintes sont gardées, aucune photo.")
    print("Relance Bubble pour la prise en compte.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAnnulé.")
    except Exception as erreur:
        print(f"Erreur : {type(erreur).__name__}: {erreur}")
