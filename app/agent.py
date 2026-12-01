"""Boucle d'agent limitée par max_tours."""
import json

from app.config import settings
from app.providers import Fournisseur
from app.schemas import AgentReponse, EtapeAgent
from app.tools import OUTILS, executer

CONSIGNE_AGENT = (
    "Tu es l'assistant du support d'une boutique en ligne. Utilise les outils pour répondre. "
    "Réponds uniquement à partir des résultats des outils et cite la source FAQ entre crochets. "
    "Si l'information n'est pas trouvée, dis « je ne sais pas ». "
    "Ne crée jamais de ticket si le client ne l'a pas demandé explicitement."
)


def lancer_agent(fournisseur: Fournisseur, message: str, max_tours: int | None = None) -> AgentReponse:
    max_tours = max_tours or settings.max_tours
    messages = [{"role": "system", "content": CONSIGNE_AGENT}, {"role": "user", "content": message}]
    etapes, sources = [], []

    for tour in range(1, max_tours + 1):
        sortie = fournisseur.chat_outils(messages, OUTILS)
        if not sortie["tool_calls"]:
            return AgentReponse(reponse=sortie["content"] or "Je ne sais pas.", etapes=etapes,
                                sources=sources, tours_utilises=tour, arret="reponse_finale")
        messages.append({"role": "assistant", "content": sortie["content"], "tool_calls": sortie["tool_calls"]})
        for appel in sortie["tool_calls"]:
            resultat = executer(appel["name"], appel["arguments"], message)
            for p in resultat.get("passages", []):
                if p["source"] not in sources:
                    sources.append(p["source"])
            try:
                args = json.loads(appel["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {"brut": appel["arguments"]}
            etapes.append(EtapeAgent(tour=tour, outil=appel["name"], arguments=args, resultat=resultat))
            messages.append({"role": "tool", "tool_call_id": appel["id"], "name": appel["name"],
                             "content": json.dumps(resultat, ensure_ascii=False)})

    return AgentReponse(reponse=f"Arrêt : limite de {max_tours} tours atteinte sans réponse finale.",
                        etapes=etapes, sources=sources, tours_utilises=max_tours, arret="max_tours")
