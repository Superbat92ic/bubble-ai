# -*- coding: utf-8 -*-
"""Mémoire de Bubble : la conversation récente et ce qu'on lui demande de retenir.

Tout reste sur le PC, dans memoire.json (texte lisible).
"""

import json
import os
import re
import threading
import time
import unicodedata

# Qwen n'a qu'un contexte limité (4096) : la mémoire doit rester compacte.
ECHANGES_MAXIMUM = 12
CARACTERES_MAXIMUM = 5000          # au-delà, les plus anciens échanges partent
ECHANGES_APRES_COUPE = 8
CARACTERES_APRES_COUPE = 3500
LONGUEUR_MESSAGE = 600
SOUVENIRS_CARACTERES = 1500
LONGUEUR_SOUVENIR = 200

DEMANDE_RETENIR = re.compile(
    r"^\W*(?:(?:salut|hey|ok|dis|alors)\b\W*)?(?:bubble\b\W*)?"
    r"(?:(?:est[- ]ce que )?(?:tu peux|peux[- ]tu) (?:retenir|m[ée]moriser|noter)"
    r"|retiens|souviens[- ]toi|rappelle[- ]toi|m[ée]morise|note)"
    r"(?:\W+bien)?(?:\s+que\s+|\s+qu['’]\s*|\s*:\s*)(.+)$",
    re.IGNORECASE | re.DOTALL)

LISTER = {
    "qu est ce que tu as retenu", "qu as tu retenu", "qu est ce que tu sais sur moi",
    "que sais tu sur moi", "qu as tu en memoire", "qu est ce que tu as en memoire",
    "quels sont tes souvenirs", "dis moi tes souvenirs", "liste tes souvenirs",
    "tes souvenirs"
}
NOUVELLE_CONVERSATION = {
    "oublie la conversation", "oublie notre conversation", "nouvelle conversation",
    "efface la conversation", "on repart a zero"
}
OUBLIER_DERNIER = {"oublie le dernier souvenir", "efface le dernier souvenir"}
TOUT_EFFACER = {"efface toute ta memoire"}


def simplifier(texte):
    texte = unicodedata.normalize("NFD", str(texte).lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    mots = "".join(c if c.isalnum() else " " for c in texte).split()
    while mots and mots[0] in ("bubble", "salut", "hey", "ok"):
        mots.pop(0)
    return " ".join(mots)


class Memoire:

    def __init__(self, chemin):
        self.chemin = chemin
        self.verrou = threading.RLock()
        self.souvenirs = []
        self.echanges = []
        try:
            with open(chemin, "r", encoding="utf-8-sig") as fichier:
                donnees = json.load(fichier)
            self.souvenirs = [s for s in donnees["souvenirs"]
                              if {"texte", "auteur", "date"} <= set(s)]
            self.echanges = [e for e in donnees["echanges"]
                             if {"qui", "question", "reponse"} <= set(e)]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            # Fichier abîmé : on le met de côté au lieu de l'écraser.
            try:
                os.replace(chemin, chemin + ".abime")
            except OSError:
                pass

    def enregistrer(self):
        with self.verrou:
            temporaire = self.chemin + ".tmp"
            try:
                with open(temporaire, "w", encoding="utf-8") as fichier:
                    json.dump({"souvenirs": self.souvenirs, "echanges": self.echanges},
                              fichier, ensure_ascii=False, indent=1)
                os.replace(temporaire, self.chemin)
                return True
            except OSError:
                return False

    # ------------------------------------------------ conversation

    def ajouter_echange(self, question, reponse, qui="Inconnu"):
        with self.verrou:
            self.echanges.append({
                "qui": qui,
                "question": question[:LONGUEUR_MESSAGE],
                "reponse": reponse[:LONGUEUR_MESSAGE]
            })

            def taille():
                return sum(len(e["question"]) + len(e["reponse"]) for e in self.echanges)

            # On coupe d'un coup plusieurs échanges : LM Studio peut alors
            # réutiliser le début inchangé pendant les questions suivantes.
            if len(self.echanges) > ECHANGES_MAXIMUM or taille() > CARACTERES_MAXIMUM:
                while (len(self.echanges) > ECHANGES_APRES_COUPE
                       or taille() > CARACTERES_APRES_COUPE):
                    self.echanges.pop(0)
            self.enregistrer()

    def historique(self):
        """Liste de (message de la personne, réponse de Bubble)."""
        with self.verrou:
            return [
                (e["question"] if e["qui"] == "Inconnu"
                 else f"({e['qui']}) {e['question']}", e["reponse"])
                for e in self.echanges
            ]

    def derniere_question(self):
        with self.verrou:
            return self.echanges[-1]["question"] if self.echanges else ""

    # ------------------------------------------------ souvenirs

    def texte_souvenirs(self):
        with self.verrou:
            return "\n".join(
                f"- {s['date']}, dit par {s['auteur']} : « {s['texte']} »"
                for s in self.souvenirs)

    def retenir(self, texte, auteur):
        texte = " ".join(texte.split()).strip(" .!")
        if not texte:
            return "Je n'ai pas compris ce que je dois retenir."
        if len(texte) > LONGUEUR_SOUVENIR:
            return "C'est trop long pour un seul souvenir. Dis-le en plus court."
        qui = "une personne non identifiée" if auteur in (None, "Inconnu") else auteur
        with self.verrou:
            total = sum(len(s["texte"]) for s in self.souvenirs)
            if total + len(texte) > SOUVENIRS_CARACTERES:
                return ("Ma mémoire est pleine. Dis : oublie le dernier souvenir, "
                        "ou modifie le fichier memoire point json.")
            self.souvenirs.append(
                {"texte": texte, "auteur": qui, "date": time.strftime("%d/%m/%Y")})
            if not self.enregistrer():
                return "Je le retiens pour l'instant, mais je n'ai pas pu l'enregistrer."
        return f"C'est noté, je m'en souviendrai : {texte}."

    def commande(self, texte, auteur=None):
        """Réponse à dire si c'est un ordre de mémoire, sinon None."""
        demande = DEMANDE_RETENIR.match(texte.strip())
        if demande:
            return self.retenir(demande.group(1), auteur)
        phrase = simplifier(texte)
        with self.verrou:
            if phrase in LISTER:
                if not self.souvenirs:
                    return "Tu ne m'as encore rien demandé de retenir."
                return "Voici ce que j'ai retenu : " + " ; ".join(
                    f"{s['auteur']} m'a dit « {s['texte']} »" for s in self.souvenirs) + "."
            if phrase in NOUVELLE_CONVERSATION:
                self.echanges.clear()
                self.enregistrer()
                return "D'accord, on repart de zéro. Je garde seulement mes souvenirs."
            if phrase in OUBLIER_DERNIER:
                if not self.souvenirs:
                    return "Je n'ai aucun souvenir à effacer."
                oublie = self.souvenirs.pop()
                # Il pourrait encore figurer dans la conversation récente.
                self.echanges.clear()
                self.enregistrer()
                return f"J'ai oublié : {oublie['texte']}."
            if phrase in TOUT_EFFACER:
                self.souvenirs.clear()
                self.echanges.clear()
                self.enregistrer()
                return "J'ai effacé toute ma mémoire."
        return None
