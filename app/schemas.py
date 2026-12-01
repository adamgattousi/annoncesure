"""Contrats Pydantic de l'API AnnonceSûre.

Ces modèles ne dépendent d'AUCUN fournisseur : que la réponse vienne du mode
simulé ou d'un vrai LLM (Groq, OpenAI...), elle doit respecter ces contrats.
"""
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


# ---------- Valeurs permises (énumérations) ----------
class Verdict(str, Enum):
    fiable = "fiable"          # annonce normale
    suspecte = "suspecte"      # quelques signaux d'alerte
    arnaque = "arnaque"        # arnaque très probable
    hors_sujet = "hors_sujet"  # le texte n'est pas une annonce de location


class Decision(str, Enum):
    publier = "publier"              # l'annonce est publiée automatiquement
    revue_humaine = "revue_humaine"  # « je ne sais pas » : un modérateur vérifie
    bloquer = "bloquer"              # l'annonce est bloquée
    refus = "refus"                  # demande hors périmètre : refus explicite


# ---------- Ce que le modèle DOIT renvoyer ----------
class SortieModele(BaseModel):
    verdict: Verdict
    niveau_risque: int = Field(ge=0, le=10, description="0 = aucun risque, 10 = arnaque certaine")
    confiance: float = Field(ge=0.0, le=1.0, description="Confiance du modèle entre 0 et 1")
    resume: str = Field(min_length=1, max_length=200)


# ---------- /analyser ----------
class AnalyseRequete(BaseModel):
    texte: str = Field(min_length=10, max_length=3000, description="Texte de l'annonce")
    consigne: Literal["A", "B"] = "B"


class AnalyseReponse(BaseModel):
    verdict: Verdict
    niveau_risque: int = Field(ge=0, le=10)
    confiance: float = Field(ge=0.0, le=1.0)
    resume: str
    decision: Decision
    etape_decision: str = Field(description="Étape qui a fixé la décision : refus_hors_sujet, regle_paiement, "
                                            "regle_prix, regle_incomplete, seuil ou modele")
    raisons: list[str]
    mode: str
    modele: str
    latence_ms: float


# ---------- /agent ----------
class AgentRequete(BaseModel):
    message: str = Field(min_length=3, max_length=3000)


class EtapeAgent(BaseModel):
    tour: int
    outil: str
    arguments: dict
    resultat: dict


class AgentReponse(BaseModel):
    reponse: str
    etapes: list[EtapeAgent]
    sources: list[str]
    tours_utilises: int
    arret: Literal["reponse_finale", "max_tours"]


# ---------- /guide (RAG) ----------
class GuideRequete(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    k: int = Field(default=3, ge=1, le=5)


class Passage(BaseModel):
    source: str
    score: float
    texte: str


class GuideReponse(BaseModel):
    reponse: str
    sources: list[str]
    passages: list[Passage]
    decision: Literal["repondre", "je_ne_sais_pas"]


# ---------- /photo ----------
class PhotoReponse(BaseModel):
    nom_fichier: str
    type_reel: Literal["image/png", "image/jpeg"]
    taille_octets: int
    largeur: int | None
    hauteur: int | None
