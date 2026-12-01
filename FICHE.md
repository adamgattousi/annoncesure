# Fiche projet — AnnonceSûre

**Thème.** Détection d'annonces de location d'appartements suspectes. L'API lit une annonce et renvoie un verdict (`fiable`, `suspecte`, `arnaque` ou `hors_sujet`), un niveau de risque (de 0 à 10) et une confiance (de 0 à 1). Elle prend ensuite une décision : `publier`, `revue_humaine`, `bloquer` ou `refus`. Un agent à 4 outils aide l'utilisateur : prix du marché, téléphone signalé, guide anti-arnaque (RAG) et signalement (seulement sur demande explicite).

**Modèle réel :** `openai/gpt-oss-20b` via Groq. **Mode simulé :** modèle à indices, déterministe, sans clé.

**Règles métier (elles décident à la place du modèle).**
1. Si l'annonce demande un paiement avant la visite ou un moyen intraçable (Western Union, mandat cash, carte prépayée) → `bloquer`.
2. Si le loyer est inférieur à 40 % du prix moyen de la ville → `revue_humaine` obligatoire.
3. Si le modèle juge l'annonce « fiable » mais qu'il manque la ville, le type de logement ou le loyer → `revue_humaine`. C'est la règle de publication du guide.

La règle 3 a été ajoutée **après la mesure**. Sans elle, le modèle réel publiait deux annonces vagues (#23, #25) avec une confiance de 0,9.

## Mesures

32 exemples annotés : 12 faciles, 14 difficiles, 6 à refuser. Consigne B, seuil 0,60.

| Mesure | Réel, sans règle 3 | **Réel, avec règle 3** | Simulé, avec règle 3 |
|---|---|---|---|
| Décisions justes | 30/32 | **31/32 (97 %)** | 30/32 (94 %) |
| Erreurs graves (annonce douteuse publiée) | 2 | **0** | 0 |
| Envoyées en revue humaine | 6 | 9 | 10 |

- **Latence** sur 20 appels (modèle réel) : minimum 495 ms, médiane 2 201 ms, maximum 9 768 ms.
- **RAG** (14 questions dont la source est connue + 3 hors guide) : Recall@1 = 11/14 (79 %), Recall@3 = 12/14 (86 %). Le système dit « je ne sais pas » pour 2 des 3 questions hors guide.

## Comparaison (une seule variable : la consigne)

Même modèle, même seuil, mêmes règles et même jeu de test.

| | Consigne A (courte) | Consigne B (détaillée, avec exemples) | Écart |
|---|---|---|---|
| Modèle réel | 23/32 | 30/32 | **+7 exemples** (8 corrigés, 1 cassé : #26) |
| Mode simulé | 23/32 | 30/32 | **+7 exemples** (7 corrigés, 0 cassé) |

Avec la consigne A, le modèle réel n'arrive pas à refuser les textes hors sujet (#13, #14, #16, #17, #18) et ne bloque pas #27. Sur #8, la consigne A a produit une erreur 400 du fournisseur (un JSON refusé). Cette erreur est gérée et le diagnostic indique l'étape `appel_modele`.

## Seuil retenu : 0,60, et pourquoi

| Seuil | 0,0 à 0,3 | 0,4 à 0,7 | 0,8 à 0,9 |
|---|---|---|---|
| Simulé : décisions justes / en revue | 30 / 9 | **30 / 10** | 24 / **16** |
| Réel : décisions justes / en revue | 31 / 9 | **31 / 9** | 31 / 9 |

- **Au-dessus de 0,7 :** dans le mode simulé, six annonces correctes partent en revue pour rien (de 10 à 16 annonces en revue).
- **Sur le modèle réel :** la confiance annoncée est presque toujours de 0,6 ou plus, même quand il se trompe. Le seuil ne change donc rien sur ce jeu de test, et ce sont les règles qui rattrapent les erreurs.
- **Conclusion :** on garde 0,60, au milieu de la zone sans coût (de 0,4 à 0,7). Ce seuil sert de filet de sécurité pour les cas que les règles ne couvrent pas, sans surcharger les modérateurs.

## Diagnostic des échecs (modèle réel, avec règle 3)

- **#24** (« S+2 à Bizerte 700 DT, urgent car départ, mais visite possible... ») : étape *classification*. Le mot « urgent » fait répondre `suspecte` au modèle alors que l'annonce est correcte. L'erreur n'est pas grave : l'annonce part en revue humaine, elle n'est pas publiée.

**Limite observée :** avec la température à 0, le modèle réel n'est pas parfaitement reproductible. Par exemple, la consigne B a obtenu 31/32 dans une exécution et 30/32 dans une autre. Les sorties complètes sont dans `results/`.
