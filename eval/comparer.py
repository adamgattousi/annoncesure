"""Comparaison en changeant UNE seule variable : la consigne (A courte vs B détaillée).

Même modèle, même seuil, même jeu de test. L'écart est exprimé en nombre d'exemples.
    python eval/comparer.py
"""
from commun import arguments, ecrire, executer_jeu, get_fournisseur

from app.config import settings


def main() -> None:
    args = arguments(__doc__)
    fournisseur = get_fournisseur(args.mode)
    seuil = settings.seuil_confiance if args.seuil is None else args.seuil
    a = executer_jeu(fournisseur, "A", seuil)
    b = executer_jeu(fournisseur, "B", seuil)
    n = len(a)
    ok_a = sum(r["resultat"]["ok"] for r in a)
    ok_b = sum(r["resultat"]["ok"] for r in b)
    v_a = sum(r["resultat"]["verdict_ok"] for r in a)
    v_b = sum(r["resultat"]["verdict_ok"] for r in b)
    corriges = [ra["id"] for ra, rb in zip(a, b) if not ra["resultat"]["ok"] and rb["resultat"]["ok"]]
    casses = [ra["id"] for ra, rb in zip(a, b) if ra["resultat"]["ok"] and not rb["resultat"]["ok"]]

    L = [f"=== Comparaison consigne A vs consigne B — mode {fournisseur.nom} ({fournisseur.modele}), "
         f"seuil {seuil:.2f} ===",
         "Variable changée : la consigne uniquement (modèle, seuil, règles et jeu de test identiques).",
         "",
         f"Décisions justes : A = {ok_a}/{n}   B = {ok_b}/{n}   écart = {ok_b - ok_a:+d} exemples",
         f"Verdicts justes  : A = {v_a}/{n}   B = {v_b}/{n}   écart = {v_b - v_a:+d} exemples",
         f"B corrige {len(corriges)} exemples par rapport à A : {corriges}",
         f"B casse   {len(casses)} exemples par rapport à A : {casses}",
         "",
         "Détail des exemples qui changent :"]
    for ra, rb in zip(a, b):
        if ra["resultat"]["ok"] != rb["resultat"]["ok"]:
            L.append(f"  #{ra['id']:>2} attendu {ra['decision_attendue']:<13} A -> {str(ra['resultat'].get('decision', ra['resultat'].get('erreur'))):<13} "
                     f"B -> {rb['resultat'].get('decision', rb['resultat'].get('erreur'))}")
    ecrire(f"comparaison_{fournisseur.nom}.txt", L)


if __name__ == "__main__":
    main()
