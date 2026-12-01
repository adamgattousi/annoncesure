"""RAG simple : recherche TF-IDF (Python pur) dans les documents du guide anti-arnaque.

Chaque document data/guide/*.md est découpé en sections « ## ».
La source citée a la forme  fichier.md#titre-de-section.
"""
import math
import re
from collections import Counter
from functools import lru_cache

from app.config import DATA_DIR
from app.providers import normaliser

MOTS_VIDES = set("""le la les un une des de du d l et ou a au aux en dans sur pour par avec sans
ce cet cette ces mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs je tu il elle on nous
vous ils elles me te se ne pas plus est sont suis etre ai as avez ont qui que quoi dont y
si comment quel quelle quels quelles est-ce puis-je peut peux faire fait""".split())

SEUIL_PERTINENCE = 0.12  # en dessous : "je ne sais pas"


def tokens(texte: str) -> list[str]:
    mots = re.findall(r"[a-z0-9]+", normaliser(texte))
    # racinisation très simple : on coupe le pluriel / quelques terminaisons
    sortie = []
    for m in mots:
        if m in MOTS_VIDES or len(m) < 2:
            continue
        for suffixe in ("ements", "ement", "ations", "ation", "es", "s"):
            if len(m) > len(suffixe) + 3 and m.endswith(suffixe):
                m = m[: -len(suffixe)]
                break
        sortie.append(m)
    return sortie


@lru_cache(maxsize=1)
def index():
    passages = []
    for fichier in sorted((DATA_DIR / "guide").glob("*.md")):
        texte = fichier.read_text(encoding="utf-8")
        for bloc in re.split(r"\n(?=## )", texte):
            if not bloc.startswith("## "):
                continue
            titre, _, corps = bloc.partition("\n")
            titre = titre[3:].strip()
            ancre = re.sub(r"[^a-z0-9]+", "-", normaliser(titre)).strip("-")
            passages.append({"source": f"{fichier.name}#{ancre}", "texte": corps.strip(),
                             "toks": Counter(tokens(titre + " " + titre + " " + corps))})
    n = len(passages)
    df = Counter(t for p in passages for t in p["toks"])
    idf = {t: math.log((1 + n) / (1 + d)) + 1 for t, d in df.items()}
    for p in passages:
        vec = {t: c * idf[t] for t, c in p["toks"].items()}
        norme = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        p["vec"] = {t: v / norme for t, v in vec.items()}
    return passages, idf


def rechercher(question: str, k: int = 3) -> list[dict]:
    passages, idf = index()
    q = Counter(tokens(question))
    vec = {t: c * idf.get(t, 0.0) for t, c in q.items()}
    norme = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    resultats = []
    for p in passages:
        score = sum(v / norme * p["vec"].get(t, 0.0) for t, v in vec.items())
        resultats.append({"source": p["source"], "score": round(score, 3), "texte": p["texte"]})
    resultats.sort(key=lambda r: r["score"], reverse=True)
    return [r for r in resultats[:k] if r["score"] > 0]
