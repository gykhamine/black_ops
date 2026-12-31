# Black Ops : ce qui manque pour servir Serena et l'agent

Base lue : `black_ops_canaux.zip`, `gscode_v238_logs_services.zip`, `agentgy_univers__3_.zip` (29 décembre 2026).

## 0. Constat

Black Ops n'a **pas encore de modèle qui produit du code**. Sur 6 demandes types (client serena), 5 passent
après correction, grâce à des règles en lecture seule et à quelques synonymes. « Écrire une fonction » reste refusé.
Ces 6 demandes ont servi à la correction : ce n'est pas une mesure de généralisation.

## 1. Le point dur de la vision

Une armée de petits modèles est faisable. Une armée de **classifieurs** (arbre, forêt, boosting, TF-IDF) ne suffit pas :
elle choisit dans une liste, elle n'écrit pas de code nouveau, n'explique pas, ne traduit pas.

Il manque des **petits générateurs neuronaux**. Ordres de grandeur à vérifier sur votre machine :

| Rôle | Taille visée | Chargement |
|---|---|---|
| Router, classer, choisir une action | < 1 à 5 M paramètres | toujours en mémoire |
| Comprendre la demande (intention, arguments, références) | 10 à 50 M | à la demande |
| Planifier (suite d'étapes) | 30 à 100 M | à la demande |
| Écrire du Python | 100 à 300 M, int8 | un seul à la fois |
| Écrire du texte français (expliquer, traduire) | 100 à 300 M, int8 | un seul à la fois |

Sous 500 Mo de RAM, les gros ne cohabitent pas. Ne promettez pas le niveau de Claude : visez un agent
très fiable sur **votre** environnement. Sans générateur, tout ce qui est hors catalogue restera refusé.

## 2. Bloquants immédiats

- [x] **Jetons.** Les appels sans en-tête depuis la machine sont acceptés (désactivable). Vrais clients : à essayer.
- [ ] **Modèle de demande.** `donnees/modeles/demande_actif.gy` est absent. Critère non atteint : 68 % sur 22 formulations inédites (référence 64 %, seuil exigé 90 %).
- [ ] **Modèles non branchés.** Les modèles `erreurs_*` et `binaires_*` sont entraînés mais aucun canal ne les appelle.
- [ ] **Audit trop fermé.** `open` est interdit : aucun code rendu ne peut lire ou écrire un fichier. Il faut des droits par action (lire, écrire, supprimer) à la place d'une liste de noms bannis.

## 3. Contrat avec les deux clients

### Serena
- [ ] Modification de bloc et de fichier (JSON attendu) : **refusé**.
- [ ] Génération de fichier et mode projet : **refusé**.
- [ ] Explication, analyse, traduction : **refusé**.
- [ ] Outils `read_file` et `write_file` : jamais appelés. Seul `bash` l'est.
- [ ] Recherche de modules et commandes : mots en commun seulement, sans synonymes ni traduction.
- [ ] Contrats d'extensions et de plugins : données présentes dans le socle, non vérifiés à la réponse.

### Agent
- [ ] `formule`, `dessiner`, `etendre`, `entrainer`, `executer` : **refusés**.
- [ ] Documents et sorties JSON : **refusés** (sauf l'appel structuré `creer_pdf`).
- [ ] Utiliser la liste des modules du bac à sable envoyée dans le prompt.
- [ ] Vérifier chaque script dans ce bac à sable avant de répondre.

### Troisième client
- [ ] `serena` et `agentgy` sont écrits en dur (authentification, exclusions, clés). Ajouter un fichier `clients.json` : nom, jeton, **profil suivi (`serena` ou `agent`)**, droits. Aucun troisième protocole.

## 4. Boucle agentique (le plus gros manque)

Aujourd'hui : une phrase → au plus un appel → le résultat brut est renvoyé et le tour est clos.

- [ ] **Planificateur** : découper en étapes (`orchestrateur/chantier.py` : `decouper` à coder).
- [ ] **Lecture du résultat** : réussi, échoué, incomplet ; choisir l'étape suivante.
- [ ] **Boucle** : observer → agir → vérifier → corriger, avec limite de tours et annulation.
- [ ] **Explorer avant d'écrire** : lire les fichiers, chercher les symboles, comprendre le projet.
- [ ] **Mémoire de session** : « ce fichier », « le service d'avant », ce qui a déjà été tenté.
- [ ] **Demander** quand une information manque, au lieu de refuser.
- [ ] **Réponse finale** en français : ce qui a été fait, vérifié, et ce qui reste.

## 5. L'armée de modèles

- [ ] Registre chargé à la demande, déchargement, budget de RAM mesuré (`/v1/health` renvoie des zéros).
- [ ] Routeur appris : la clé est aujourd'hui toujours `*.creer_pdf`.
- [ ] Pointeur et inférence contrainte (`moteur/pointeur.py`, `moteur/inference.py` : `NotImplementedError`).
- [ ] Constructeur de classes (`orchestrateur/constructeurs.py`).
- [ ] Protocole entre modèles : un format commun (intention, plan, code, verdict, confiance).
- [ ] Arbitrage : vérificateur séparé du générateur, second essai, puis abstention.
- [ ] Détection de lacune → données → entraînement → évaluation → activation. `donnees/non_servies.jsonl` n'alimente rien automatiquement.
- [ ] Routes admin `entrainer`, `affiner`, `activer`, `retour`, `supprimer` : réponse 501.
- [ ] Toile hachée des modèles (section 22.4 du cahier) et liste réelle dans `/v1/competences`.

## 6. Administration, système, environnement

La collecte existe (services, réseau, configurations, journaux, noyau, GNOME). Il manque la **compréhension**.

- [ ] Un **graphe de l'environnement** unique : paquet ↔ fichier ↔ service ↔ port ↔ configuration ↔ journal ↔ module Python.
- [ ] Questions en français répondues depuis ce graphe, avec la preuve (commande et sortie).
- [ ] Commandes avec **options et arguments** : savoir que `ss` existe ne suffit pas, il faut écrire `ss -ltnp`. Apprendre des pages de manuel et de `--help`.
- [ ] Enchaînements : tubes, redirections, scripts shell, `systemctl`, `journalctl`, `dnf` (lecture), `nmcli`, permissions.
- [ ] Diagnostic : symptôme → hypothèses → vérifications → cause → réparation → contrôle. Aujourd'hui : des règles, limitées aux services d'exercice.
- [ ] Refus SELinux, Polkit, pare-feu, DNS : jamais provoqués (machine virtuelle requise).
- [ ] Fautes de dépendance et de mémoire : non écrites.
- [ ] Contrôle d'existence : chaque commande, option et import rendu doit figurer dans l'inventaire.
- [ ] Fraîcheur : réindexer après un changement de paquets ou de configuration.

## 7. Justesse et sécurité

- [ ] Vérifier le **résultat**, pas seulement la syntaxe (test généré, état avant/après).
- [ ] Bac à sable avec `bwrap` : non testé.
- [ ] Vous voulez Black Ops en root sans blocage. Gardez quand même la confirmation avant suppression, disque, comptes et pare-feu, plus un journal et un retour arrière : un petit modèle se trompe, et en root l'erreur est définitive.
- [ ] Traiter le contenu des fichiers et journaux comme des données, jamais comme des ordres.
- [ ] `donnees/` contient des informations de la machine : le garder hors des archives partagées.

## 8. Mesures à créer

- [ ] Banc fixe de demandes réelles des deux clients, jamais utilisé pour apprendre (au moins 50 par canal).
- [ ] Par canal : taux servi, taux correct après exécution, refus justifiés, temps, RAM maximale.
- [ ] Activation d'un modèle seulement s'il ne régresse pas contre la version active.
- [ ] Points faibles actuels sur cas inédits : motifs binaires 47 à 59 %, issue d'erreur 40 % (rapports livrés).

## 9. Ordre conseillé

1. Un aller-retour réel depuis Serena et l'agent.
2. Banc de mesure.
3. Commandes et administration en **lecture seule**, avec arguments (utile tout de suite).
4. Boucle agentique avec règles, avant tout nouveau modèle.
5. Modèle d'intention et de planification.
6. Un premier générateur : un seul format de l'agent, `formule(cible)`, vérifié en bac à sable.
7. Modification de blocs pour Serena.
8. Auto-entraînement, quand le banc protège des régressions.
