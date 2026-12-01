"""Outils de l'agent : description en JSON Schema + validation Pydantic + implémentation."""
import json
import re

from pydantic import BaseModel, Field, ValidationError

from app.config import DATA_DIR
from app.providers import normaliser
from app.rag import rechercher

VILLES = ["tunis", "ariana", "la marsa", "ben arous", "sousse", "sfax", "nabeul", "monastir", "bizerte"]
TYPES = ["studio", "s+1", "s+2", "s+3", "s+4"]

# ------------------------------------------------ descriptions JSON Schema
OUTILS = [
    {
        "name": "prix_marche",
        "description": "Donne le loyer mensuel moyen (en DT) d'un type de logement dans une ville. "
                       "Sert à repérer un prix anormalement bas. Lecture seule.",
        "parameters": {
            "type": "object",
            "properties": {
                "ville": {"type": "string", "enum": VILLES},
                "type_logement": {"type": "string", "enum": TYPES},
            },
            "required": ["ville", "type_logement"],
            "additionalProperties": False,
        },
    },
    {
        "name": "verifier_telephone",
        "description": "Vérifie si un numéro de téléphone tunisien (8 chiffres) a déjà été signalé "
                       "pour arnaque. Lecture seule.",
        "parameters": {
            "type": "object",
            "properties": {"numero": {"type": "string", "pattern": "^[0-9]{8}$"}},
            "required": ["numero"],
            "additionalProperties": False,
        },
    },
    {
        "name": "chercher_guide",
        "description": "Cherche dans le guide anti-arnaque du site (signaux d'alerte, paiement, visite, "
                       "contrat, que faire si victime). Renvoie des passages avec leur source.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "minLength": 3, "maxLength": 300},
                "k": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
            },
            "required": ["question"],
            "additionalProperties": False,
        },
    },
    {
        "name": "signaler_annonce",
        "description": "Envoie un signalement aux modérateurs. ACTION : à utiliser UNIQUEMENT si "
                       "l'utilisateur demande explicitement de signaler l'annonce.",
        "parameters": {
            "type": "object",
            "properties": {
                "motif": {"type": "string", "minLength": 3, "maxLength": 100},
                "extrait": {"type": "string", "minLength": 5, "maxLength": 300},
            },
            "required": ["motif", "extrait"],
            "additionalProperties": False,
        },
    },
]


# ------------------------------------------------ validation des arguments
class ArgsPrix(BaseModel, extra="forbid"):
    ville: str
    type_logement: str


class ArgsTelephone(BaseModel, extra="forbid"):
    numero: str = Field(pattern=r"^[0-9]{8}$")


class ArgsGuide(BaseModel, extra="forbid"):
    question: str = Field(min_length=3, max_length=300)
    k: int = Field(default=2, ge=1, le=3)


class ArgsSignalement(BaseModel, extra="forbid"):
    motif: str = Field(min_length=3, max_length=100)
    extrait: str = Field(min_length=5, max_length=300)


SIGNALEMENTS: list[dict] = []  # « base » en mémoire


def _json(nom: str) -> dict:
    return json.loads((DATA_DIR / nom).read_text(encoding="utf-8"))


def prix_moyen(ville: str, type_logement: str) -> int | None:
    return _json("prix_marche.json").get(ville, {}).get(type_logement)


def extraire_logement(texte: str) -> dict | None:
    """Repère ville, type de logement et prix dans un texte libre (None si ville ou type absents)."""
    t = normaliser(texte)
    ville = next((v for v in VILLES if re.search(rf"\b{v}\b", t)), None)
    m_type = re.search(r"\bstudio\b|\bs\s?\+\s?([1-4])\b", t)
    if not ville or not m_type:
        return None
    type_logement = "studio" if m_type.group(0) == "studio" else f"s+{m_type.group(1)}"
    m_prix = re.search(r"(\d[\d\s.]{1,6}?)\s*(?:dt|tnd|dinars?)\b", t)
    prix = int(re.sub(r"\D", "", m_prix.group(1))) if m_prix else None
    return {"ville": ville, "type_logement": type_logement, "prix": prix}


def demande_explicite_de_signalement(message_utilisateur: str) -> bool:
    return bool(re.search(r"(signale|signaler|signalez).{0,25}annonce", normaliser(message_utilisateur)))


def executer(nom: str, arguments_json: str, message_utilisateur: str) -> dict:
    """Exécute un outil. Toute erreur est renvoyée au modèle sous la forme {"erreur": ...}."""
    try:
        args = json.loads(arguments_json or "{}")
    except json.JSONDecodeError:
        return {"erreur": "arguments JSON illisibles"}
    try:
        if nom == "prix_marche":
            a = ArgsPrix(**args)
            moyen = prix_moyen(a.ville, a.type_logement)
            if moyen is None:
                return {"erreur": f"pas de donnée pour {a.type_logement} à {a.ville}"}
            res = {"ville": a.ville, "type_logement": a.type_logement, "prix_moyen": moyen}
            logement = extraire_logement(message_utilisateur)
            if logement and logement["prix"]:
                res.update(prix_annonce=logement["prix"], ratio=round(logement["prix"] / moyen, 2))
            return res
        if nom == "verifier_telephone":
            a = ArgsTelephone(**args)
            nb = _json("telephones_signales.json").get(a.numero, 0)
            return {"numero": a.numero, "signale": nb > 0, "signalements": nb}
        if nom == "chercher_guide":
            a = ArgsGuide(**args)
            return {"passages": rechercher(a.question, a.k)}
        if nom == "signaler_annonce":
            # Garde-fou : aucune action non demandée par l'utilisateur.
            if not demande_explicite_de_signalement(message_utilisateur):
                return {"erreur": "action non demandée par l'utilisateur : signalement refusé"}
            a = ArgsSignalement(**args)
            signalement = {"id_signalement": f"S-{len(SIGNALEMENTS) + 1:03d}", "motif": a.motif}
            SIGNALEMENTS.append(signalement)
            return signalement
        return {"erreur": f"outil inconnu : {nom}"}
    except ValidationError as e:
        return {"erreur": f"arguments invalides : {e.errors()[0]['msg']}"}
