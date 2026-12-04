# -*- coding: utf-8 -*-
"""Assistant de premier lancement de Bubble : une fenêtre, des étapes, des boutons.
Lancer :  env\\Scripts\\pythonw.exe premier_lancement.py   (ou raccourci « Configurer Bubble »)
Chaque étape est indépendante et peut être refaite à tout moment."""
import json, os, secrets, shutil, subprocess, sys, threading, urllib.request, webbrowser
import tkinter as tk
from tkinter import messagebox, ttk

ICI = os.path.dirname(os.path.abspath(__file__))
DONNEES = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Bubble")
os.makedirs(DONNEES, exist_ok=True)
sys.path.insert(0, ICI)
PY = sys.executable.replace("pythonw.exe", "python.exe")
NOCONSOLE = 0x08000000 if os.name == "nt" else 0


def lire(nom, defaut=None):
    try:
        with open(os.path.join(DONNEES, nom), encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {} if defaut is None else defaut


def ecrire(nom, d):
    with open(os.path.join(DONNEES, nom), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def fusionner(nom, **kw):
    d = lire(nom); d.update(kw); ecrire(nom, d)


def http(url, jeton=None, delai=5):
    r = urllib.request.Request(url, headers={"Authorization": f"Bearer {jeton}"} if jeton else {})
    with urllib.request.urlopen(r, timeout=delai) as rep:
        return rep.read().decode("utf-8", "replace")


def lms_exe():
    return os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Configurer Bubble")
        self.geometry("720x760")
        icone = os.path.join(ICI, "pixil-frame-0-_1_.ico")
        if os.path.exists(icone):
            try: self.iconbitmap(icone)
            except Exception: pass
        haut = ttk.Label(self, text="Bienvenue ! Fais les étapes dans l'ordre (chacune est facultative).",
                         font=("Segoe UI", 11, "bold"), wraplength=680)
        haut.pack(padx=12, pady=8, anchor="w")
        zone = tk.Canvas(self, highlightthickness=0)
        barre = ttk.Scrollbar(self, command=zone.yview)
        self.corps = ttk.Frame(zone)
        self.corps.bind("<Configure>", lambda e: zone.configure(scrollregion=zone.bbox("all")))
        zone.create_window((0, 0), window=self.corps, anchor="nw", width=680)
        zone.configure(yscrollcommand=barre.set)
        zone.pack(side="left", fill="both", expand=True, padx=(12, 0)); barre.pack(side="right", fill="y")
        zone.bind_all("<MouseWheel>", lambda e: zone.yview_scroll(int(-e.delta / 120), "units"))
        for etape in (self.e_profil, self.e_chemins, self.e_lmstudio, self.e_modeles, self.e_wifi,
                      self.e_ha, self.e_musique, self.e_voix, self.e_visage, self.e_image, self.e_bureau):
            etape()

    # -- outils d'interface
    def cadre(self, titre, texte):
        c = ttk.LabelFrame(self.corps, text=titre, padding=8)
        c.pack(fill="x", pady=5)
        ttk.Label(c, text=texte, wraplength=640, justify="left").pack(anchor="w")
        etat = ttk.Label(c, text="", foreground="#0a6", wraplength=640, justify="left")
        ligne = ttk.Frame(c); ligne.pack(fill="x", pady=4)
        etat.pack(anchor="w")
        return c, ligne, etat

    def champ(self, parent, libelle, valeur="", masque=False, largeur=34):
        f = ttk.Frame(parent); f.pack(fill="x", pady=1)
        ttk.Label(f, text=libelle, width=22).pack(side="left")
        v = tk.StringVar(value=valeur)
        ttk.Entry(f, textvariable=v, width=largeur, show="*" if masque else "").pack(side="left")
        return v

    def bouton(self, parent, texte, action):
        ttk.Button(parent, text=texte, command=action).pack(side="left", padx=3)

    def lancer_console(self, args, cwd=ICI):
        if os.name == "nt":
            subprocess.Popen(["cmd", "/k", PY] + args, cwd=cwd, creationflags=0x00000010)
        else:
            subprocess.Popen([PY] + args, cwd=cwd)

    # -- étapes
    def e_profil(self):
        c, l, etat = self.cadre("1. Qui es-tu ?", "Bubble t'appellera par ton prénom. L'identité est le nom du profil voix/visage qui te représente (facultatif).")
        p = lire("profil.json")
        nom = self.champ(c, "Ton prénom", p.get("proprietaire", ""))
        ident = self.champ(c, "Nom du profil (voix)", p.get("identite", ""))
        def ok():
            fusionner("profil.json", proprietaire=nom.get().strip(), identite=ident.get().strip())
            etat.config(text="✔ Enregistré (pris en compte au prochain lancement de Bubble).")
        self.bouton(l, "Enregistrer", ok)

    def e_chemins(self):
        c, l, etat = self.cadre("2. Chemins automatiques",
                                "Bubble cherche tout seul LM Studio, mpv (lecteur de musique) et ton dossier Musique. Rien à taper.")
        def ok():
            lignes = []
            mpv = shutil.which("mpv") or next((p for p in (os.path.join(ICI, "mpv", "mpv.exe"),) if os.path.exists(p)), "")
            musique = os.path.join(os.path.expanduser("~"), "Music")
            d = {}
            if mpv: d["mpv"] = mpv
            if os.path.isdir(musique): d["dossier"] = musique
            if d: fusionner("musique.json", **d)
            lignes.append(("✔ " if os.path.exists(lms_exe()) else "✘ ") + "LM Studio : " + (lms_exe() if os.path.exists(lms_exe()) else "pas encore installé (étape 3)"))
            lignes.append(("✔ " if mpv else "✘ ") + "mpv : " + (mpv or "introuvable (relance l'installeur)"))
            lignes.append(("✔ " if os.path.isdir(musique) else "✘ ") + "Musique : " + musique)
            lignes.append("✔ Python : " + PY)
            etat.config(text="\n".join(lignes))
        self.bouton(l, "Détecter", ok); self.after(300, ok)

    def e_lmstudio(self):
        c, l, etat = self.cadre("3. LM Studio (le cerveau, tourne sur ton PC)",
                                "1) Installe LM Studio. 2) Ouvre-le une fois. 3) Onglet « Découvrir » : télécharge un modèle (ex. Qwen3.5 4B, Q4). 4) Onglet « Développeur » : active « Serveur local » (port 1234). Bubble s'occupe du reste.")
        self.bouton(l, "Ouvrir lmstudio.ai", lambda: webbrowser.open("https://lmstudio.ai/"))
        def test():
            try:
                n = len(json.loads(http("http://127.0.0.1:1234/v1/models"))["data"])
                etat.config(text=f"✔ LM Studio répond ({n} modèle(s) disponible(s)).", foreground="#0a6")
            except Exception:
                etat.config(text="✘ LM Studio ne répond pas : lance-le et active le serveur local.", foreground="#c30")
        self.bouton(l, "Tester", test)

    def e_modeles(self):
        c, l, etat = self.cadre("4. Modèles inclus (hors ligne)",
                                "Si cette version contient des modèles (dossier modeles_inclus), ce bouton les copie dans LM Studio pour que Bubble marche sans Internet.")
        def ok():
            src = os.path.join(ICI, "modeles_inclus")
            fichiers = [os.path.join(r, f) for r, _, fs in os.walk(src) for f in fs if f.lower().endswith(".gguf")] if os.path.isdir(src) else []
            if not fichiers:
                etat.config(text="Aucun modèle inclus dans cette version : télécharge-les dans LM Studio (étape 3).", foreground="#c30"); return
            def tache():
                for f in fichiers:
                    nom = os.path.splitext(os.path.basename(f))[0]
                    dest = os.path.join(os.path.expanduser("~"), ".lmstudio", "models", "bubble", nom)
                    os.makedirs(dest, exist_ok=True)
                    cible = os.path.join(dest, os.path.basename(f))
                    if not os.path.exists(cible):
                        self.after(0, lambda n=nom: etat.config(text=f"Copie de {n}…", foreground="#555"))
                        shutil.copy2(f, cible)
                self.after(0, lambda: etat.config(text=f"✔ {len(fichiers)} modèle(s) prêt(s) dans LM Studio.", foreground="#0a6"))
            threading.Thread(target=tache, daemon=True).start()
        self.bouton(l, "Importer les modèles", ok)

    def e_wifi(self):
        c, l, etat = self.cadre("5. Accès depuis ton Wi-Fi (téléphone, famille)",
                                "Les gens de ton réseau Wi-Fi ouvrent Bubble avec l'identifiant « bubble » et ce mot de passe (10 caractères minimum). Il ne sort jamais de ton réseau.")
        mdp = self.champ(c, "Mot de passe Wi-Fi Bubble", lire("reseau.json").get("mot_de_passe", ""))
        def enregistrer():
            v = mdp.get().strip()
            if len(v) < 10:
                etat.config(text="✘ 10 caractères minimum.", foreground="#c30"); return
            fusionner("reseau.json", mot_de_passe=v); etat.config(text="✔ Enregistré.", foreground="#0a6")
        def generer():
            mdp.set("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(14))); enregistrer()
        self.bouton(l, "Enregistrer", enregistrer); self.bouton(l, "En générer un", generer)

    def e_ha(self):
        c, l, etat = self.cadre("6. Home Assistant (facultatif)",
                                "Dans Home Assistant : ton profil (en bas à gauche) → onglet Sécurité → « Jetons d'accès longue durée » → Créer. Colle ici l'adresse (ex. http://homeassistant.local:8123) et le jeton.")
        p = lire("home_assistant.json")
        url = self.champ(c, "Adresse", p.get("url", "")); jet = self.champ(c, "Jeton", p.get("token", ""), masque=True)
        cap = self.champ(c, "Capteurs (facultatif)", ", ".join(p.get("capteurs", [])))
        def enregistrer():
            fusionner("home_assistant.json", url=url.get().strip().rstrip("/"), token=jet.get().strip(),
                      capteurs=[x.strip() for x in cap.get().split(",") if x.strip()])
        def test():
            enregistrer()
            try:
                http(url.get().strip().rstrip("/") + "/api/", jet.get().strip())
                etat.config(text="✔ Connecté à Home Assistant.", foreground="#0a6")
            except Exception as e:
                etat.config(text=f"✘ Échec : {e}", foreground="#c30")
        self.bouton(l, "Enregistrer et tester", test)
        self.bouton(l, "Aide", lambda: webbrowser.open("https://www.home-assistant.io/docs/authentication/#your-account-profile"))

    def e_musique(self):
        c, l, etat = self.cadre("7. Musique (facultatif)",
                                "Par défaut la musique sort sur le PC (casque) via mpv, sans rien configurer. Pour jouer aussi sur les enceintes de la maison : installe Music Assistant dans Home Assistant (add-on), puis ajoute ton fournisseur (YouTube Music, etc.) en suivant le guide.")
        self.bouton(l, "Guide YouTube Music", lambda: webbrowser.open("https://www.music-assistant.io/music-providers/youtube-music/"))
        self.bouton(l, "Installer Music Assistant", lambda: webbrowser.open("https://www.music-assistant.io/installation/"))
        etat.config(text="Ensuite dis « liste les lecteurs » à Bubble pour choisir une enceinte, ou « mets la musique sur mon PC ».", foreground="#555")

    def e_voix(self):
        c, l, etat = self.cadre("8. Scan de ta voix",
                                "Bubble te reconnaît à la voix. Lance Bubble, puis dis « enregistre ma voix » : il te guide (prénom, puis quelques phrases). Rien n'est envoyé sur Internet.")
        def ok():
            exe = os.path.join(ICI, "env", "Scripts", "pythonw.exe")
            subprocess.Popen([exe if os.path.exists(exe) else sys.executable, os.path.join(ICI, "bubble_reseau.py")], cwd=ICI)
            etat.config(text="Bubble démarre… dis « enregistre ma voix » dans le micro quand il est prêt.", foreground="#555")
        self.bouton(l, "Lancer Bubble", ok)

    def e_visage(self):
        c, l, etat = self.cadre("9. Scan de ton visage (facultatif)",
                                "Utilise la caméra pour te reconnaître (tout reste sur ton PC). Le scan utilise le module visages.py de Bubble.")
        def ok():
            f = os.path.join(ICI, "visages.py")
            if not os.path.exists(f):
                etat.config(text="✘ visages.py introuvable.", foreground="#c30"); return
            self.lancer_console(["visages.py"])
            etat.config(text="Une console s'ouvre avec le module visages : suis ses instructions.", foreground="#555")
        self.bouton(l, "Scanner mon visage", ok)

    def e_image(self):
        c, l, etat = self.cadre("10. Test des images hors ligne",
                                "Génère une petite image sur ton PC (quelques minutes, sans Internet) pour vérifier que Stable Diffusion est bien en place.")
        def tache():
            try:
                import generation_image as g
                self.after(0, lambda: etat.config(text="Dessin en cours (patience)…", foreground="#555"))
                png = g.generer("a red cat sitting on a sofa", taille=256)
                self.after(0, lambda: etat.config(text=f"✔ Image créée : {png}", foreground="#0a6"))
                if os.name == "nt": os.startfile(png)
            except Exception as e:
                self.after(0, lambda: etat.config(text=f"✘ {e}", foreground="#c30"))
        self.bouton(l, "Tester", lambda: threading.Thread(target=tache, daemon=True).start())

    def e_bureau(self):
        c, l, etat = self.cadre("11. Raccourci sur le bureau", "Crée l'icône Bubble sur ton bureau (sans fenêtre de terminal).")
        def ok():
            if os.name != "nt":
                etat.config(text="Windows seulement."); return
            exe = os.path.join(ICI, "env", "Scripts", "pythonw.exe")
            cible = exe if os.path.exists(exe) else sys.executable
            ps = ("$d=[Environment]::GetFolderPath('Desktop');$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$d\\Bubble.lnk\");"
                  f"$s.TargetPath='{cible}';$s.Arguments='\"{os.path.join(ICI,'bubble_reseau.py')}\"';$s.WorkingDirectory='{ICI}';"
                  f"$s.IconLocation='{os.path.join(ICI,'pixil-frame-0-_1_.ico')}';$s.Save()")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NOCONSOLE)
            etat.config(text="✔ Raccourci créé sur le bureau." if r.returncode == 0 else "✘ Échec.", foreground="#0a6" if r.returncode == 0 else "#c30")
        self.bouton(l, "Créer le raccourci", ok)


if __name__ == "__main__":
    App().mainloop()
