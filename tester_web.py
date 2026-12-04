# Diagnostic : python tester_web.py   (dans le dossier bubble_complet)
import time
import recherche_web as r

def essai(nom, fonction):
    debut = time.time()
    try:
        trouve = fonction()
        print(f"{'OK ' if trouve else 'VIDE'} {nom:12} {time.time() - debut:4.1f}s  "
              + (trouve[0]["extrait"][:70] if trouve else ""))
    except Exception as e:
        print(f"ERREUR {nom:10} {time.time() - debut:4.1f}s  {type(e).__name__}: {e}")

essai("Wikipédia", lambda: r._wikipedia("tour eiffel", "fr", 1))
for nom, url in r.FLUX:
    essai(nom, lambda nom=nom, url=url: r._flux(nom, url, "", 2))
essai("Météo", lambda: r._meteo(""))
essai("Sorties", r._sorties)
for phrase in ("les actualités", "/web actualité du jour", "météo à Lyon", "que faire à Paris", "cherche sur wikipédia Paris"):
    print(f"{phrase!r:35} -> {r.detecter(phrase)}")
input("\nEntrée pour fermer")
