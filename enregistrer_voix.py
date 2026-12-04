# -*- coding: utf-8 -*-
"""
Gestion des voix. FERME BUBBLE AVANT.

  python enregistrer_voix.py                 créer ou compléter un profil
  python enregistrer_voix.py --test          voir qui est reconnu et les scores
  python enregistrer_voix.py --liste
  python enregistrer_voix.py --supprimer "Marie"
"""

import os
import sys

import agent
import voix_personnes as vp

PHRASES = [
    "Salut Bubble, c'est moi, tu reconnais ma voix ?",
    "Aujourd'hui, je voudrais connaître la température de la chambre.",
    "Les petits poissons nagent tranquillement au fond du bocal.",
    "Allume la lampe quand la nuit commence à tomber, s'il te plaît.",
    "Raconte-moi une histoire drôle avec un robot et un pingouin.",
    "Je parle normalement, comme dans une conversation de tous les jours.",
]


def enregistrer():
    nom = input("Nom de la personne : ").strip()
    if not vp.nom_valide(nom):
        print("Nom refusé : lettres, chiffres, espaces, - ( ) ' uniquement.")
        return
    nom = vp.nom_existant(nom) or nom
    if input(f"{nom} est d'accord pour enregistrer sa voix ? (oui/non) ").strip().lower() != "oui":
        print("Annulé.")
        return
    vp.charger()
    seuil = agent.calibrer_micro()
    empreintes = []
    for numero, phrase in enumerate(PHRASES, 1):
        while True:
            input(f"\n{numero}/{len(PHRASES)} Appuie sur Entrée, puis lis après le bip :\n   {phrase}")
            audio = agent.enregistrer_phrase(seuil)
            vecteur = vp.empreinte(audio) if audio.size >= 2 * agent.FREQUENCE else None
            if vecteur is not None:
                empreintes.append(vecteur)
                break
            print("Prise trop courte, on recommence.")
    vp.sauvegarder(nom, empreintes)
    print(f"\nProfil '{nom}' enregistré. Relance Bubble.")


def tester():
    vp.charger()
    seuil = agent.calibrer_micro()
    print("Parle après le bip (Ctrl+C pour quitter).")
    while True:
        resultat, classement = vp.identifier(agent.enregistrer_phrase(seuil))
        detail = ", ".join(f"{nom} {score:.2f}" for score, nom in classement)
        print("->", resultat or "prise trop courte ou aucun profil", "|", detail)


def main():
    if "--liste" in sys.argv:
        for nom, base in vp.charger_profils().items():
            print(f"- {nom} : {len(base)} empreintes")
    elif "--supprimer" in sys.argv:
        position = sys.argv.index("--supprimer") + 1
        nom = sys.argv[position] if position < len(sys.argv) else ""
        if vp.nom_valide(nom) and os.path.isfile(vp.chemin(nom)):
            os.remove(vp.chemin(nom))
            print(f"{nom} supprimé.")
        else:
            print("Profil introuvable.")
    elif "--test" in sys.argv:
        tester()
    else:
        enregistrer()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nTerminé.")
    except Exception as erreur:
        print(f"Erreur : {type(erreur).__name__}: {erreur}")
