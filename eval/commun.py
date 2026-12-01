"""Fonctions partagées par les scripts de mesure."""
import argparse
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.stdout.reconfigure(encoding="utf-8")

from app.analyse import ErreurFormat, appeler_modele, decider  # noqa: E402
from app.providers import ErreurFournisseur, get_fournisseur, lire_consigne  # noqa: E402

RESULTATS = RACINE / "results"
RESULTATS.mkdir(exist_ok=True)


def arguments(description: str) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--mode", choices=["mock", "real"], default=None, help="par défaut : LLM_MODE du .env")
    p.add_argument("--seuil", type=float, default=None, help="par défaut : SEUIL_CONFIANCE du .env")
    p.add_argument("--consigne", choices=["A", "B"], default="B")
    return p.parse_args()


def charger_jsonl(nom: str) -> list[dict]:
    with open(RACINE / "data" / nom, encoding="utf-8") as f:
        return [json.loads(ligne) for ligne in f if ligne.strip()]


def diagnostic(exemple: dict, r: dict) -> str:
    """Dit quelle étape a échoué pour un exemple mal traité."""
    if "erreur" in r:
        return r["erreur"]  # appel_modele ou validation_sortie
    if r["decision"] == exemple["decision_attendue"]:
        return "ok"
    if r["etape_decision"] in ("regle_paiement", "regle_prix", "regle_incomplete"):
        return f"règle métier ({r['etape_decision']}) déclenchée à tort"
    if r["etape_decision"] == "seuil":
        if r["verdict"] == exemple["verdict_attendu"]:
            return "seuil : bon verdict mais confiance trop basse (revue inutile)"
        return "classification (modèle) : mauvais verdict, rattrapé par la revue humaine"
    if r["verdict"] != exemple["verdict_attendu"]:
        return "classification (modèle) : mauvais verdict, aucune règle ni seuil ne l'a rattrapé"
    return "décision : bon verdict mais mauvaise décision"


_CACHE: dict = {}


def sorties_modele(fournisseur, consigne: str) -> list:
    """Appelle le modèle UNE fois par exemple (résultat mis en cache).

    Le balayage du seuil réutilise ces sorties : seule l'étape de décision change,
    ce qui évite des centaines d'appels payants au vrai modèle.
    """
    cle = (fournisseur.nom, fournisseur.modele, consigne)
    if cle not in _CACHE:
        sorties = []
        for ex in charger_jsonl("jeu_test.jsonl"):
            try:
                sorties.append(appeler_modele(fournisseur, lire_consigne(consigne), ex["texte"]))
            except ErreurFournisseur as e:
                sorties.append({"erreur": "étape appel_modele : " + str(e)})
            except ErreurFormat as e:
                sorties.append({"erreur": "étape validation_sortie : " + str(e)})
        _CACHE[cle] = sorties
    return _CACHE[cle]


def executer_jeu(fournisseur, consigne: str, seuil: float) -> list[dict]:
    resultats = []
    for ex, sortie in zip(charger_jsonl("jeu_test.jsonl"), sorties_modele(fournisseur, consigne)):
        if isinstance(sortie, dict):
            r = dict(sortie)
        else:
            verdict, risque, decision, etape, raisons = decider(sortie, ex["texte"], seuil)
            r = {"verdict": verdict.value, "niveau_risque": risque, "confiance": sortie.confiance,
                 "decision": decision.value, "etape_decision": etape, "raisons": raisons}
        r["diagnostic"] = diagnostic(ex, r)
        r["ok"] = r["diagnostic"] == "ok"
        r["verdict_ok"] = r.get("verdict") == ex["verdict_attendu"]
        resultats.append({**ex, "resultat": r})
    return resultats


def ecrire(nom: str, lignes: list[str]) -> None:
    texte = "\n".join(lignes)
    print(texte)
    (RESULTATS / nom).write_text(texte + "\n", encoding="utf-8")
