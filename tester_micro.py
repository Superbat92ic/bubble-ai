# -*- coding: utf-8 -*-
"""Mesure ta voix et règle la sensibilité de Bubble.  FERME BUBBLE AVANT."""

import json
import time

import numpy as np

import agent


def mesurer(duree):
    with agent.ouvrir_micro() as flux:
        flux.read(int(agent.FREQUENCE * 0.3))
        return np.array([
            agent.calculer_rms(flux.read(agent.TAILLE_BLOC)[0])
            for _ in range(int(duree / agent.DUREE_BLOC))
        ])


def calculer_seuil(silence, parole):
    bruit = float(np.percentile(silence, 95))
    voix = float(np.percentile(parole, 75))
    if voix < bruit * 3:
        return None
    # Entre le bruit et la voix, plutôt près du bruit pour bien entendre.
    return max(bruit * 2.0, min(float(np.sqrt(bruit * voix)), voix * 0.25), 0.0002)


def main():
    input("1) Reste SILENCIEUX. Appuie sur Entrée...")
    time.sleep(0.5)
    silence = mesurer(4)
    input("2) Appuie sur Entrée puis PARLE normalement 6 secondes, à ta place habituelle...")
    parole = mesurer(6)

    seuil = calculer_seuil(silence, parole)
    print(f"Bruit : {np.percentile(silence, 95):.5f}   Voix : {np.percentile(parole, 75):.5f}")
    if seuil is None:
        print("Ta voix se distingue mal du bruit : vérifie le micro choisi dans Windows,")
        print("monte son volume d'entrée ou rapproche-toi. Rien n'est enregistré.")
        return
    with open(agent.FICHIER_MICRO, "w", encoding="utf-8") as fichier:
        json.dump({"seuil": seuil}, fichier)
    print(f"Seuil enregistré : {seuil:.5f}. Relance Bubble.")


if __name__ == "__main__":
    main()
