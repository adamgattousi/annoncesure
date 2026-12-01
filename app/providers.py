"""Fournisseurs de modèle : mode simulé (mock) et mode réel (API compatible OpenAI).

Le reste de l'application ne parle qu'à l'interface `Fournisseur` :
changer de fournisseur ne change ni les contrats Pydantic ni l'API.
"""
import json
import re
import time
import unicodedata

import httpx

from app.config import PROMPTS_DIR, settings


class ErreurFournisseur(Exception):
    """Le modèle est injoignable, trop lent, ou la clé est absente."""


# ---------------------------------------------------------------- utilitaires
def normaliser(texte: str) -> str:
    """minuscules + suppression des accents (é -> e) pour comparer des mots."""
    texte = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    return "".join(c for c in texte if unicodedata.category(c) != "Mn")


def lire_lexique(consigne: str) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Le mode simulé « lit » la consigne : il extrait les indices de chaque verdict.

    Ainsi, changer la consigne (A -> B) change vraiment le comportement du mock,
    exactement comme cela changerait le comportement d'un vrai modèle.
    """
    verdicts, risques = {}, {}
    for ligne in consigne.splitlines():
        m = re.match(r"^([-*])\s*(\w+)\s*:\s*(.+)$", ligne.strip())
        if not m:
            continue
        mots = [normaliser(x.strip()) for x in m.group(3).split(",") if x.strip()]
        (verdicts if m.group(1) == "-" else risques)[m.group(2)] = mots
    return verdicts, risques


def compter_indices(texte_normalise: str, lexique: dict[str, list[str]]) -> dict[str, int]:
    """Compte les indices trouvés. Les expressions longues passent en premier et
    « consomment » le texte : « avant la visite » ne compte donc pas comme « visite »."""
    t = f" {texte_normalise} "
    scores = {cle: 0 for cle in lexique}
    tous = sorted(((mot, cle) for cle, mots in lexique.items() for mot in mots), key=lambda x: -len(x[0]))
    for mot, cle in tous:
        if mot in t:
            scores[cle] += 1
            t = t.replace(mot, " ")
    return scores


def lire_consigne(nom: str) -> str:
    return (PROMPTS_DIR / f"consigne_{nom}.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------- interface
class Fournisseur:
    nom = "abstrait"
    modele = "?"

    def analyser(self, consigne: str, texte: str) -> str:
        """Renvoie le texte brut (JSON attendu) produit par le modèle."""
        raise NotImplementedError

    def chat_outils(self, messages: list[dict], outils: list[dict]) -> dict:
        """Un tour d'agent. Renvoie {"content": str|None, "tool_calls": [{id, name, arguments}]}."""
        raise NotImplementedError


# ---------------------------------------------------------------- mode simulé
RISQUE_DE_BASE = {"fiable": 1, "suspecte": 5, "arnaque": 9, "hors_sujet": 0}


class FournisseurSimule(Fournisseur):
    """Modèle simulé, déterministe, sans clé : utile pour développer, tester et mesurer."""

    nom = "mock"
    modele = "mock-indices"

    def analyser(self, consigne: str, texte: str) -> str:
        if "[[panne]]" in texte:  # permet de démontrer une erreur gérée (503)
            raise ErreurFournisseur("panne simulée du fournisseur")
        if "[[json_casse]]" in texte:  # permet de démontrer une sortie invalide (502)
            return '{"verdict": "peut-etre", "niveau_risque": 42}'

        verdicts, risques = lire_lexique(consigne)
        t = normaliser(texte)
        scores = compter_indices(t, verdicts)
        total = sum(scores.values())
        if total == 0:
            # aucun indice : comme beaucoup de modèles, il répond « fiable » par défaut... mais sans confiance
            verdict, confiance = "fiable", 0.3
        else:
            verdict = max(scores, key=scores.get)
            meilleur = scores[verdict]
            confiance = (meilleur / total) * min(1.0, 0.5 + 0.25 * meilleur)

        indices_risque = compter_indices(t, risques)
        risque = RISQUE_DE_BASE[verdict]
        if indices_risque.get("eleve"):
            risque = max(risque, 8)
        elif indices_risque.get("faible") and verdict != "hors_sujet":
            risque = max(0, risque - 1)

        return json.dumps({
            "verdict": verdict,
            "niveau_risque": risque,
            "confiance": round(confiance, 2),
            "resume": texte.strip()[:150],
        }, ensure_ascii=False)

    def chat_outils(self, messages: list[dict], outils: list[dict]) -> dict:
        """Planificateur simulé : choisit un outil à la fois, puis rédige la réponse finale."""
        demande = next(m["content"] for m in messages if m["role"] == "user")
        if "[[panne]]" in demande:
            raise ErreurFournisseur("panne simulée du fournisseur")
        t = normaliser(demande)
        deja = {m.get("name") for m in messages if m["role"] == "tool"}
        n_appels = sum(1 for m in messages if m["role"] == "tool")

        def appel(nom: str, args: dict) -> dict:
            return {"content": None, "tool_calls": [{
                "id": f"appel_{n_appels + 1}", "name": nom, "arguments": json.dumps(args, ensure_ascii=False)}]}

        from app.tools import extraire_logement  # import local (évite un import circulaire)

        telephone = re.search(r"(?:\+216\s?)?\b\d{2}\s?\d{3}\s?\d{3}\b", demande)
        if telephone and "verifier_telephone" not in deja:
            return appel("verifier_telephone", {"numero": re.sub(r"\D", "", telephone.group(0))[-8:]})
        logement = extraire_logement(demande)
        if logement and "prix_marche" not in deja:
            return appel("prix_marche", {"ville": logement["ville"], "type_logement": logement["type_logement"]})
        if re.search(r"(signale|signaler|signalez).{0,25}annonce", t) and "signaler_annonce" not in deja:
            return appel("signaler_annonce", {"motif": "signalé par l'utilisateur", "extrait": demande[:200]})
        question = "?" in demande or re.search(r"\b(comment|quel|quelle|quels|pourquoi|combien|est-ce|dois-je|puis-je)\b", t)
        if question and "chercher_guide" not in deja and not logement:
            return appel("chercher_guide", {"question": demande[:300], "k": 2})

        # Plus d'outil utile : réponse finale construite uniquement à partir des résultats d'outils.
        morceaux = []
        for m in messages:
            if m["role"] != "tool":
                continue
            res = json.loads(m["content"])
            if "erreur" in res:
                morceaux.append(f"Impossible : {res['erreur']}.")
            elif m["name"] == "verifier_telephone":
                morceaux.append(f"Le numéro {res['numero']} a été signalé {res['signalements']} fois."
                                if res["signale"] else f"Le numéro {res['numero']} n'a jamais été signalé.")
            elif m["name"] == "prix_marche":
                morceaux.append(f"Prix moyen d'un {res['type_logement']} à {res['ville']} : {res['prix_moyen']} DT/mois.")
                if res.get("prix_annonce"):
                    morceaux.append(f"L'annonce est à {res['prix_annonce']} DT, soit {res['ratio']:.0%} du prix moyen.")
            elif m["name"] == "signaler_annonce":
                morceaux.append(f"Annonce signalée aux modérateurs (signalement {res['id_signalement']}).")
            elif m["name"] == "chercher_guide":
                if res["passages"]:
                    p = res["passages"][0]
                    morceaux.append(f"{p['texte']} [source : {p['source']}]")
                else:
                    morceaux.append("Je ne trouve pas cette information dans le guide, je ne sais pas.")
        if not morceaux:
            morceaux.append("Je ne sais pas traiter cette demande. Collez une annonce (ville, type, prix), "
                            "un numéro de téléphone à vérifier, ou posez une question sur les arnaques.")
        return {"content": " ".join(morceaux), "tool_calls": []}


# ---------------------------------------------------------------- mode réel
FORMAT_JSON = (
    "\n\nRéponds UNIQUEMENT avec un objet JSON de la forme : "
    '{"verdict": "<fiable|suspecte|arnaque|hors_sujet>", "niveau_risque": <entier de 0 à 10>, '
    '"confiance": <nombre entre 0 et 1>, "resume": "<une phrase, 200 caractères max>"}'
)


class FournisseurReel(Fournisseur):
    """Tout fournisseur compatible avec l'API Chat Completions d'OpenAI (Groq, OpenAI, Ollama...)."""

    nom = "real"

    def __init__(self) -> None:
        if not settings.api_key:
            raise ErreurFournisseur("LLM_API_KEY absente du fichier .env (mode réel)")
        self.modele = settings.model

    def _post(self, corps: dict) -> dict:
        try:
            for essai in range(4):  # quota du fournisseur dépassé (429) : on attend puis on réessaie
                r = httpx.post(
                    f"{settings.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.api_key}"},
                    json=corps,
                    timeout=settings.timeout_s,
                )
                if r.status_code != 429 or essai == 3:
                    break
                time.sleep(min(float(r.headers.get("retry-after", 2)), 20))
            r.raise_for_status()
            return r.json()["choices"][0]["message"]
        except httpx.TimeoutException as e:
            raise ErreurFournisseur(f"délai dépassé ({settings.timeout_s} s)") from e
        except httpx.HTTPStatusError as e:
            raise ErreurFournisseur(f"le fournisseur a répondu {e.response.status_code}") from e
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise ErreurFournisseur(f"appel impossible : {e}") from e

    def analyser(self, consigne: str, texte: str) -> str:
        message = self._post({
            "model": self.modele,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": consigne + FORMAT_JSON},
                {"role": "user", "content": texte},
            ],
        })
        return message.get("content") or ""

    def chat_outils(self, messages: list[dict], outils: list[dict]) -> dict:
        msgs = []  # conversion vers le format OpenAI
        for m in messages:
            if m["role"] == "tool":
                msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append({"role": "assistant", "content": m.get("content"), "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": c["arguments"]}} for c in m["tool_calls"]]})
            else:
                msgs.append({"role": m["role"], "content": m["content"]})
        message = self._post({
            "model": self.modele,
            "temperature": 0,
            "messages": msgs,
            "tools": [{"type": "function", "function": o} for o in outils],
        })
        appels = [{"id": c["id"], "name": c["function"]["name"], "arguments": c["function"]["arguments"]}
                  for c in (message.get("tool_calls") or [])]
        return {"content": message.get("content"), "tool_calls": appels}


def get_fournisseur(mode: str | None = None) -> Fournisseur:
    mode = (mode or settings.mode).lower()
    if mode == "real":
        return FournisseurReel()
    return FournisseurSimule()
