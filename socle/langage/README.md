# Dataset multilingue : demande -> action

Une ligne JSON par phrase dans `demandes.jsonl` :

    {"action":"py:os.mkdir","langue":"sw","jeu":"train","texte":"..."}

- `action` : une action servie (`moteur.systeme.servibles()`) ou `hors_liste`.
- `langue` : code libre ; une nouvelle langue n'exige aucun changement de code.
- `jeu` : `train` ou `test`. Une phrase ne doit pas figurer dans les deux.
- Les valeurs (noms de fichiers, dossiers) vont entre guillemets : `'a.txt'`.

Vérifier puis entraîner :

    python3 -m entrainement.modele_langage            # candidat et scores par langue
    python3 -m entrainement.modele_langage --activer

Activation : chaque langue doit avoir au moins 10 phrases de test et 90 % d'exactitude,
sans suppression choisie à tort. Les exemples fournis (3 tests par action) ne suffisent pas.
Les phrases françaises déjà dans le projet sont ajoutées automatiquement.

Limites : l'ordre source/destination (« vers B, copie A ») et le découpage en étapes
(« puis ») ne sont reconnus qu'en français. Dans les autres langues, dire la source d'abord
et une seule action par phrase.
