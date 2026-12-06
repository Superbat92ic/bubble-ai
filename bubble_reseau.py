# -*- coding: utf-8 -*-
"""Le chat de Bubble : sur ce PC, et sur le Wi-Fi pour tes autres appareils.

Lance ce fichier AU LIEU de Bubble.exe (pas en même temps).
  - Sur ce PC : http://127.0.0.1:8770, sans mot de passe (invisible du réseau).
  - Wi-Fi : HTTPS (obligatoire pour le micro), protégé par mot de passe.
Le micro et le son sont ceux de l'appareil qui ouvre la page.

  python bubble_reseau.py             PC + Wi-Fi
  python bubble_reseau.py --pc        PC seulement (Bubble_chat.bat)
  python bubble_reseau.py --nouveau-mot-de-passe
"""

import base64
import datetime
import hmac
import ipaddress
import json
import os
import secrets
import socket
import ssl
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer

# Sans terminal, chaque programme lancé par Bubble (PowerShell pour la voix, lms, sd-cli...) ouvrirait sa
# propre fenêtre noire. On demande à Windows de les lancer sans fenêtre.
if os.name == "nt":
    import subprocess as _sp
    _popen_init = _sp.Popen.__init__

    def _popen_sans_fenetre(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | 0x08000000     # CREATE_NO_WINDOW
        _popen_init(self, *args, **kwargs)

    _sp.Popen.__init__ = _popen_sans_fenetre

PORT = 8443
PORT_PC = 8770
IDENTIFIANT = "bubble"
ESSAIS_MAXIMUM = 5
BLOCAGE = 300      # secondes après trop de mots de passe faux

DOSSIER = os.path.dirname(os.path.abspath(__file__))
APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
CONFIG = os.path.join(APPDATA, "Bubble")
FICHIER_ACCES = os.path.join(CONFIG, "reseau.json")
CERTIFICAT = os.path.join(CONFIG, "reseau_certificat.pem")
CLE = os.path.join(CONFIG, "reseau_cle.pem")

# Mêmes dossiers et mêmes fichiers que Bubble.exe. À régler avant d'importer.
os.environ["BUBBLE_DONNEES"] = DOSSIER
os.environ["BUBBLE_INTERNE"] = APPDATA
# Parakeet est déjà téléchargé à l'emplacement habituel : on le garde.
os.environ.setdefault(
    "HF_HOME", os.path.join(os.path.expanduser("~"), ".cache", "huggingface"))

JOURNAL = os.path.join(CONFIG, "bubble.log")
CONSOLE = sys.stdout            # None quand on est lancé par pythonw (aucune fenêtre de terminal)


class Double:
    """Tout ce que Bubble « affiche » va dans bubble.log (lisible depuis la page) et, s'il existe, dans la console."""

    encoding = "utf-8"

    def __init__(self, fichier, original):
        self.fichier, self.original = fichier, original

    def write(self, texte):
        try:
            self.fichier.write(texte)
            self.fichier.flush()
        except (OSError, ValueError):
            pass
        if self.original is not None:
            try:
                self.original.write(texte)
            except (OSError, ValueError, UnicodeError):
                pass
        return len(texte)

    def flush(self):
        try:
            self.fichier.flush()
            if self.original is not None:
                self.original.flush()
        except (OSError, ValueError):
            pass

    def isatty(self):
        return False

    def reconfigure(self, **_):
        pass


def preparer_journal():
    os.makedirs(CONFIG, exist_ok=True)
    try:
        if os.path.getsize(JOURNAL) > 400_000:
            os.replace(JOURNAL, JOURNAL + ".ancien")
    except OSError:
        pass
    fichier = open(JOURNAL, "a", encoding="utf-8", errors="replace")
    fichier.write(f"\n===== Démarrage {datetime.datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
    sys.stdout = Double(fichier, sys.stdout)
    sys.stderr = Double(fichier, sys.stderr)


def message_erreur(texte):
    """Sans terminal, une erreur au démarrage s'affiche dans une petite fenêtre Windows."""
    print(texte, flush=True)
    if CONSOLE is None and os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, str(texte)[:1500], "Bubble", 0x10)
        except Exception:
            pass


_JOB = None


def tuer_avec_bubble():
    """Windows : tout programme lancé par Bubble (mpv, sd-cli, yt-dlp, reconnaissance, fenêtre...)
    s'arrête avec lui, même si Bubble est tué depuis le Gestionnaire des tâches."""
    global _JOB
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class ETENDU(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.GetCurrentProcess.restype = wintypes.HANDLE
        job = k.CreateJobObjectW(None, None)
        info = ETENDU()
        info.Basic.LimitFlags = 0x2000                    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        k.AssignProcessToJobObject(job, k.GetCurrentProcess())
        _JOB = job                                        # garde le « job » ouvert tant que Bubble tourne
    except Exception:
        pass


def ouvrir_fenetre(adresse):
    """Une seule fenêtre : Edge ou Chrome en mode « application » (sans barre d'onglets), sinon le navigateur."""
    import subprocess
    candidats = []
    for racine in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""),
                   os.environ.get("LOCALAPPDATA", "")):
        if racine:
            candidats += [os.path.join(racine, "Microsoft", "Edge", "Application", "msedge.exe"),
                          os.path.join(racine, "Google", "Chrome", "Application", "chrome.exe")]
    for programme in candidats:
        if os.path.isfile(programme):
            try:
                # Profil à part : cette fenêtre est un programme indépendant, qu'on peut surveiller
                # (fermer la fenêtre = arrêter Bubble) sans toucher à ton Edge / Chrome habituel.
                return subprocess.Popen(
                    [programme, f"--app={adresse}", "--window-size=1100,800",
                     "--user-data-dir=" + os.path.join(CONFIG, "fenetre"),
                     "--no-first-run", "--no-default-browser-check", "--disable-background-mode"],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                continue
    webbrowser.open(adresse)
    return None


echecs = {}                     # adresse -> (nombre, heure du dernier)
verrou_echecs = threading.Lock()


# ---------------------------------------------------------------- accès

def mot_de_passe(nouveau=False):
    if not nouveau:
        try:
            with open(FICHIER_ACCES, encoding="utf-8") as fichier:
                valeur = json.load(fichier)["mot_de_passe"]
            if len(valeur) >= 10:
                return valeur
        except (OSError, ValueError, KeyError, TypeError):
            pass
    # Sans caractères qui se confondent (0/O, 1/l/I).
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    valeur = "".join(secrets.choice(alphabet) for _ in range(14))
    with open(FICHIER_ACCES, "w", encoding="utf-8") as fichier:
        json.dump({"mot_de_passe": valeur}, fichier)
    return valeur


def adresse_locale(adresse):
    try:
        ip = ipaddress.ip_address(adresse)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


def verifier(adresse, entete, secret):
    """"ok", "refuse" (mauvais ou absent) ou "bloque"."""
    with verrou_echecs:
        nombre, quand = echecs.get(adresse, (0, 0))
        if nombre >= ESSAIS_MAXIMUM:
            if time.monotonic() - quand < BLOCAGE:
                return "bloque"
            nombre = 0
        if not entete:
            return "refuse"        # première visite : pas un essai raté
        attendu = "Basic " + base64.b64encode(
            f"{IDENTIFIANT}:{secret}".encode()).decode()
        if hmac.compare_digest(entete.encode("utf-8", "replace"), attendu.encode()):
            echecs.pop(adresse, None)
            return "ok"
        echecs[adresse] = (nombre + 1, time.monotonic())
        return "refuse"


def adresses_du_pc():
    """Adresses du PC sur les réseaux locaux, la principale en premier."""
    trouvees = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sonde:
            sonde.connect(("10.255.255.255", 1))     # n'envoie rien
            trouvees.append(sonde.getsockname()[0])
    except OSError:
        pass
    try:
        trouvees += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(trouvees)
            if adresse_locale(a) and not a.startswith(("127.", "169.254."))]


def preparer_certificat(adresses):
    """Crée un certificat personnel, refait si l'adresse du PC a changé."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    except ImportError:
        sys.exit("Il manque un paquet. Lance cette commande puis recommence :\n"
                 f'  & "{sys.executable}" -m pip install cryptography')

    maintenant = datetime.datetime.now(datetime.timezone.utc)
    voulues = {ipaddress.ip_address(a) for a in ["127.0.0.1", *adresses]}
    try:
        with open(CERTIFICAT, "rb") as fichier:
            ancien = x509.load_pem_x509_certificate(fichier.read())
        noms = ancien.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        fin = getattr(ancien, "not_valid_after_utc", None) \
            or ancien.not_valid_after.replace(tzinfo=datetime.timezone.utc)
        if (voulues <= set(noms.value.get_values_for_type(x509.IPAddress))
                and fin > maintenant + datetime.timedelta(days=7) and os.path.isfile(CLE)):
            return
    except (OSError, ValueError, x509.ExtensionNotFound):
        pass

    cle = ec.generate_private_key(ec.SECP256R1())
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Bubble (ce PC)")])
    certificat = (
        x509.CertificateBuilder()
        .subject_name(nom).issuer_name(nom).public_key(cle.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(maintenant - datetime.timedelta(days=1))
        .not_valid_after(maintenant + datetime.timedelta(days=397))
        .add_extension(x509.SubjectAlternativeName(
            [x509.DNSName("localhost"), *(x509.IPAddress(a) for a in sorted(voulues, key=str))]),
            critical=False)
        # Ce certificat ne peut pas servir à en signer d'autres.
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(cle, hashes.SHA256())
    )
    with open(CLE, "wb") as fichier:
        fichier.write(cle.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
    with open(CERTIFICAT, "wb") as fichier:
        fichier.write(certificat.public_bytes(serialization.Encoding.PEM))


# ---------------------------------------------------------------- serveur

def creer_gestionnaire(serveur_web, secret):

    class Gestionnaire(serveur_web.Gestionnaire):
        timeout = 60

        def refuse(self):
            adresse = self.client_address[0]
            if not adresse_locale(adresse):
                self.envoyer(403, {"erreur": "Réservé au réseau local."})
                return True
            resultat = verifier(adresse, self.headers.get("Authorization"), secret)
            if resultat == "ok":
                return False
            if resultat == "bloque":
                self.envoyer(429, {"erreur": "Trop d'essais. Attends 5 minutes."})
                return True
            try:
                # On lit ce qui a été envoyé, sinon la réponse peut se perdre.
                try:
                    taille = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    taille = 0
                if 0 < taille <= serveur_web.TAILLE_AUDIO_MAXIMUM:
                    self.rfile.read(taille)
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="Bubble", charset="UTF-8"')
                self.send_header("Content-Length", "0")
                self.end_headers()
            except ConnectionError:
                pass
            return True

    return Gestionnaire


class ServeurHTTPS(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, requete, adresse):
        # Certificat pas encore accepté, appareil parti... : rien de grave.
        erreur = sys.exc_info()[1]
        if not isinstance(erreur, (ssl.SSLError, ConnectionError, TimeoutError)):
            super().handle_error(requete, adresse)


def creer_serveur(gestionnaire, port=PORT):
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexte.minimum_version = ssl.TLSVersion.TLSv1_2
    contexte.load_cert_chain(CERTIFICAT, CLE)
    serveur = ServeurHTTPS(("0.0.0.0", port), gestionnaire)
    # La négociation se fait dans le fil de chaque visiteur : un appareil lent
    # ne bloque pas les autres.
    serveur.socket = contexte.wrap_socket(
        serveur.socket, server_side=True, do_handshake_on_connect=False)
    return serveur


def creer_gestionnaire_pc(serveur_web, port):
    """Accès depuis ce PC uniquement, sans mot de passe."""
    # Vérifier le nom demandé empêche un site piégé de se faire passer pour Bubble.
    noms = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class GestionnairePC(serveur_web.Gestionnaire):
        timeout = 60

        def refuse(self):
            if self.client_address[0] == "127.0.0.1" and self.headers.get("Host") in noms:
                return False
            self.envoyer(403, {"erreur": "Réservé à ce PC."})
            return True

    return GestionnairePC


def port_occupe(port):
    with socket.socket() as sonde:
        sonde.settimeout(0.5)
        return sonde.connect_ex(("127.0.0.1", port)) == 0


def bubble_exe_ouvert():
    with socket.socket() as sonde:
        sonde.settimeout(0.5)
        return sonde.connect_ex(("127.0.0.1", 8766)) == 0


def main():
    tuer_avec_bubble()
    pc_seulement = "--pc" in sys.argv
    page_pc = f"http://127.0.0.1:{PORT_PC}"
    preparer_journal()
    if port_occupe(PORT_PC):
        print("Le chat de Bubble est déjà lancé : j'ouvre la page.")
        if "--sans-navigateur" not in sys.argv:
            ouvrir_fenetre(page_pc + "/?acces=1")
        return
    if bubble_exe_ouvert():
        sys.exit("Bubble est déjà lancé (Bubble.exe). Arrête-le d'abord.")

    import serveur as web
    import agent
    import modeles_llm

    web.configurer_agent()

    try:
        serveur_pc = ThreadingHTTPServer(
            ("127.0.0.1", PORT_PC), creer_gestionnaire_pc(web, PORT_PC))
    except OSError as erreur:
        sys.exit(f"Impossible d'ouvrir le port {PORT_PC} : {erreur}")
    serveur_pc.daemon_threads = True

    serveur_wifi = None
    secret = adresses = None
    if not pc_seulement:
        secret = mot_de_passe("--nouveau-mot-de-passe" in sys.argv)
        adresses = adresses_du_pc()
        preparer_certificat(adresses)
        try:
            serveur_wifi = creer_serveur(creer_gestionnaire(web, secret))
        except OSError as erreur:
            sys.exit(f"Impossible d'ouvrir le port {PORT} (déjà lancé ?) : {erreur}")
        threading.Thread(target=serveur_wifi.serve_forever, daemon=True).start()

    lm_deja_lance = port_occupe(1234)      # LM Studio tournait-il avant Bubble ?

    def demarrer_modele():
        try:
            modeles_llm.demarrer_serveur()
            limite = time.monotonic() + 60
            while agent.obtenir_modeles_api() is None and time.monotonic() < limite:
                time.sleep(1)
            # Prépare Qwen d'avance (ou garde le modèle déjà chargé).
            if not any(m["instances"] for m in modeles_llm.lister()):
                _, _, modele = agent.chronometrer(
                    "chargement du modèle", lambda: modeles_llm.assurer_charge(""))
                agent.journaliser(f"Modèle prêt : {modele['nom']}")
        except Exception as erreur:
            agent.journaliser(f"LM Studio indisponible : {erreur}")

    for tache in (demarrer_modele, web.charger_parole, web.charger_voix,
                  agent.surveiller_extensions):
        threading.Thread(target=tache, daemon=True).start()

    # Tout est dans la page (bouton « Accès ») : plus besoin de lire un terminal.
    web.ACCES.update({
        "pc": page_pc,
        "wifi": [f"https://{a}:{PORT}" for a in (adresses or [])] if serveur_wifi else [],
        "identifiant": IDENTIFIANT if serveur_wifi else "",
        "mot_de_passe": secret if serveur_wifi else ""})
    web.ARRET[0] = lambda: (time.sleep(0.5), serveur_pc.shutdown())
    print(f"Bubble est prêt : {page_pc}" + (" (+ Wi-Fi)" if serveur_wifi else ""), flush=True)
    if CONSOLE is not None:             # lancé depuis un terminal : on y affiche aussi l'accès
        CONSOLE.write(f"\nAccès : {page_pc}\n")
        if serveur_wifi:
            for adresse in adresses:
                CONSOLE.write(f"Autres appareils : https://{adresse}:{PORT}\n")
            CONSOLE.write(f"Identifiant : {IDENTIFIANT}\nMot de passe : {secret}\n")
        CONSOLE.write("Arrêt : Ctrl+C\n\n")
        CONSOLE.flush()

    def fenetre_surveillee():
        time.sleep(0.8)
        debut = time.monotonic()
        fenetre = ouvrir_fenetre(page_pc + ("/?acces=1" if serveur_wifi else ""))
        if fenetre is None:
            return
        fenetre.wait()
        # Fermer la fenêtre arrête Bubble (sauf si elle s'est refermée aussitôt : navigateur déjà ouvert).
        if time.monotonic() - debut > 5 and web.ARRET[0]:
            agent.journaliser("Fenêtre fermée : arrêt de Bubble.")
            web.ARRET[0]()

    if "--sans-navigateur" not in sys.argv:
        threading.Thread(target=fenetre_surveillee, daemon=True).start()

    try:
        serveur_pc.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        agent.arret_extensions.set()
        agent.reveil_tests.set()
        try:
            serveur_pc.server_close()
        except Exception:
            pass
        if serveur_wifi:
            try:
                serveur_wifi.shutdown()
                serveur_wifi.server_close()
            except Exception:
                pass
        try:
            import musique
            musique.mpv_arreter()
        except Exception:
            pass
        try:
            import compositeur
            compositeur._arreter_api()
        except Exception:
            pass
        try:
            with agent.verrou_camera:
                agent.arreter_reconnaissance_faciale()
        except Exception:
            pass
        # Libère la mémoire : modèles déchargés, et serveur LM Studio arrêté s'il a été lancé par Bubble.
        try:
            lms = agent.trouver_commande_lms()
            agent.executer_lms(lms, "unload", "--all", timeout=30)
            if not lm_deja_lance:
                agent.executer_lms(lms, "server", "stop", timeout=30)
        except Exception as erreur:
            agent.journaliser(f"LM Studio non arrêté : {erreur}")
        agent.journaliser("Bubble arrêté.")
        try:
            sys.stdout.flush()
        except Exception:
            pass
        # Plus rien ne doit rester en arrière-plan : on termine le processus (et, avec lui, ses enfants).
        os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit as fin:
        if isinstance(fin.code, str):
            message_erreur(fin.code)
        raise
    except Exception:
        import traceback
        message_erreur("Bubble n'a pas pu démarrer :\n" + traceback.format_exc()[-1200:])
        raise
