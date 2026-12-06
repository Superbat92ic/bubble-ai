# -*- coding: utf-8 -*-
"""Serveur de la page de Bubble (PC et Wi-Fi) : discussion écrite et vocale.

Le micro et le haut-parleur sont ceux de l'appareil qui ouvre la page.
La logique de Bubble vient de agent.py (le même que sur Windows).
"""

import base64
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import types
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

DOSSIER_APP = os.path.dirname(os.path.abspath(__file__))
DOSSIER_WEB = os.path.join(DOSSIER_APP, "web")
DONNEES = os.environ.get("BUBBLE_DONNEES", DOSSIER_APP)
INTERNE = os.environ.get("BUBBLE_INTERNE", os.environ.get("APPDATA", DOSSIER_APP))

# À régler AVANT d'importer agent, visages et voix_personnes.
os.environ["BUBBLE_DONNEES"] = DONNEES
os.environ["APPDATA"] = INTERNE
os.environ.setdefault("HF_HOME", os.path.join(INTERNE, "huggingface"))
# Pas de carte son dans l'app : agent.py n'en a pas besoin ici.
sys.modules.setdefault("sounddevice", types.ModuleType("sounddevice"))

import numpy as np
from openai import OpenAI

import agent
import discussion
import documents
import generation_image
import modeles_llm
import musique
import outils_locaux
import recherche_web
from conversations import Conversations, IaSpecialisees, titre_court
from memoire import NOUVELLE_CONVERSATION, simplifier

TAILLE_AUDIO_MAXIMUM = 31 * agent.FREQUENCE * 2    # 31 s en 16 bits
TAILLE_TEXTE_MAXIMUM = 20000      # on peut coller du code
ACCES = {}                        # rempli par bubble_reseau : adresses, identifiant, mot de passe
ARRET = [None]                    # fonction qui arrête Bubble (bouton « Arrêter » de la page)
FICHIER_LOG = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Bubble", "bubble.log")
TAILLE_LECTURE_MAXIMUM = 1500     # au-delà, la réponse n'est pas lue à voix haute


etats = {"parole": "chargement", "voix": "chargement"}
modele_asr = None
verrou_conversation = threading.Lock()
conversations = None
ias = None
pieces = None
transcriptions = {}       # jeton -> voix reconnue pour un message dit au micro


def preparer_donnees():
    global conversations, ias, pieces
    conversations = Conversations(agent.DOSSIER_CONFIG_BUBBLE)
    pieces = documents.Pieces(agent.DOSSIER_CONFIG_BUBBLE)
    utilises = set()
    for resume in conversations.liste():
        c = conversations.lire(resume["id"]) or {}
        for m in c.get("messages", []):
            utilises.update(p.get("id") for p in m.get("pieces") or [])
    pieces.nettoyer(utilises)
    ias = IaSpecialisees(agent.DOSSIER_CONFIG_BUBBLE)


# ---------------------------------------------------------------- adaptation

def configurer_agent():
    journal_fichier = agent.journaliser

    def journaliser(message):
        journal_fichier(message)
        print(message, flush=True)       # affiché dans la fenêtre noire

    agent.journaliser = journaliser
    agent.DOSSIER_VOIX = os.path.join(DONNEES, "voix")
    agent.ETAT_VISAGE = os.path.join(DONNEES, "etat_visage.txt")
    agent.ETAT_CAMERA = os.path.join(DONNEES, "etat_camera.txt")
    agent.PYTHON_RECONNAISSANCE = sys.executable
    # La voix « claude » (Windows) n'est lue que par l'assistant vocal du PC.
    agent.VOIX_DISPONIBLES.pop("claude", None)
    agent.client = OpenAI(base_url=agent.URL_LM_STUDIO, api_key="lm-studio",
                          timeout=900.0, max_retries=0)
    preparer_donnees()


def charger_parole():
    global modele_asr
    try:
        agent.journaliser("Chargement de Parakeet (long au premier démarrage : téléchargement)")
        modele_asr = agent.chronometrer("Parakeet", agent.charger_parakeet)
        etats["parole"] = "disponible"
    except Exception as erreur:
        etats["parole"] = "indisponible"
        agent.journaliser(f"Parakeet indisponible : {type(erreur).__name__}: {erreur}")


def charger_voix():
    agent.charger_voix_choisie()
    modele = agent.VOIX_DISPONIBLES[agent.voix_active][0]
    etats["voix"] = "disponible" if modele in agent.modeles_piper else "indisponible"
    agent.charger_reconnaissance_voix()


# ---------------------------------------------------------------- conversation

def synthetiser(texte):
    """WAV en base64, ou None si la voix ne marche pas."""
    texte = agent.nettoyer_texte_pour_voix(texte)
    if not texte:
        return None
    agent.synchroniser_voix()
    try:
        with tempfile.TemporaryDirectory() as dossier:
            chemin = os.path.join(dossier, "reponse.wav")
            agent.synthetiser_piper(texte, agent.voix_active, chemin)
            with open(chemin, "rb") as fichier:
                contenu = fichier.read()
        etats["voix"] = "disponible"
        return base64.b64encode(contenu).decode("ascii")
    except Exception as erreur:
        etats["voix"] = "indisponible"
        agent.journaliser(f"Erreur Piper : {type(erreur).__name__}: {erreur}")
        return None


def reponse_directe(texte, voix_reconnue):
    """Ordres traités sans modèle (mémoire, voix, lampe), sinon None."""
    reponse = agent.memoire.commande(texte, voix_reconnue or "Inconnu")
    if reponse is not None:
        return reponse
    if agent.demande_menu_voix(texte):
        return "Choisis ma voix dans le menu de la page."
    reponse = agent.detecter_commande_voix(texte)
    if reponse is not None:
        return reponse
    if agent.demande_nouveau_profil(texte):
        return "Pour enregistrer une nouvelle voix, utilise enregistrer_voix.py sur le PC."
    return agent.detecter_commande_lampe(texte)


def avec_attente(fonction, envoyer, message):
    """Lance une opération longue en tenant la page informée chaque seconde."""
    resultat = []

    def executer():
        try:
            resultat.append((True, fonction()))
        except Exception as erreur:
            resultat.append((False, erreur))

    tache = threading.Thread(target=executer, daemon=True)
    tache.start()
    debut = time.monotonic()
    tache.join(0.7)
    while tache.is_alive():
        envoyer({"t": "etat", "texte": f"{message} {time.monotonic() - debut:.0f} s"})
        tache.join(1)
    reussi, valeur = resultat[0]
    if not reussi:
        raise valeur
    return valeur


def dessiner(sujet, identifiant, modele, envoyer):
    """Génère une image. Renvoie (texte de la réponse, pièce jointe de la réponse)."""
    if not sujet:
        raise RuntimeError("Dis-moi ce que je dois dessiner. Exemple : génère une image d'un chat roux.")
    ok, explication = generation_image.disponible()
    if not ok:
        raise RuntimeError(explication)
    envoyer({"t": "etat", "texte": "Je prépare le dessin..."})
    prompt = discussion.prompt_image(identifiant, modele, sujet)
    debut = time.monotonic()

    def avancer(etape, total):
        if total:
            envoyer({"t": "etat", "texte": f"Dessin en cours : étape {etape}/{total}"
                     f" ({time.monotonic() - debut:.0f} s)"})
        else:
            envoyer({"t": "etat", "texte": "Un autre dessin est en cours, j'attends..."})

    envoyer({"t": "etat", "texte": "Dessin en cours..."})

    def liberer():
        # Le modèle de discussion occupe plusieurs Go : on le décharge le temps du dessin.
        # (Il se recharge tout seul au prochain message.)
        envoyer({"t": "etat", "texte": "Je libère de la mémoire pour dessiner..."})
        executable = agent.trouver_commande_lms()
        for m in modeles_llm.lister():
            for identifiant_charge, _ in m["instances"]:
                agent.executer_lms(executable, "unload", identifiant_charge, timeout=60)

    chemin = generation_image.generer_avec_secours(
        prompt, avancer, liberer, agent.journaliser, avant=True)
    try:
        with open(chemin, "rb") as fichier:
            piece = pieces.ajouter("image-bubble.png", fichier.read())
    finally:
        try:
            os.remove(chemin)
        except OSError:
            pass
    return (f"Voilà l'image. Prompt utilisé : *{prompt}*", piece)


def resumer_si_long(identifiant_conversation, identifiant, modele):
    """Quand la conversation devient longue, les anciens échanges sont résumés (mémoire plus riche)."""
    conversation = conversations.lire(identifiant_conversation)
    if not conversation:
        return
    paires = discussion.echanges(conversation["messages"])
    deja = int(conversation.get("resume_n") or 0)
    visee = len(paires) - 6                      # on garde les 6 derniers échanges tels quels
    if visee - deja < 6:
        return
    nouveau = discussion.resumer(identifiant, modele, conversation.get("resume", ""), paires[deja:visee])
    if nouveau:
        with conversations.verrou:
            frais = conversations.lire(identifiant_conversation)
            if frais:
                frais["resume"], frais["resume_n"] = nouveau, visee
                conversations.enregistrer(frais)


def discuter(demande, envoyer, avec_son, distant=False):
    """Traite un message écrit ou dit. envoyer(évènement) répond au fur et à mesure."""
    texte = str(demande.get("texte", "")).strip()
    jeton = str(demande.get("jeton") or "")
    oral = jeton in transcriptions
    voix_reconnue = transcriptions.pop(jeton, None)

    conversation = None
    if demande.get("conversation"):
        conversation = conversations.lire(demande["conversation"])
        if conversation is None:
            raise RuntimeError("Cette conversation n'existe plus.")
    if conversation is None:
        conversation = conversations.creer(demande.get("type"), str(demande.get("ia") or ""))
    code = conversation["type"] == "code"
    ia = None
    if code:
        ia = ias.trouver(conversation["ia"])
        if ia is None:
            raise RuntimeError("L'IA de cette conversation a été supprimée. "
                               "Crée une nouvelle conversation Code.")
    nouvelle = not conversation["messages"]
    jointes = []
    for identifiant_piece in [str(i) for i in (demande.get("pieces") or [])][:documents.PIECES_MAXIMUM]:
        piece = pieces.lire(identifiant_piece)
        if piece is None:
            raise RuntimeError("Un fichier joint n'est plus disponible. Joins-le de nouveau.")
        jointes.append(piece)
    docs = [p for p in jointes if p["type"] == "texte"]
    images = [(p["mime"], p["base64"]) for p in jointes if p["type"] == "image"]
    if not docs:
        # Question de suivi : on garde le dernier fichier texte de la conversation.
        for ancien in reversed(conversation["messages"]):
            if ancien["role"] == "user" and ancien.get("pieces"):
                docs = [p for p in (pieces.lire(x["id"], False) for x in ancien["pieces"])
                        if p and p["type"] == "texte"]
                break
    infos_pieces = [{"id": p["id"], "nom": p["nom"], "type": p["type"]} for p in jointes]
    infos = {}
    identite = voix_reconnue or "Inconnu"

    if not code and simplifier(texte) in NOUVELLE_CONVERSATION:
        return envoyer({"t": "nouvelle"})

    envoyer({"t": "debut", "conversation": conversation["id"]})
    # Un long texte collé n'est jamais pris pour un ordre.
    sujet = None if code or jointes else generation_image.detecter_demande(texte)
    # Depuis un autre appareil (téléphone...), la musique est jouée par cet appareil, pas par le PC.
    musique.contexte.client = bool(distant)
    musique.contexte.lecture = None

    def generateur_playlist(consigne):
        """Demande une liste de morceaux au modèle (utilisé par « crée-moi une playlist... »)."""
        envoyer({"t": "etat", "texte": "Je compose ta playlist..."})
        ident, ctx, mod = avec_attente(lambda: modeles_llm.assurer_charge(str(demande.get("modele") or "")),
                                       envoyer, "Chargement du modèle...")
        morceaux = []
        discussion.generer(ident, ctx, mod, "Tu es un expert en musique. Tu réponds exactement dans le format demandé.",
                           [], consigne, 0.7, 600, morceaux.append)
        return "".join(morceaux)
    musique.contexte.generer = generateur_playlist
    local = None if code or jointes or sujet is not None else outils_locaux.traiter(texte)
    lecture_page, musique.contexte.lecture = musique.contexte.lecture, None
    web = None if local or jointes or sujet is not None else recherche_web.detecter(texte)
    if web is not None:
        if not web["requete"] and web["mode"] in ("web", "wikipedia", "wikivoyage", "wiktionnaire", "wikidata"):
            raise RuntimeError("Dis-moi quoi chercher, par exemple : /web la tour Eiffel")
        envoyer({"t": "etat", "texte": "Recherche sur Internet..."})
        web = recherche_web.Recherche(web, 3500).demarrer()
    sources, note_web = [], ""
    reponse = local["reponse"] if local and local.get("reponse") else None
    if local and local.get("sources"):
        sources = local["sources"]
    if reponse is None and web is None and not jointes and sujet is None and not (local and local.get("ajout")):
        if recherche_web.demande_sources(texte):
            for ancien in reversed(conversation["messages"]):
                if ancien["role"] == "assistant" and ancien.get("sources"):
                    sources = ancien["sources"]
                    reponse = "Pour ma dernière réponse, je m'appuyais sur :\n" + "\n".join(
                        f"- {x['titre']} ({x['site']})" for x in sources)
                    break
        if reponse is None and not code and len(texte) <= 250:
            reponse = reponse_directe(texte, voix_reconnue)
    pieces_reponse = []
    identifiant = modele = None
    nom_modele = ""
    coupee = False

    if reponse is not None:
        envoyer({"t": "morceau", "texte": reponse})
    else:
        choix = str(demande.get("modele") or "")
        identifiant, contexte, modele = avec_attente(
            lambda: modeles_llm.assurer_charge(choix), envoyer,
            "Chargement du modèle...")
        nom_modele = modele["nom"]
        if images and not modele.get("vision"):
            voyants = [m["nom"] for m in modeles_llm.lister() if m["vision"] and not m["trop_lourd"]]
            raise RuntimeError(
                f"{nom_modele} ne sait pas lire les images. "
                + ("Choisis plutôt : " + ", ".join(voyants) + "." if voyants else
                   "Aucun modèle avec vision n'est téléchargé (essaie Qwen3-VL ou Gemma 3)."))
        conversation["modele"] = modele["cle"]
        if sujet is not None:
            reponse, piece_image = dessiner(sujet, identifiant, modele, envoyer)
            nom_modele = "Z-Image Turbo" if generation_image.DERNIER_MOTEUR[0] == "zimage" else "Stable Diffusion 1.5"
            pieces_reponse = [piece_image]
        else:
            envoyer({"t": "etat", "texte": f"{nom_modele} réfléchit..."})
            toutes_paires = discussion.echanges(conversation["messages"])
            deja_resume = min(int(conversation.get("resume_n") or 0), len(toutes_paires))
            paires = toutes_paires[deja_resume:]
            if code:
                systeme = ia["instructions"] + (
                    "\n\nRéponds en français sauf demande contraire. Mets tout code dans un "
                    "bloc Markdown ``` avec le nom du langage.")
                envoye_au_modele = texte
                temperature, longueur = ia["temperature"], ia["longueur"]
            else:
                precedente = toutes_paires[-1][0] if toutes_paires else ""
                systeme = discussion.systeme_chat(oral)
                envoye_au_modele = discussion.demande_chat(texte, identite, voix_reconnue, precedente)
                temperature = 0.65
                longueur = discussion.LONGUEUR_ORALE if oral else discussion.LONGUEUR_ECRITE
            if conversation.get("resume"):
                systeme += ("\n\nRésumé du début de cette conversation (informations déjà échangées) : "
                            + str(conversation["resume"])[:1500])
            if local and local.get("ajout"):
                envoye_au_modele += local["ajout"]
            if web is not None:
                resultat = web.attendre()
                envoye_au_modele += recherche_web.bloc_prompt(resultat)
                sources, note_web = resultat["sources"], resultat["note"]
            morceaux = []

            def suite(morceau):
                morceaux.append(morceau)
                envoyer({"t": "morceau", "texte": morceau})

            try:
                reponse, coupee = discussion.generer(
                    identifiant, contexte, modele, systeme, paires, envoye_au_modele,
                    temperature, longueur, suite, docs, images, infos,
                    1.05 if code else 1.1)
            except discussion.Abandon:
                partiel = "".join(morceaux).strip()
                if partiel:
                    conversations.ajouter_echange(
                        conversation, texte, partiel + "\n\n*(réponse interrompue)*", nom_modele,
                        infos_pieces, sources=recherche_web.publics(sources))
                    if nouvelle:
                        conversations.renommer(conversation["id"], texte)
                raise
            if not reponse:
                raise RuntimeError(f"{nom_modele} n'a rien répondu. Réessaie ou change de modèle.")

    sources = recherche_web.publics(sources)
    conversations.ajouter_echange(conversation, texte, reponse, nom_modele, infos_pieces,
                                  pieces_reponse, sources=sources)
    if nouvelle:
        conversations.renommer(conversation["id"], texte)     # titre provisoire

    audio = None
    if avec_son and not code and not coupee and not pieces_reponse \
            and len(reponse) <= TAILLE_LECTURE_MAXIMUM:
        audio = synthetiser(reponse)
    envoyer({"t": "fin", "reponse": reponse, "audio": audio, "modele": nom_modele,
             "identite": identite, "coupee": coupee, "pieces": pieces_reponse,
             "sources": sources, "lecture": lecture_page, "web_note": note_web, "web": web is not None, "tronque": bool(infos.get("tronque")), "boucle": bool(infos.get("boucle")),
             "sans_son": bool(avec_son and not code and not audio and not pieces_reponse)})

    if identifiant and not coupee:
        try:
            resumer_si_long(conversation["id"], identifiant, modele)
        except Exception as erreur:
            agent.journaliser(f"Résumé de conversation non généré : {erreur}")
    if nouvelle and identifiant:
        try:
            propose = discussion.titre(identifiant, modele, texte, reponse)
            if propose:
                conversations.renommer(conversation["id"], propose)
        except Exception as erreur:
            agent.journaliser(f"Titre non généré : {erreur}")
    if nouvelle:
        envoyer({"t": "titre", "conversation": conversation["id"]})


verrou_asr = threading.Lock()


def transcrire(octets):
    """Renvoie (texte, audio brut) à partir de PCM 16 bits, 16 kHz, mono."""
    brut = np.frombuffer(octets, dtype="<i2").astype(np.float32) / 32768.0
    if brut.size < agent.FREQUENCE * 0.4:
        return "", brut
    pic = float(np.max(np.abs(brut)))
    audio = brut
    if 0 < pic < 0.5:
        audio = (brut * min(agent.GAIN_MAXIMUM, 0.5 / pic)).astype(np.float32)
    with verrou_asr:
        resultat = modele_asr.recognize(audio, sample_rate=agent.FREQUENCE)
    texte = str(getattr(resultat, "text", resultat)).strip()
    agent.journaliser(f"Transcription : {texte!r}")
    return ("" if agent.est_transcription_parasite(texte) else texte), brut


def etat():
    resultat = agent.etat_menu()
    del resultat["pause"]
    resultat["documents"] = True
    resultat["parole"] = etats["parole"]
    resultat["son"] = etats["voix"]
    resultat["visage"] = agent.obtenir_identite()
    return resultat


def appliquer_reglage(nom, valeur):
    """False si la demande n'est pas valable."""
    if nom == "voix" and valeur in agent.VOIX_DISPONIBLES and agent.voix_installee(valeur):
        agent.enregistrer_choix_voix(valeur)
    elif nom in agent.NOMS_EXTENSIONS and isinstance(valeur, bool):
        agent.modifier_reglage(nom, valeur)
        if nom in agent.etats_extensions:
            agent.etats_extensions[nom] = "verification"
        if nom == "camera":
            agent.gerer_camera()
        agent.reveil_tests.set()
    elif nom == "camera_ip" and isinstance(valeur, str) and agent.adresse_camera_valide(valeur):
        agent.modifier_reglage("camera_ip", valeur)
        agent.gerer_camera(redemarrer=True)
    else:
        return False
    return True


# ---------------------------------------------------------------- serveur web

FICHIERS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/poisson.jpg": ("poisson.jpg", "image/jpeg")
}
# Tes fichiers, rangés à la racine du dossier de Bubble : servis tels quels.
FICHIERS_RACINE = {
    "/commandes.html": ("commandes.html", "text/html; charset=utf-8"),
    "/pixil-frame-0-_1_.ico": ("pixil-frame-0-_1_.ico", "image/x-icon")
}


class Gestionnaire(BaseHTTPRequestHandler):

    def envoyer(self, code, contenu, nature="application/json; charset=utf-8"):
        if not isinstance(contenu, bytes):
            contenu = json.dumps(contenu, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", nature)
            self.send_header("Content-Length", str(len(contenu)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(contenu)
        except ConnectionError:
            pass

    def refuse(self):
        # Remplacé par bubble_reseau.py. Par défaut, tout est refusé.
        self.envoyer(403, {"erreur": "Accès refusé."})
        return True

    def do_GET(self):
        if self.refuse():
            return
        adresse = urlparse(self.path)
        chemin = adresse.path
        try:
            if chemin == "/api/etat":
                return self.envoyer(200, etat())
            if chemin == "/api/conversations":
                return self.envoyer(200, {"conversations": conversations.liste()})
            if chemin == "/api/conversation":
                trouvee = conversations.lire(parse_qs(adresse.query).get("id", [""])[0])
                if trouvee:
                    return self.envoyer(200, trouvee)
            if chemin == "/api/piece":
                piece = pieces.lire(parse_qs(adresse.query).get("id", [""])[0])
                if piece and piece["type"] == "image":
                    return self.envoyer(200, piece["octets"], piece["mime"])
                return self.envoyer(404, {"erreur": "Introuvable."})
            if chemin in ("/api/acces", "/api/journal"):
                if self.client_address[0] != "127.0.0.1":      # seulement la page ouverte sur ce PC
                    return self.envoyer(403, {"erreur": "Réservé à ce PC."})
                if chemin == "/api/acces":
                    return self.envoyer(200, ACCES)
                try:
                    with open(FICHIER_LOG, "rb") as f:
                        f.seek(0, 2)
                        f.seek(max(0, f.tell() - 24000))
                        texte = f.read().decode("utf-8", "replace")
                except OSError:
                    texte = ""
                return self.envoyer(200, {"texte": texte})
            if chemin == "/api/musique_ia/fichier":
                requete = parse_qs(adresse.query)
                return self.fichier_musique_ia(requete.get("nom", [""])[0], "telecharger" in requete)
            if chemin == "/api/musique/flux":
                return self.flux_musique(parse_qs(adresse.query).get("ref", [""])[0])
            if chemin == "/api/rappels":
                return self.envoyer(200, {"rappels": outils_locaux.rappels_dus()})
            if chemin == "/api/ias":
                return self.envoyer(200, {"ias": ias.liste})
            if chemin == "/api/modeles":
                try:
                    liste = modeles_llm.lister()
                except RuntimeError as erreur:
                    return self.envoyer(503, {"erreur": str(erreur)})
                return self.envoyer(200, {"modeles": [
                    {"cle": m["cle"], "nom": m["nom"], "taille": m["taille"],
                     "charge": bool(m["instances"]), "trop_lourd": m["trop_lourd"],
                     "vision": m["vision"]}
                    for m in liste]})
            fichier = None
            if chemin in FICHIERS:
                nom, nature = FICHIERS[chemin]
                fichier = os.path.join(DOSSIER_WEB, nom)
            elif chemin in FICHIERS_RACINE:
                nom, nature = FICHIERS_RACINE[chemin]
                fichier = os.path.join(DOSSIER_APP, nom)
            if fichier and os.path.isfile(fichier):
                with open(fichier, "rb") as contenu:
                    return self.envoyer(200, contenu.read(), nature)
        except Exception as erreur:
            agent.journaliser(f"Erreur serveur : {type(erreur).__name__}: {erreur}")
            return self.envoyer(500, {"erreur": "Erreur interne : voir agent.log."})
        self.envoyer(404, {"erreur": "Introuvable."})

    def fichier_musique_ia(self, nom, telecharger=False):
        """Envoie un morceau composé par l'IA (avec les requêtes « Range », pour les lecteurs de téléphone)."""
        import re
        import compositeur
        musique_ia_liste = compositeur.morceaux
        fichier = compositeur.chemin_morceau(nom)
        if not fichier:
            return self.envoyer(404, {"erreur": "Morceau introuvable."})
        taille = os.path.getsize(fichier)
        debut, fin, code = 0, taille - 1, 200
        m = re.match(r"^bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                debut = int(m.group(1))
                fin = min(int(m.group(2)), taille - 1) if m.group(2) else fin
            else:
                debut = max(0, taille - int(m.group(2)))
            if debut > fin:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{taille}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(fin - debut + 1))
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", f"bytes {debut}-{fin}/{taille}")
        if telecharger:
            from urllib.parse import quote
            titre = next((m.get("titre") for m in musique_ia_liste() if m.get("fichier") == nom), "") or "Bubble"
            propre = re.sub(r'[\\/:*?"<>|\r\n]+', " ", titre).strip()[:60] or "Bubble"
            ascii_nom = re.sub(r"[^A-Za-z0-9 ._-]+", "", propre).strip() or "Bubble"
            self.send_header("Content-Disposition", 'attachment; filename="' + ascii_nom + '.mp3"; filename*=UTF-8\'\'' + quote(propre + ".mp3"))
        self.end_headers()
        try:
            with open(fichier, "rb") as f:
                f.seek(debut)
                reste = fin - debut + 1
                while reste > 0:
                    bloc = f.read(min(65536, reste))
                    if not bloc:
                        break
                    self.wfile.write(bloc)
                    reste -= len(bloc)
        except OSError:
            pass

    def flux_musique(self, ref):
        """Relaie le son d'un morceau YouTube vers l'appareil qui le lit (avec les requêtes « Range »)."""
        try:
            url = musique.url_audio(ref)
        except ValueError as erreur:
            return self.envoyer(400, {"erreur": str(erreur)})
        except FileNotFoundError:
            return self.envoyer(503, {"erreur": "yt-dlp n'est pas installé."})
        except Exception as erreur:
            agent.journaliser(f"Musique : {type(erreur).__name__}: {erreur}")
            return self.envoyer(502, {"erreur": "Morceau introuvable."})
        entetes = {"User-Agent": "Mozilla/5.0"}
        if self.headers.get("Range"):
            entetes["Range"] = self.headers["Range"]
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=entetes), timeout=15)
        except urllib.error.HTTPError as erreur:
            if erreur.code != 416:
                return self.envoyer(502, {"erreur": "Morceau indisponible."})
            r = erreur
        except Exception:
            return self.envoyer(502, {"erreur": "Morceau indisponible."})
        try:
            self.send_response(r.getcode())
            for nom in ("Content-Type", "Content-Length", "Content-Range"):
                if r.headers.get(nom):
                    self.send_header(nom, r.headers[nom])
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                bloc = r.read(65536)
                if not bloc:
                    break
                self.wfile.write(bloc)
        except OSError:
            pass          # l'appareil a fermé la connexion (changement de morceau, pause...)
        finally:
            r.close()

    def do_POST(self):
        if self.refuse():
            return
        chemin = urlparse(self.path).path
        try:
            taille = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            taille = -1
        limite = documents.TAILLE_FICHIER_MAXIMUM if chemin == "/api/fichier" else TAILLE_AUDIO_MAXIMUM
        if not 0 < taille <= limite:
            return self.envoyer(413, {"erreur": "Demande vide ou trop longue."})
        corps = self.rfile.read(taille)
        # En-tête que seule la page de Bubble peut ajouter.
        if self.headers.get("X-Bubble") != "1":
            return self.envoyer(403, {"erreur": "Demande refusée."})
        try:
            if chemin == "/api/fichier":
                nom = unquote(self.headers.get("X-Nom", "fichier"))
                try:
                    return self.envoyer(200, pieces.ajouter(nom, corps))
                except ValueError as erreur:
                    return self.envoyer(400, {"erreur": str(erreur)})
            if chemin == "/api/transcrire":
                return self.traiter_audio(corps)
            donnees = json.loads(corps.decode("utf-8"))
            if not isinstance(donnees, dict):
                raise ValueError
            if chemin == "/api/arreter":
                if self.client_address[0] != "127.0.0.1" or not ARRET[0]:
                    return self.envoyer(403, {"erreur": "Réservé à ce PC."})
                self.envoyer(200, {"ok": True})
                return threading.Thread(target=ARRET[0], daemon=True).start()
            if chemin == "/api/discuter":
                return self.repondre_en_direct(donnees)
            if chemin == "/api/reglage":
                if not appliquer_reglage(donnees.get("nom"), donnees.get("valeur")):
                    return self.envoyer(400, {"erreur": "Réglage refusé."})
                return self.envoyer(200, etat())
            if chemin == "/api/conversation/renommer":
                reussi = conversations.renommer(donnees.get("id"), donnees.get("titre", ""))
            elif chemin == "/api/conversation/supprimer":
                ancienne = conversations.lire(donnees.get("id")) or {}
                reussi = conversations.supprimer(donnees.get("id"))
                if reussi:
                    for m in ancienne.get("messages", []):
                        for p in m.get("pieces") or []:
                            pieces.supprimer(p.get("id"))
            elif chemin == "/api/ia/supprimer":
                reussi = ias.supprimer(donnees.get("id"))
            elif chemin == "/api/ia/enregistrer":
                try:
                    return self.envoyer(200, ias.enregistrer(donnees))
                except (ValueError, TypeError) as erreur:
                    return self.envoyer(400, {"erreur": str(erreur)})
            else:
                return self.envoyer(404, {"erreur": "Introuvable."})
            self.envoyer(200 if reussi else 400,
                         {} if reussi else {"erreur": "Action impossible."})
        except (ValueError, AttributeError, TypeError):
            self.envoyer(400, {"erreur": "Demande illisible."})
        except Exception as erreur:
            agent.journaliser(f"Erreur serveur : {type(erreur).__name__}: {erreur}")
            self.envoyer(500, {"erreur": "Erreur interne : voir agent.log."})

    def repondre_en_direct(self, demande):
        """Réponse envoyée ligne par ligne (un évènement JSON par ligne)."""
        texte = str(demande.get("texte", "")).strip()
        if not texte:
            return self.envoyer(400, {"erreur": "Message vide."})
        if len(texte) > TAILLE_TEXTE_MAXIMUM:
            return self.envoyer(413, {"erreur": "Message trop long."})
        avec_son = self.headers.get("X-Bubble-Son") != "0"
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
        except OSError:
            return

        def envoyer(evenement):
            try:
                self.wfile.write((json.dumps(evenement, ensure_ascii=False) + "\n").encode("utf-8"))
                self.wfile.flush()
            except (OSError, ValueError):
                raise discussion.Abandon()

        pris = False
        try:
            while not pris:                     # une réponse à la fois
                pris = verrou_conversation.acquire(timeout=1)
                if not pris:
                    envoyer({"t": "etat", "texte": "Bubble termine une autre réponse..."})
            discuter(demande, envoyer, avec_son, self.client_address[0] != "127.0.0.1")
        except discussion.Abandon:
            agent.journaliser("Réponse interrompue")
        except Exception as erreur:
            agent.journaliser(f"Erreur discussion : {type(erreur).__name__}: {erreur}")
            message = str(erreur) if isinstance(erreur, RuntimeError) else \
                "Le modèle a rencontré un problème (détail dans agent.log)."
            try:
                envoyer({"t": "erreur", "texte": message})
            except discussion.Abandon:
                pass
        finally:
            if pris:
                verrou_conversation.release()

    def traiter_audio(self, corps):
        if modele_asr is None:
            return self.envoyer(503, {"erreur": "La reconnaissance de la parole n'est pas prête."})
        if len(corps) % 2:
            return self.envoyer(400, {"erreur": "Son illisible."})
        texte, brut = transcrire(corps)
        if not texte:
            return self.envoyer(200, {"texte": ""})
        jeton = uuid.uuid4().hex
        while len(transcriptions) >= 20:
            transcriptions.pop(next(iter(transcriptions)), None)
        transcriptions[jeton] = agent.identifier_voix(brut)
        self.envoyer(200, {"texte": texte, "jeton": jeton})

    def log_message(self, *arguments):
        pass
