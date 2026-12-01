"""Latence mesurée de bout en bout sur 20 appels à POST /analyser : minimum, médiane, maximum.
    python eval/latence.py
"""
import os
import statistics
import time

from commun import arguments, charger_jsonl, ecrire

args = arguments(__doc__)
if args.mode:
    os.environ["LLM_MODE"] = args.mode

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402

if args.mode:
    settings.mode = args.mode

N = 20


def main() -> None:
    client = TestClient(app)
    textes = [ex["texte"] for ex in charger_jsonl("jeu_test.jsonl")][:N]
    durees, codes = [], []
    for texte in textes:
        debut = time.perf_counter()
        r = client.post("/analyser", json={"texte": texte})
        durees.append((time.perf_counter() - debut) * 1000)
        codes.append(r.status_code)
    L = [f"=== Latence POST /analyser — mode {settings.mode}, {N} appels ===",
         f"minimum : {min(durees):.1f} ms",
         f"médiane : {statistics.median(durees):.1f} ms",
         f"maximum : {max(durees):.1f} ms",
         f"codes HTTP : {sorted(set(codes))}"]
    ecrire(f"latence_{settings.mode}.txt", L)


if __name__ == "__main__":
    main()
