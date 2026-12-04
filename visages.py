# -*- coding: utf-8 -*-
"""Code commun à la reconnaissance et à l'enregistrement des visages."""

import json
import os
import sys

import cv2
import numpy as np
import requests



def adresse_camera():
    """Adresse choisie dans le menu de Bubble, sinon celle par défaut."""
    fichier = os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")), "Bubble", "extensions.json")
    try:
        with open(fichier, "r", encoding="utf-8") as f:
            return str(json.load(f)["camera_ip"])
    except (OSError, ValueError, KeyError, TypeError):
        return "192.168.1.57"


ESP32_URL = f"http://{adresse_camera()}/stream?mode=vga"

DOSSIER = os.path.dirname(os.path.abspath(__file__))
DETECTION_MODEL = os.path.join(DOSSIER, "models", "face_detection_yunet_2023mar.onnx")
RECOGNITION_MODEL = os.path.join(DOSSIER, "models", "face_recognition_sface_2021dec_int8.onnx")

# Ancienne base (toi) : conservée telle quelle, jamais modifiée.
ANCIENNE_BASE = os.path.join(DOSSIER, "face_database.npy")
NOM_ANCIENNE_BASE = "Gamtak (bapti)"
# Nouvelles personnes : un fichier par nom.
DOSSIER_VISAGES = os.path.join(DOSSIER, "visages")

NOMS_RESERVES = {"inconnu", "personne"}


def charger_modeles():
    if not hasattr(cv2, "FaceDetectorYN") or not hasattr(cv2, "FaceRecognizerSF"):
        print(f"ERREUR : OpenCV {cv2.__version__} ne convient pas.", flush=True)
        print(f"Python utilisé : {sys.executable}", flush=True)
        print("Utilise le Python de face_recognition_env.", flush=True)
        raise SystemExit(1)
    detecteur = cv2.FaceDetectorYN.create(DETECTION_MODEL, "", (320, 320), 0.5, 0.3, 5000)
    reconnaisseur = cv2.FaceRecognizerSF.create(RECOGNITION_MODEL, "")
    return detecteur, reconnaisseur


def charger_personnes():
    """Renvoie {nom: tableau des empreintes}."""
    personnes = {}
    if os.path.isfile(ANCIENNE_BASE):
        base = np.load(ANCIENNE_BASE)
        personnes[NOM_ANCIENNE_BASE] = base.reshape(len(base), -1)
    if os.path.isdir(DOSSIER_VISAGES):
        for fichier in sorted(os.listdir(DOSSIER_VISAGES)):
            if not fichier.lower().endswith(".npy"):
                continue
            nom = fichier[:-4]
            base = np.load(os.path.join(DOSSIER_VISAGES, fichier))
            base = base.reshape(len(base), -1)
            if nom in personnes:
                base = np.concatenate([personnes[nom], base])
            personnes[nom] = base
    return personnes


def plus_grand_visage(visages):
    """La personne la plus proche de la caméra."""
    return max(visages, key=lambda v: float(v[2]) * float(v[3]))


def calculer_empreinte(reconnaisseur, image, visage):
    aligne = reconnaisseur.alignCrop(image, visage)
    return reconnaisseur.feature(aligne).copy()


def meilleur_score(reconnaisseur, empreinte, base):
    return max(
        float(reconnaisseur.match(
            empreinte, ligne.reshape(1, -1), cv2.FaceRecognizerSF_FR_COSINE))
        for ligne in base
    )


def ouvrir_flux():
    reponse = requests.get(ESP32_URL, stream=True, timeout=(5, 10))
    reponse.raise_for_status()
    return reponse


def lire_images(reponse):
    tampon = b""
    for morceau in reponse.iter_content(chunk_size=4096):
        tampon += morceau
        debut = tampon.find(b"\xff\xd8")
        if debut == -1:
            tampon = tampon[-1:]
            continue
        fin = tampon.find(b"\xff\xd9", debut + 2)
        if fin == -1:
            continue
        jpeg = tampon[debut:fin + 2]
        tampon = tampon[fin + 2:]
        image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            yield image
