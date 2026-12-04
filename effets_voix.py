# -*- coding: utf-8 -*-
"""Effets pour la voix de Bubble. Modifie STYLES pour créer ta propre voix."""

import wave
import numpy as np

# hauteur : 1.0 normal, >1 aigu, <1 grave
# anneau  : fréquence (Hz) de la modulation "robot"
# dosage  : force de cette modulation (0 à 1)
# echo_ms / echo : résonance métallique (délai court) et sa force
STYLES = {
    "normal":     {"hauteur": 1.00, "anneau": 0,  "dosage": 0.00, "echo_ms": 0,  "echo": 0.00},
    "robot":      {"hauteur": 1.00, "anneau": 55, "dosage": 0.55, "echo_ms": 7,  "echo": 0.40},
    "droide":     {"hauteur": 1.30, "anneau": 90, "dosage": 0.30, "echo_ms": 4,  "echo": 0.35},
    "ordinateur": {"hauteur": 0.96, "anneau": 30, "dosage": 0.12, "echo_ms": 14, "echo": 0.25},
    "kawaii":     {"hauteur": 1.28, "anneau": 0,  "dosage": 0.00, "echo_ms": 0,  "echo": 0.00},
    "mega_robot": {"hauteur": 0.80, "anneau": 45, "dosage": 0.60, "echo_ms": 10, "echo": 0.45},
}


def appliquer_effet(fichier_wav, style):
    """Modifie un WAV mono 16 bits sur place."""
    reglage = STYLES[style]
    if reglage["hauteur"] == 1.0 and not reglage["anneau"] and not reglage["echo"]:
        return

    with wave.open(fichier_wav, "rb") as f:
        frequence = f.getframerate()
        son = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16)
    if not son.size:
        return
    son = son.astype(np.float32) / 32768.0
    pic_origine = float(np.max(np.abs(son)))

    # La hauteur change en lisant le fichier plus ou moins vite.
    frequence = int(frequence * reglage["hauteur"])

    if reglage["anneau"]:
        temps = np.arange(son.size) / frequence
        porteuse = np.sin(2 * np.pi * reglage["anneau"] * temps)
        son = son * (1 - reglage["dosage"] + reglage["dosage"] * porteuse)

    delai = int(frequence * reglage["echo_ms"] / 1000)
    if 0 < delai < son.size:
        copie = son.copy()
        copie[delai:] += reglage["echo"] * son[:-delai]
        son = copie

    pic = float(np.max(np.abs(son)))
    if pic > 0:
        son = son * (pic_origine / pic)

    with wave.open(fichier_wav, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(frequence)
        f.writeframes((np.clip(son, -1, 1) * 32767).astype(np.int16).tobytes())
