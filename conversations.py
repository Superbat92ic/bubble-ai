# -*- coding: utf-8 -*-
"""Les conversations et les IA spécialisées, enregistrées sur le PC.

  %APPDATA%\\Bubble\\conversations\\<id>.json   une conversation par fichier
  %APPDATA%\\Bubble\\ia_code.json               tes IA de l'onglet Code
"""

import json
import os
import re
import threading
import time
import uuid

FORMAT_ID = re.compile(r"^[0-9a-f]{32}$")
TYPES = ("chat", "code")

IA_DE_DEPART = (
    ("Développeur général",
     "Tu es un développeur expérimenté. Donne un code complet et qui fonctionne, "
     "puis explique brièvement les choix importants. Signale les risques et les cas limites.", 0.3),
    ("Expert Python",
     "Tu es spécialiste de Python 3.11 sous Windows. Écris un code clair et idiomatique. "
     "Les commandes de terminal sont pour PowerShell.", 0.3),
    ("ESP32 / Arduino",
     "Tu es spécialiste de l'ESP32 et d'Arduino (C++). Précise le câblage, les broches, "
     "les bibliothèques nécessaires et les précautions électriques.", 0.3),
    ("Web (HTML, CSS, JS)",
     "Tu es spécialiste du web : HTML, CSS et JavaScript sans framework sauf demande contraire. "
     "Pense au mobile et à la sécurité.", 0.3),
    ("Relecteur de code",
     "Tu relis le code fourni. Liste d'abord les bugs réels, du plus grave au moins grave, "
     "puis les failles de sécurité, puis les améliorations. Propose la correction. "
     "N'invente pas de problème.", 0.2),
)


def _ecrire(chemin, objet):
    temporaire = chemin + ".tmp"
    with open(temporaire, "w", encoding="utf-8") as fichier:
        json.dump(objet, fichier, ensure_ascii=False, indent=1)
    os.replace(temporaire, chemin)


def _lire(chemin):
    with open(chemin, encoding="utf-8-sig") as fichier:
        return json.load(fichier)


def titre_court(texte):
    texte = " ".join(str(texte).split()).strip(" \"'«»*#.:")
    if len(texte) > 48:
        texte = texte[:47].rsplit(" ", 1)[0] + "…"
    return texte or "Nouvelle conversation"


class Conversations:

    def __init__(self, dossier):
        self.dossier = os.path.join(dossier, "conversations")
        os.makedirs(self.dossier, exist_ok=True)
        self.verrou = threading.RLock()

    def _chemin(self, identifiant):
        # Refuse tout ce qui ressemblerait à un chemin de fichier.
        if not FORMAT_ID.match(str(identifiant)):
            raise ValueError("identifiant invalide")
        return os.path.join(self.dossier, identifiant + ".json")

    def creer(self, nature, ia=""):
        """Nouvelle conversation, écrite sur le disque au premier échange."""
        maintenant = time.time()
        return {"id": uuid.uuid4().hex, "titre": "Nouvelle conversation",
                "type": nature if nature in TYPES else "chat", "ia": ia,
                "modele": "", "creee": maintenant, "modifiee": maintenant,
                "messages": []}

    def lire(self, identifiant):
        with self.verrou:
            try:
                return _lire(self._chemin(identifiant))
            except (OSError, ValueError):
                return None

    def enregistrer(self, conversation):
        with self.verrou:
            _ecrire(self._chemin(conversation["id"]), conversation)

    def liste(self):
        """Résumés, la plus récente en premier."""
        resultat = []
        for nom in os.listdir(self.dossier):
            if not nom.endswith(".json"):
                continue
            c = self.lire(nom[:-5])
            if c and "messages" in c:
                resultat.append({k: c.get(k, "") for k in
                                 ("id", "titre", "type", "ia", "modele", "modifiee")})
        resultat.sort(key=lambda c: c["modifiee"] or 0, reverse=True)
        return resultat

    def ajouter_echange(self, identifiant_ou_objet, question, reponse, modele, pieces=(),
                        pieces_reponse=(), sources=()):
        with self.verrou:
            c = identifiant_ou_objet
            ancien = self.lire(c["id"])
            if ancien:                      # un renommage a pu arriver entre-temps
                c["titre"] = ancien["titre"]
            maintenant = time.time()
            c["messages"] += [
                # "pieces" : les futurs documents joints (voir documents.py).
                {"role": "user", "texte": question, "date": maintenant,
                 "pieces": list(pieces)},
                {"role": "assistant", "texte": reponse, "date": maintenant,
                 "modele": modele, "pieces": list(pieces_reponse),
                 "sources": list(sources)}]
            c["modifiee"] = maintenant
            self.enregistrer(c)

    def renommer(self, identifiant, titre):
        with self.verrou:
            c = self.lire(identifiant)
            if not c or not str(titre).strip():
                return False
            c["titre"] = titre_court(titre)
            self.enregistrer(c)
            return True

    def supprimer(self, identifiant):
        with self.verrou:
            try:
                os.remove(self._chemin(identifiant))
                return True
            except (OSError, ValueError):
                return False


class IaSpecialisees:

    def __init__(self, dossier):
        self.chemin = os.path.join(dossier, "ia_code.json")
        self.verrou = threading.RLock()
        try:
            self.liste = [i for i in _lire(self.chemin)
                          if {"id", "nom", "instructions"} <= set(i)]
        except FileNotFoundError:
            self.liste = [
                {"id": uuid.uuid4().hex, "nom": nom, "instructions": texte,
                 "modele": "", "temperature": temperature, "longueur": 1500}
                for nom, texte, temperature in IA_DE_DEPART]
            _ecrire(self.chemin, self.liste)
        except (OSError, ValueError, TypeError):
            # Fichier abîmé : on le met de côté au lieu de l'écraser.
            os.replace(self.chemin, self.chemin + ".abime")
            self.liste = []

    def trouver(self, identifiant):
        with self.verrou:
            return next((i for i in self.liste if i["id"] == identifiant), None)

    def enregistrer(self, donnees):
        """Crée ou modifie une IA. Renvoie l'IA, ou lève ValueError."""
        nom = " ".join(str(donnees.get("nom", "")).split())[:40]
        instructions = str(donnees.get("instructions", "")).strip()
        if not nom or not instructions:
            raise ValueError("Il faut un nom et des instructions.")
        if len(instructions) > 6000:
            raise ValueError("Instructions trop longues (6000 caractères maximum).")
        ia = {
            "nom": nom, "instructions": instructions,
            "modele": str(donnees.get("modele", ""))[:300],
            "temperature": min(1.5, max(0.0, float(donnees.get("temperature", 0.3)))),
            "longueur": min(4000, max(200, int(donnees.get("longueur", 1500))))}
        with self.verrou:
            ancienne = self.trouver(donnees.get("id"))
            if ancienne:
                ancienne.update(ia)
                ia = ancienne
            else:
                if len(self.liste) >= 50:
                    raise ValueError("50 IA maximum.")
                ia["id"] = uuid.uuid4().hex
                self.liste.append(ia)
            _ecrire(self.chemin, self.liste)
        return ia

    def supprimer(self, identifiant):
        with self.verrou:
            reste = [i for i in self.liste if i["id"] != identifiant]
            if len(reste) == len(self.liste):
                return False
            self.liste = reste
            _ecrire(self.chemin, self.liste)
            return True
