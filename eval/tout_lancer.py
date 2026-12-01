"""Lance toutes les mesures et écrit les sorties dans results/.
    python eval/tout_lancer.py            (mode du .env, mock par défaut)
    python eval/tout_lancer.py --mode real
"""
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
for script in ("evaluer.py", "comparer.py", "evaluer_rag.py", "latence.py"):
    print(f"\n########## {script} ##########")
    subprocess.run([sys.executable, str(ICI / script), *sys.argv[1:]], check=True)
