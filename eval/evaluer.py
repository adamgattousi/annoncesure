"""Mesure sur le jeu de test annoté + balayage du seuil + diagnostic des échecs.

    python eval/evaluer.py            (mode du .env)
    python eval/evaluer.py --mode real
"""
from collections import Counter

from commun import arguments, ecrire, executer_jeu, get_fournisseur

from app.config import settings

GRAVES = {("publier", "bloquer"), ("publier", "revue_humaine")}  # (prédit, attendu) : une arnaque publiée


def resume(resultats: list[dict]) -> dict:
    n = len(resultats)
    ok = sum(r["resultat"]["ok"] for r in resultats)
    graves = sum((r["resultat"].get("decision"), r["decision_attendue"]) in GRAVES for r in resultats)
    revues = sum(r["resultat"].get("decision") == "revue_humaine" for r in resultats)
    return {"n": n, "ok": ok, "graves": graves, "revues": revues,
            "verdict_ok": sum(r["resultat"]["verdict_ok"] for r in resultats)}


def main() -> None:
    args = arguments(__doc__)
    fournisseur = get_fournisseur(args.mode)
    seuil = settings.seuil_confiance if args.seuil is None else args.seuil
    resultats = executer_jeu(fournisseur, args.consigne, seuil)
    s = resume(resultats)
    L = [f"=== Mesure AnnonceSûre — mode {fournisseur.nom} ({fournisseur.modele}), consigne {args.consigne}, "
         f"seuil {seuil:.2f} ===",
         f"Exemples : {s['n']}",
         f"Exactitude de la DÉCISION : {s['ok']}/{s['n']} = {s['ok'] / s['n']:.0%}",
         f"Exactitude du VERDICT     : {s['verdict_ok']}/{s['n']} = {s['verdict_ok'] / s['n']:.0%}",
         f"Erreurs graves (annonce douteuse PUBLIÉE) : {s['graves']}",
         f"Envoyés en revue humaine : {s['revues']}",
         "", "Par type d'exemple :"]
    for t in ("facile", "difficile", "a_refuser"):
        sous = [r for r in resultats if r["type"] == t]
        ok = sum(r["resultat"]["ok"] for r in sous)
        L.append(f"  {t:<10} {ok}/{len(sous)}")

    L += ["", "Étape qui a fixé la décision :"]
    for etape, nb in Counter(r["resultat"].get("etape_decision", "erreur") for r in resultats).most_common():
        L.append(f"  {etape:<18} {nb}")

    L += ["", "Diagnostic des échecs (quelle étape a échoué) :"]
    echecs = [r for r in resultats if not r["resultat"]["ok"]]
    for r in echecs:
        res = r["resultat"]
        L.append(f"  #{r['id']:>2} [{r['type']}] attendu {r['decision_attendue']}/{r['verdict_attendu']} -> "
                 f"obtenu {res.get('decision')}/{res.get('verdict')} (conf {res.get('confiance')}) : "
                 f"{res['diagnostic']}")
    if not echecs:
        L.append("  aucun échec")

    L += ["", "Balayage du seuil (même jeu, même consigne) :",
          "  seuil | décisions justes | erreurs graves | en revue humaine"]
    for i in range(0, 10):
        seuil_test = round(0.1 * i, 1)
        st = resume(executer_jeu(fournisseur, args.consigne, seuil_test))
        marque = "  <- retenu" if abs(seuil_test - seuil) < 1e-9 else ""
        L.append(f"  {seuil_test:.1f}   | {st['ok']:>2}/{st['n']}            | {st['graves']:>2}             | "
                 f"{st['revues']:>2}{marque}")
    ecrire(f"mesures_{fournisseur.nom}.txt", L)


if __name__ == "__main__":
    main()
