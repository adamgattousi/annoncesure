"""Analyse d'une annonce : appel du modèle -> validation -> règles métier -> décision."""
import json
import re
import time

from pydantic import ValidationError

from app.config import settings
from app.providers import Fournisseur, lire_consigne, normaliser
from app.schemas import AnalyseReponse, Decision, SortieModele, Verdict
from app.tools import extraire_logement, prix_moyen


class ErreurFormat(Exception):
    """Le modèle a renvoyé une sortie qui ne respecte pas le contrat SortieModele."""


def appeler_modele(fournisseur: Fournisseur, consigne: str, texte: str, essais: int = 2) -> SortieModele:
    """Appelle le modèle et valide sa sortie avec Pydantic (un nouvel essai si elle est invalide)."""
    derniere_erreur = ""
    for _ in range(essais):
        brut = fournisseur.analyser(consigne, texte)
        try:
            return SortieModele.model_validate(json.loads(brut))
        except (json.JSONDecodeError, ValidationError) as e:
            derniere_erreur = str(e).splitlines()[0]
    raise ErreurFormat(f"sortie du modèle invalide après {essais} essais : {derniere_erreur}")


# ------------------------------------------------------------ règles métier
# Règle 1 : demander de l'argent AVANT la visite, par un moyen intraçable = arnaque, toujours.
PAIEMENT_AVANT_VISITE = re.compile(
    r"western ?union|moneygram|mandat ?cash|carte(s)? prepayee|code(s)? de recharge"
    r"|(payer|paiement|virement|avance|acompte|envoyer l'argent|envoyez l'argent).{0,40}avant (la |toute )?visite"
)
# Règle 2 : un prix inférieur à 40 % du prix du marché doit être vérifié par un humain.
RATIO_PRIX_MIN = 0.4

DECISION_PAR_VERDICT = {
    Verdict.fiable: Decision.publier,
    Verdict.suspecte: Decision.revue_humaine,
    Verdict.arnaque: Decision.bloquer,
}


def decider(sortie: SortieModele, texte: str, seuil: float):
    """Les règles métier décident À LA PLACE du modèle quand elles s'appliquent.

    Ordre : règle paiement -> refus hors-sujet -> règle prix -> règle annonce incomplète -> seuil de confiance -> verdict du modèle.
    Renvoie (verdict, niveau_risque, decision, etape_decision, raisons).
    """
    t = normaliser(texte)
    verdict, risque, raisons = sortie.verdict, sortie.niveau_risque, []

    if PAIEMENT_AVANT_VISITE.search(t):
        raisons.append(f"règle métier : paiement demandé avant la visite / moyen intraçable -> arnaque "
                       f"(le modèle disait « {verdict.value} »)")
        return Verdict.arnaque, max(risque, 9), Decision.bloquer, "regle_paiement", raisons

    if verdict == Verdict.hors_sujet and sortie.confiance >= seuil:
        raisons.append("ce texte n'est pas une annonce de location : refus explicite")
        return verdict, 0, Decision.refus, "refus_hors_sujet", raisons

    logement = extraire_logement(texte)
    if logement and logement["prix"]:
        moyen = prix_moyen(logement["ville"], logement["type_logement"])
        if moyen and logement["prix"] < RATIO_PRIX_MIN * moyen:
            raisons.append(f"règle métier : prix {logement['prix']} DT < 40 % du prix moyen ({moyen} DT) "
                           f"-> vérification humaine obligatoire")
            if verdict == Verdict.fiable:
                verdict = Verdict.suspecte
            return verdict, max(risque, 6), Decision.revue_humaine, "regle_prix", raisons

    # Règle 3 : une annonce sans ville, type de logement ou loyer ne peut pas être publiée
    # automatiquement (règle de publication du guide), même si le modèle la juge fiable.
    if verdict == Verdict.fiable and not (logement and logement["prix"]):
        raisons.append("règle métier : annonce incomplète (ville, type de logement ou loyer manquant) "
                       "-> vérification humaine")
        return Verdict.suspecte, max(risque, 4), Decision.revue_humaine, "regle_incomplete", raisons

    if sortie.confiance < seuil:
        raisons.append(f"confiance {sortie.confiance:.2f} < seuil {seuil:.2f} -> je ne sais pas, revue humaine")
        return verdict, risque, Decision.revue_humaine, "seuil", raisons

    decision = DECISION_PAR_VERDICT.get(verdict, Decision.revue_humaine)
    raisons.append(f"confiance {sortie.confiance:.2f} >= seuil {seuil:.2f} -> on suit le verdict du modèle")
    return verdict, risque, decision, "modele", raisons


def analyser_annonce(fournisseur: Fournisseur, texte: str, consigne: str = "B",
                     seuil: float | None = None) -> AnalyseReponse:
    seuil = settings.seuil_confiance if seuil is None else seuil
    debut = time.perf_counter()
    sortie = appeler_modele(fournisseur, lire_consigne(consigne), texte)
    verdict, risque, decision, etape, raisons = decider(sortie, texte, seuil)
    return AnalyseReponse(
        verdict=verdict,
        niveau_risque=risque,
        confiance=sortie.confiance,
        resume=sortie.resume,
        decision=decision,
        etape_decision=etape,
        raisons=raisons,
        mode=fournisseur.nom,
        modele=fournisseur.modele,
        latence_ms=round((time.perf_counter() - debut) * 1000, 2),
    )
