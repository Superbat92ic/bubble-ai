# -*- coding: utf-8 -*-
"""Reconnaît QUI parle. Seules des empreintes sont gardées, dans voix_connues/."""

import os
import re
import unicodedata

import numpy as np

DOSSIER = os.path.dirname(os.path.abspath(__file__))
MODELE = os.path.join(DOSSIER, "modeles_voix", "wespeaker_en_voxceleb_resnet34_LM.onnx")
PROFILS = os.path.join(DOSSIER, "voix_connues")
NOM_CREATEUR = "Gamtak (bapti)"

# Ressemblance minimale (0 à 1). Plus HAUT = plus strict.
# Ajuste avec : enregistrer_voix.py --test
SEUIL = 0.50
MARGE = 0.05          # écart minimal avec la 2e personne la plus ressemblante
DUREE_MINIMUM = 1.2   # secondes de son nécessaires pour juger

extracteur = None


def charger():
    """Charge le modèle. Lève une erreur s'il manque."""
    global extracteur
    if extracteur is None:
        import sherpa_onnx
        if not os.path.isfile(MODELE):
            raise FileNotFoundError(MODELE)
        config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=MODELE, num_threads=2, provider="cpu")
        if not config.validate():
            raise ValueError("Modèle de voix invalide")
        extracteur = sherpa_onnx.SpeakerEmbeddingExtractor(config)


def normaliser(vecteur):
    vecteur = np.asarray(vecteur, dtype=np.float32)
    return vecteur / (np.linalg.norm(vecteur) + 1e-12)


def empreinte(audio, frequence=16000):
    charger()
    flux = extracteur.create_stream()
    flux.accept_waveform(sample_rate=frequence, waveform=audio)
    flux.input_finished()
    if not extracteur.is_ready(flux):
        return None
    return normaliser(extracteur.compute(flux))


def nom_valide(nom):
    return (bool(re.fullmatch(r"[\w \-()']{1,40}", nom))
            and nom.lower() not in {"inconnu", "personne"})


def chemin(nom):
    return os.path.join(PROFILS, nom + ".npy")


def charger_profils():
    if not os.path.isdir(PROFILS):
        return {}
    return {
        fichier[:-4]: np.load(os.path.join(PROFILS, fichier))
        for fichier in sorted(os.listdir(PROFILS)) if fichier.endswith(".npy")
    }


def nom_existant(nom):
    """Retrouve un profil sans tenir compte des majuscules ni des accents."""
    def simple(t):
        return "".join(c for c in unicodedata.normalize("NFD", t.lower())
                       if unicodedata.category(c) != "Mn")
    return next((n for n in charger_profils() if simple(n) == simple(nom)), None)


def sauvegarder(nom, empreintes):
    os.makedirs(PROFILS, exist_ok=True)
    base = np.stack(empreintes)
    if os.path.isfile(chemin(nom)):
        base = np.concatenate([np.load(chemin(nom)), base])[-40:]
    np.save(chemin(nom), base)


def scores(vecteur, profils):
    """Liste (score, nom), du plus ressemblant au moins ressemblant."""
    return sorted(
        ((float(np.dot(vecteur, normaliser(base.mean(axis=0)))), nom)
         for nom, base in profils.items()),
        reverse=True)


def choisir(classement):
    if not classement or classement[0][0] < SEUIL:
        return "Inconnu"
    if len(classement) > 1 and classement[0][0] - classement[1][0] < MARGE:
        return "Inconnu"
    return classement[0][1]


def identifier(audio, frequence=16000):
    """Renvoie (résultat, classement). Résultat None = impossible de juger."""
    profils = charger_profils()
    if not profils or audio.size < DUREE_MINIMUM * frequence:
        return None, []
    vecteur = empreinte(audio, frequence)
    if vecteur is None:
        return None, []
    classement = scores(vecteur, profils)
    return choisir(classement), classement
