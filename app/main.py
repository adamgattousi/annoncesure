"""API AnnonceSûre : détection d'annonces de location suspectes.

Lancer :  uvicorn app.main:app --reload     puis ouvrir http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse

from app.agent import lancer_agent
from app.analyse import ErreurFormat, analyser_annonce
from app.config import settings
from app.media import dimensions, type_reel
from app.providers import ErreurFournisseur, get_fournisseur
from app.rag import SEUIL_PERTINENCE, rechercher
from app.schemas import (AgentReponse, AgentRequete, AnalyseReponse, AnalyseRequete, GuideReponse,
                         GuideRequete, Passage, PhotoReponse)

app = FastAPI(title="AnnonceSûre", version="1.0",
              description="Détection d'annonces de location suspectes (projet ML appliqué, L3 DSI)")


# ----------------------------------------------------------- erreurs gérées
@app.exception_handler(ErreurFournisseur)
def erreur_fournisseur(_: Request, e: ErreurFournisseur):
    return JSONResponse(status_code=503, content={"erreur": "fournisseur_indisponible", "etape": "appel_modele",
                                                  "detail": str(e)})


@app.exception_handler(ErreurFormat)
def erreur_format(_: Request, e: ErreurFormat):
    return JSONResponse(status_code=502, content={"erreur": "sortie_invalide", "etape": "validation_sortie",
                                                  "detail": str(e)})


# ----------------------------------------------------------- routes
@app.get("/", include_in_schema=False)
def accueil():
    """La racine renvoie vers la documentation interactive de l'API."""
    return RedirectResponse("/docs")


@app.get("/sante")
def sante():
    return {"statut": "ok", "mode": settings.mode, "seuil_confiance": settings.seuil_confiance,
            "max_tours": settings.max_tours}


@app.post("/analyser", response_model=AnalyseReponse)
def analyser(req: AnalyseRequete):
    """Analyse une annonce : verdict, niveau de risque, et décision (publier / revue / bloquer / refus)."""
    return analyser_annonce(get_fournisseur(), req.texte, req.consigne)


@app.post("/agent", response_model=AgentReponse)
def agent(req: AgentRequete):
    """Assistant avec outils : prix du marché, téléphone signalé, guide anti-arnaque, signalement."""
    return lancer_agent(get_fournisseur(), req.message)


@app.post("/guide", response_model=GuideReponse)
def guide(req: GuideRequete):
    """RAG : répond à partir du guide anti-arnaque et cite la source. Sinon : « je ne sais pas »."""
    passages = rechercher(req.question, req.k)
    if not passages or passages[0]["score"] < SEUIL_PERTINENCE:
        return GuideReponse(reponse="Je ne sais pas : le guide ne contient pas cette information.",
                            sources=[], passages=[Passage(**p) for p in passages], decision="je_ne_sais_pas")
    meilleur = passages[0]
    return GuideReponse(reponse=f"{meilleur['texte']} [source : {meilleur['source']}]",
                        sources=[p["source"] for p in passages], passages=[Passage(**p) for p in passages],
                        decision="repondre")


@app.post("/photo", response_model=PhotoReponse)
async def photo(fichier: UploadFile = File(...)):
    """Photo du logement jointe à l'annonce, validée par son contenu réel (pas par son extension)."""
    donnees = await fichier.read(settings.max_image_octets + 1)
    if len(donnees) > settings.max_image_octets:
        raise HTTPException(status_code=413, detail=f"image trop lourde (max {settings.max_image_octets} octets)")
    mime = type_reel(donnees)
    if mime is None:
        raise HTTPException(status_code=415, detail="contenu non reconnu : seules les images PNG et JPEG "
                                                    "sont acceptées (vérifié sur les octets du fichier)")
    largeur, hauteur = dimensions(donnees, mime)
    return PhotoReponse(nom_fichier=fichier.filename or "", type_reel=mime, taille_octets=len(donnees),
                        largeur=largeur, hauteur=hauteur)
