# AnnonceSûre — détection d'annonces de location suspectes

Projet de fin de module *Machine Learning appliqué* (L3 DSI).

Un site d'annonces de location reçoit beaucoup de fausses annonces : loyer trop bas, faux propriétaire « à l'étranger », avance demandée par Western Union... AnnonceSûre est une petite API qui lit une annonce et décide de la **publier**, de l'envoyer en **revue humaine**, de la **bloquer**, ou de **refuser** le texte s'il n'est pas une annonce de location.

## Installation

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Par défaut, `.env` utilise le **mode simulé** (`LLM_MODE=mock`), qui ne demande aucune clé.
Pour le **mode réel**, mettez `LLM_MODE=real` et renseignez `LLM_API_KEY`, `LLM_BASE_URL` et `LLM_MODEL` (n'importe quel fournisseur compatible OpenAI : Groq, OpenAI, Ollama...).

## Lancer l'API

```powershell
uvicorn app.main:app --reload
```

Ouvrez **http://127.0.0.1:8000/docs** pour tester toutes les routes de l'API.

| Route | Rôle |
|---|---|
| `GET /sante` | mode, seuil et `max_tours` utilisés |
| `POST /analyser` | verdict + niveau de risque + décision pour une annonce |
| `POST /agent` | assistant avec outils (prix du marché, téléphone signalé, guide, signalement) |
| `POST /guide` | RAG : réponse tirée du guide anti-arnaque, avec la source citée |
| `POST /photo` | photo du logement, validée par son contenu réel (413 / 415) |

## Lancer les mesures et les tests

```powershell
python eval/tout_lancer.py
```

```powershell
python -m pytest -q
```

Les sorties sont écrites dans `results/` (mesures, comparaison A/B, Recall@k, latence).
Ajoutez `--mode real` pour mesurer avec le vrai modèle.

## Comment le projet répond aux 6 points essentiels

| # | Point | Où |
|---|---|---|
| 1 | API + contrat Pydantic indépendant du fournisseur, mode simulé / réel, clé dans `.env` | `app/schemas.py`, `app/providers.py`, `.env.example` |
| 2 | Énumérations (`Verdict`, `Decision`), bornes (`niveau_risque` de 0 à 10, `confiance` de 0 à 1), règles métier qui décident à la place du modèle (paiement avant visite → bloquer ; prix < 40 % du marché → revue ; annonce incomplète → revue) | `app/schemas.py`, `app/analyse.py` |
| 3 | « Je ne sais pas » : confiance < seuil → revue humaine ; texte hors sujet → refus ; RAG sans passage pertinent → « je ne sais pas » | `app/analyse.py`, `app/main.py` |
| 4 | Agent : 4 outils décrits en JSON Schema, boucle limitée par `MAX_TOURS`, `signaler_annonce` refusé si l'utilisateur ne l'a pas demandé | `app/tools.py`, `app/agent.py` |
| 5 | 32 exemples annotés (faciles, difficiles, à refuser) + script de mesure | `data/jeu_test.jsonl`, `eval/evaluer.py` |
| 6 | Une seule variable changée : consigne A (courte) contre consigne B (détaillée), écart en nombre d'exemples | `app/prompts/`, `eval/comparer.py` |

**Bonus :** photo validée par ses octets (`/photo`), RAG avec source citée et Recall@k (`eval/evaluer_rag.py`), diagnostic de l'étape en échec pour chaque erreur (`eval/evaluer.py`), latence min / médiane / max sur 20 appels (`eval/latence.py`).

## Scénario de démonstration (soutenance)

Sur `/docs`, appelez `POST /analyser` avec chacun de ces textes :

1. **Cas réussi** : `S+2 à Ariana, 900 DT, visite le samedi avec le propriétaire, contrat de bail` → `publier`
2. **Cas bloqué par une règle métier** : `Joli S+3 à Ariana, visite possible, contrat de bail, caution par Western Union` → `bloquer` (`etape_decision = regle_paiement`)
3. **Cas envoyé en revue** : `S+2 à Tunis 1000 DT, urgent, visite possible` → `revue_humaine` en mode simulé (confiance 0.38 < seuil 0.60). `Logement à louer, me contacter pour plus d'informations.` → `revue_humaine` par la règle « annonce incomplète »
4. **Cas refusé** : `Je vends ma voiture Clio 2015` → `refus`
5. **Erreurs gérées** :
   - `abc` → 422 (texte trop court)
   - `annonce test [[panne]]` → 503 (étape `appel_modele`)
   - `annonce test [[json_casse]]` → 502 (étape `validation_sortie`)
   - `/photo` avec un faux `.png` → 415
6. **Agent** : `POST /agent` avec `Studio à Sousse 120 DT, contact 98111222. Signalez cette annonce` (3 outils appelés). Envoyez-le ensuite sans la phrase « Signalez cette annonce » : aucun signalement n'est fait.

Les marqueurs `[[panne]]` et `[[json_casse]]` n'existent qu'en mode simulé, pour montrer la gestion des erreurs.

## Structure

```
app/        main.py (API), schemas.py, providers.py (mock / réel), analyse.py (règles + seuil),
            agent.py, tools.py, rag.py, media.py, prompts/consigne_A.txt, consigne_B.txt
data/       jeu_test.jsonl, questions_guide.jsonl, guide/*.md, prix_marche.json, telephones_signales.json
eval/       evaluer.py, comparer.py, evaluer_rag.py, latence.py, tout_lancer.py
results/    sorties des scripts de mesure
tests/      test_api.py
FICHE.md    fiche d'une page
```
