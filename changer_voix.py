# -*- coding: utf-8 -*-
"""Change la voix au clavier, même pendant que Bubble tourne."""

import agent

noms = list(agent.VOIX_DISPONIBLES)
for numero, nom in enumerate(noms, 1):
    print(f"{numero}. {nom}")

reponse = input("Numéro de la voix : ").strip()
if reponse.isdecimal() and 1 <= int(reponse) <= len(noms):
    nom = noms[int(reponse) - 1]
    print(agent.choisir_voix(nom))
else:
    print("Numéro non valide.")
