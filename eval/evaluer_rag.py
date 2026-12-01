"""Mesure de la recherche (RAG) : Recall@1 et Recall@3 sur des questions annotées,
et vérification du « je ne sais pas » sur des questions hors guide.
    python eval/evaluer_rag.py
"""
from commun import charger_jsonl, ecrire

from app.rag import SEUIL_PERTINENCE, rechercher


def main() -> None:
    questions = charger_jsonl("questions_guide.jsonl")
    dans_guide = [q for q in questions if q["source_attendue"]]
    hors_guide = [q for q in questions if not q["source_attendue"]]
    L = [f"=== Mesure de la recherche — {len(dans_guide)} questions avec source, "
         f"{len(hors_guide)} hors guide ==="]
    for k in (1, 3):
        trouves = sum(q["source_attendue"] in [p["source"] for p in rechercher(q["question"], k)]
                      for q in dans_guide)
        L.append(f"Recall@{k} : {trouves}/{len(dans_guide)} = {trouves / len(dans_guide):.0%}")

    L += ["", "Questions manquées au rang 1 :"]
    for q in dans_guide:
        top = rechercher(q["question"], 3)
        if not top or top[0]["source"] != q["source_attendue"]:
            L.append(f"  « {q['question']} » attendu {q['source_attendue']} -> obtenu "
                     f"{[p['source'] for p in top]}")

    abst = 0
    L += ["", f"Abstention (« je ne sais pas » si meilleur score < {SEUIL_PERTINENCE}) :"]
    for q in hors_guide:
        top = rechercher(q["question"], 1)
        score = top[0]["score"] if top else 0.0
        abstient = score < SEUIL_PERTINENCE
        abst += abstient
        L.append(f"  « {q['question']} » score {score:.3f} -> {'je ne sais pas' if abstient else 'répond (erreur)'}")
    L.append(f"Abstentions correctes : {abst}/{len(hors_guide)}")
    ecrire("mesures_rag.txt", L)


if __name__ == "__main__":
    main()
