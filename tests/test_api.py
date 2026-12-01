"""Tests automatiques (mode simulé) :  python -m pytest -q"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.agent import lancer_agent  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.providers import FournisseurSimule  # noqa: E402
from app.tools import OUTILS, executer  # noqa: E402

settings.mode = "mock"
client = TestClient(app)


def analyser(texte):
    return client.post("/analyser", json={"texte": texte})


# ---------------- point 1 & 2 : contrat, énumérations, règles métier
def test_annonce_fiable_publiee():
    r = analyser("S+2 à Ariana, 900 DT, visite le samedi avec le propriétaire, contrat de bail").json()
    assert r["verdict"] == "fiable" and r["decision"] == "publier"
    assert 0 <= r["niveau_risque"] <= 10 and 0 <= r["confiance"] <= 1


def test_regle_paiement_decide_a_la_place_du_modele():
    r = analyser("Joli S+3 à Ariana, visite possible, contrat de bail, caution par Western Union").json()
    assert r["decision"] == "bloquer" and r["etape_decision"] == "regle_paiement"


def test_regle_prix_trop_bas():
    r = analyser("S+2 à Tunis, 300 DT seulement, visite possible le samedi, contrat de bail.").json()
    assert r["decision"] == "revue_humaine" and r["etape_decision"] == "regle_prix"


# ---------------- point 3 : « je ne sais pas » et refus
def test_hors_sujet_refuse():
    r = analyser("Je vends ma voiture Clio 2015, très bon état").json()
    assert r["decision"] == "refus"


def test_regle_annonce_incomplete():
    r = analyser("Logement à louer, me contacter pour plus d'informations.").json()
    assert r["decision"] == "revue_humaine" and r["etape_decision"] == "regle_incomplete"


def test_confiance_basse_revue_humaine():
    r = analyser("S+2 à Tunis 1000 DT, urgent, visite possible").json()
    assert r["decision"] == "revue_humaine" and r["etape_decision"] == "seuil"


# ---------------- erreurs gérées
def test_texte_trop_court_422():
    assert analyser("abc").status_code == 422


def test_panne_fournisseur_503():
    r = analyser("annonce test [[panne]]")
    assert r.status_code == 503 and r.json()["etape"] == "appel_modele"


def test_sortie_invalide_502():
    r = analyser("annonce test [[json_casse]]")
    assert r.status_code == 502 and r.json()["etape"] == "validation_sortie"


# ---------------- point 4 : agent
def test_au_moins_3_outils_en_json_schema():
    assert len(OUTILS) >= 3
    for o in OUTILS:
        assert o["parameters"]["type"] == "object" and "required" in o["parameters"]


def test_agent_utilise_les_outils():
    r = client.post("/agent", json={"message": "Studio à Sousse 120 DT, contact 98111222"}).json()
    outils = [e["outil"] for e in r["etapes"]]
    assert "verifier_telephone" in outils and "prix_marche" in outils
    assert "signaler_annonce" not in outils  # non demandé -> jamais fait


def test_agent_aucune_action_non_demandee():
    res = executer("signaler_annonce", '{"motif": "arnaque", "extrait": "studio pas cher"}',
                   "Ce studio est-il une arnaque ?")
    assert "erreur" in res


def test_agent_max_tours():
    r = lancer_agent(FournisseurSimule(), "Studio à Sousse 120 DT, contact 98111222", max_tours=1)
    assert r.arret == "max_tours" and r.tours_utilises == 1


def test_guide_cite_la_source():
    r = client.post("/guide", json={"question": "Puis-je payer par Western Union ?"}).json()
    assert r["decision"] == "repondre" and r["sources"][0].startswith("paiement_securise.md")


def test_guide_je_ne_sais_pas():
    r = client.post("/guide", json={"question": "Quelle est la capitale du Japon ?"}).json()
    assert r["decision"] == "je_ne_sais_pas"


# ---------------- bonus multimédia : validation par le contenu réel
def png(largeur=4, hauteur=3):
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", largeur, hauteur) + b"\x08\x02\x00\x00\x00"


def test_photo_png_acceptee():
    r = client.post("/photo", files={"fichier": ("salon.png", png(), "image/png")})
    assert r.status_code == 200 and r.json()["largeur"] == 4


def test_photo_faux_png_415():
    r = client.post("/photo", files={"fichier": ("salon.png", b"ceci n'est pas une image", "image/png")})
    assert r.status_code == 415


def test_photo_trop_lourde_413():
    gros = png() + b"\x00" * (settings.max_image_octets + 10)
    r = client.post("/photo", files={"fichier": ("salon.png", gros, "image/png")})
    assert r.status_code == 413
