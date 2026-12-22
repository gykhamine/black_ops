# Modules repris de l'agent Agentgy (sans base ni modèles Django)

- commun/        : i18n et catalogues fr/en (nécessaire aux trois autres)
- entrainement/  : IA/ (entraînement, inférence, format .gy) et moteurs d'apprentissage
- spark/         : gyspark, spark_config, spark_moments, spark_service
- agent/         : autres modules autonomes de l'agent

Utilisation : ajouter à sys.path `commun` et les dossiers voulus. Les dossiers `engine/`
n'ont pas de __init__.py : Python les réunit en un seul paquet.
entrainement/ peut appeler agent/ (statistiques, etc.) : ajouter aussi agent/.

JAX/flax/optax sont facultatifs (sans eux : scikit-learn et NumPy).
Seule retouche : commun/engine/i18n.py fonctionne aussi sans Django.

Non repris (dépendent de Django) : spark_entrainement, spark_forets, spark_distribution,
spark_taches, spark_tunnel, spark_modeles, spark_inference, spark_quantiles, spark_descriptives.

Datasets : python3 -m entrainement.datasets_agentgy

## Datasets cibles (code attendu par l'agent)

python3 -m entrainement.datasets_cibles → socle/agentgy/cibles/ (+ eval/) :
les sept canaux (script, document, formule, graphique, ontologie, modèle d'IA, tâche) et les statistiques,
demandes en français et en anglais.
"verifie": false = le code passe les contrôles mais n'a pas produit de résultat ici
(bibliothèque absente comme statsmodels, ou données d'essai inadaptées).
exemples/ : exemples officiels de l'agent, copiés tels quels.

python3 -m entrainement.datasets_blocs_agent /chemin/agentgy → socle/agentgy/blocs/ :
tout le code de l'agent, bloc par bloc (ontologie comprise), non exécuté.
