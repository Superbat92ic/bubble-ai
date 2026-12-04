# -*- coding: utf-8 -*-
"""Fait écouter toutes les voix.  Usage : python tester_voix.py"""

import os
import tempfile
import winsound

import agent

fichier = os.path.join(tempfile.gettempdir(), "bubble_test_voix.wav")

for nom, (modele, _) in agent.VOIX_DISPONIBLES.items():
    print("Voix :", nom, flush=True)
    phrase = f"Salut, ici Bubble avec la voix {nom}. Mes circuits sont prêts."
    try:
        if modele is None:
            agent.voix_active = nom
            agent.lire_a_voix_haute(phrase)
        else:
            agent.synthetiser_piper(phrase, nom, fichier)
            winsound.PlaySound(fichier, winsound.SND_FILENAME)
    except Exception as erreur:
        print("   indisponible :", erreur)
