# État du plan (22 décembre 2026)

Mesures faites dans un conteneur de développement (Python 3.13, scikit-learn 1.9.1, sans jax ni bwrap),
pas sur votre machine. `donnees/` n'est pas livré : il se reconstruit chez vous.

## Commandes, dans l'ordre

    python3 -m unittest -v tests.test_collecte     # à lancer AVANT tout essai
    python3 -m collecte.statique shutil
    python3 -m collecte.bac_a_sable shutil os pathlib zipfile tarfile tempfile commandes
    python3 -m entrainement.modeles_systeme        # ajouter --activer pour activer
    python3 -m entrainement.modele_demande
    python3 -m collecte.contexte --journal
    python3 -m entrainement.continu                # --boucle 3600 pour continuer
    python3 -m collecte.base                       # exports CSV (--excel : openpyxl)

## Étapes

| Étape | État |
|---|---|
| 1 Base, introspection | Fait ; deux lancements donnent les mêmes lignes (test) |
| 2 Bac à sable | Fait ; les quatre points testés avec `unshare`. **bwrap : non testé** |
| 3 Essais | Fait ; 1140 essais, `autre` 0 % sur les modules Python, 3,2 % sur les commandes |
| 4 Prédire l'issue | Fait ; voir ci-dessous. Non activé par défaut |
| 5 Demande -> code | Câblé ; **critère non atteint** (68 % sur 22 formulations inédites, référence 64 %) |
| 6 Commandes, journaux, droits | Commandes et relevés faits ; **refus SELinux et Polkit non provoqués** (machine virtuelle requise) |
| 7 Apprentissage progressif | Cycle câblé ; « sans régression » n'est pas encore vérifié contre la version active |

## Étape 4 (chaque module mis à part à tour de rôle)

| | Exactitude | F1 macro | p95 |
|---|---|---|---|
| Règles | 67,9 % | 0,545 | |
| Arbre | 68,3 % | 0,638 | 0,5 ms |
| Forêt | 70,4 % | 0,663 | 51 ms |
| Boosting | 66,7 % | 0,630 | 4 ms |

La forêt passe le critère du plan, mais le gain est inégal : sur `commandes` mis à part elle fait 10 %
contre 39 % pour les règles, sur `tempfile` 43 % contre 86 %. Détail : `donnees/rapport_issue.json`.
La chaîne ne consulte pas encore ce modèle avant de rendre du code.

## Écarts au plan

- **Bac sans bwrap :** `collecte/bac_unshare.sh` prend le relais. Si aucun des deux ne fonctionne, rien n'est exécuté.
- **`/travail` :** mémoire temporaire (tmpfs), pas un dossier `$ESSAI` de la machine.
- **Limites :** `systemd-run` seulement si une session utilisateur existe ; sinon limites posées par `executer.py`
  (pas de limite sur le nombre de processus).
- **`train_slm_classifier` :** n'accepte que ses tâches fixes. L'étape 5 utilise `train_sklearn_lr`.
- **Activation de l'étape 5 :** 90 % d'exactitude exigés, en plus de battre la référence.
- **agentgy exécute la réponse :** pour lui, aucune suppression ni déplacement à partir d'une phrase.
- **Valeurs :** elles sont prises dans l'ordre de la phrase (« vers B, copie A » serait inversé).

## Services systemd (README_PLAN.md, section 9)

    python3 -m unittest -v tests.test_services
    python3 -m moteur.superviseur proposer      # --user pour la session
    python3 -m moteur.superviseur liste | voir N | accepter N | refuser N "motif" | executer N

- Testé avec de **faux** `systemctl` et `journalctl` : aucun systemd ne tournait ici.
- La cause et la proposition viennent de **règles**, pas encore d'un modèle : il n'y a pas de données réelles.
- Dormant = inactif mais réveillable par un socket ou une minuterie. Les redémarrages manuels ne se voient
  qu'en comparant deux relevés du même démarrage.
- `executer` demande « oui » au terminal et n'ajoute pas `sudo` : sans droits, systemd refuse ou demande Polkit.

## Réseau et bus (README_PLAN.md, section 10)

    python3 -m unittest -v tests.test_reseau
    python3 -m collecte.reseau          # deux fois, pour voir les changements

- Lecture seule, sans `sudo` : nftables et iptables seront souvent en « refus » en utilisateur normal.
- Testé avec de faux outils. Identifiants de modem et de SIM écartés ; adresses IP et MAC conservées.
- Pas encore de modèle ni de proposition au superviseur sur le réseau : observation et comparaison seulement.

## Configurations (README_PLAN.md, section 11)

    python3 -m unittest -v tests.test_configuration
    python3 -m collecte.configuration            # --paquets : écarts avec les paquets (rpm, lent)

- Tout est lu, secrets compris ; les valeurs secrètes n'entrent pas en base. La reconnaissance se fait par le
  nom du fichier ou de la clé : un secret mal nommé peut passer. `donnees/` doit rester privé.
- Fichiers réservés à root : `sudo python3 -m collecte.configuration` (les données restent à votre nom).
- Observation et comparaison seulement : **aucun modèle** n'est encore entraîné sur ces réglages.

## Entraînement par zone (README_PLAN.md, section 12)

    python3 -m entrainement.zones

- Sans étiquettes : « inhabituel » ne veut pas dire « en panne ». Environ 2 % des lignes sont signalées par réglage.
- Une zone n'est entraînée qu'à partir de 50 exemples ; le réseau demande donc 50 relevés.
- Le contrôle par fautes injectées est grossier (fautes évidentes) : une règle les verrait aussi.

## Apprendre à réparer (README_APPRENTISSAGE.md)

    python3 -m unittest -v tests.test_exercices
    python3 -m exercices.episode un alpha chemin     # un premier épisode réel
    python3 -m exercices.episode campagne 5          # 200 épisodes
    python3 -m entrainement.causes --activer
    python3 -m entrainement.actions --activer
    python3 -m exercices.episode preparer echo chemin && python3 -m moteur.superviseur proposer --user

- **Entraînement automatique :** `python3 -m entrainement.continu --boucle 3600` provoque un tour de 40 épisodes
  par cycle jusqu'à 200, puis réentraîne dès qu'il y a du nouveau (`--sans-exercices` pour l'éviter).
  Seul : `python3 -m entrainement.reparer`.
- Étapes 2 à 5 : codées. Testées avec de **faux** `systemctl` et `journalctl` : aucun systemd utilisateur ici.
  Les 200 épisodes et les mesures des modèles restent à obtenir sur votre machine.
- Un modèle n'est activé que s'il bat les règles sur des services mis à part.
- Le superviseur n'utilise ces modèles que pour les services `bo-exercice-*`.
- **Non fait :** étape 6 (machine virtuelle : SELinux, Polkit, pare-feu, DNS) et étape 7
  (réentraînement avec vos décisions). Fautes dépendance et mémoire : non écrites.

## Journaux et /var

    python3 -m entrainement.journaux            # aussi fait à chaque cycle de entrainement.continu
    sudo python3 -m entrainement.journaux       # pour les journaux réservés à root

- Journaux (`/var/log`, `.gz`, journald) : messages sans valeurs, secrets masqués.
- Caches et le reste de `/var` : inventaire, et lecture de tous les fichiers texte.
- Modèle de gravité (étiquettes de journald) et détection d'inhabituel (zones `journaux` et `var`).
- Testé sur un faux `/var`, pas sur votre machine.

## Le noyau : /proc, /sys, /dev, /run

    python3 -m collecte.noyau && python3 -m entrainement.zones --sans-releve   # aussi fait par entrainement.continu

- Prévu en root : parcours complet (liens non suivis), début de chaque fichier lu.
- Aucun nœud de périphérique ouvert. Valeurs secrètes reconnues masquées en base.
- Le modèle apprend ce qui est habituel (zone `noyau`), pas le rôle de chaque fichier.

## En root

    sudo python3 -m entrainement.continu --boucle 3600

Les exercices passent par le gestionnaire `--user` de root (`user@0`), dans `/var/lib/blackops/exercices`.

## GNOME et GTK

    python3 -m entrainement.gnome                      # aussi fait par entrainement.continu
    python3 -m entrainement.gnome chercher "dark mode"
    python3 -m moteur.gnome                            # liste des commandes de pilotage

- Introspection : réglages, API GTK/Adwaita/Gdk/Gio, extensions, D-Bus, applications.
- En root, tout passe par la session de l'utilisateur connecté.
- Exercices d'écriture en mémoire : le bureau n'est pas modifié. La recherche est un TF-IDF.
- Testé avec Gio seul, sans GTK ni GNOME Shell : à vérifier sur la machine.

## Ce que Serena et l'agent attendent (api/canaux.py, 29 décembre 2026)

| Appel | Réponse de Black Ops |
|---|---|
| Recherche de modules / commandes | `Py:` / `Cmd:` depuis le socle (mots en commun, sans traduction) |
| Agent autonome (`tools`) | appel `bash`, puis clôture quand le résultat revient |
| Commande shell | bloc `bash`, si le modèle de demande est activé |
| `creer_pdf(...)` | bloc `python`, comme avant |
| Modification de bloc ou de fichier, génération, projet, explication, traduction | refusé (422) : aucun modèle |
| Scripts de l'agent (formule, graphique, ontologie, modèle IA, document, analyse, tâche), JSON | refusé (422) : aucun modèle |

Les refus sont notés dans `donnees/non_servies.jsonl` (privé) : c'est la liste de ce qu'il reste à apprendre.

**Jetons** : `BLACKOPS_JETON_SERENA` / `BLACKOPS_JETON_AGENTGY`, ou `cles/jetons.json`
(`{"serena": "…", "agentgy": "…"}`). Mettre la même valeur dans la « clé API » de Serena et de l'agent,
sinon tout est refusé (401),
sauf les appels sans en-tête depuis 127.0.0.1 (moteur local ; `BLACKOPS_LOCAL_SANS_JETON=0` pour l'interdire).
Demandes d'administration courantes : règles en lecture seule, `moteur/admin_lecture.py`. Test : `python3 -m unittest -v tests.test_canaux`. Les vues Django n'ont pas été exécutées.

## Les trois branchements (31 décembre 2026)

    python3 -m unittest -v tests.test_boucle
    python3 -m entrainement.apprendre_demandes lister | etiqueter ID ACTION | entrainer [--activer] | retour

- **Prévision :** consultée pour serena, première étape, chemins absolus seulement. Refus si le modèle actif
  et les règles annoncent le même échec. Sans `issue_actif.gy`, rien ne change.
- **Demandes refusées :** elles entrent dans une file ; l'étiquette reste manuelle. Une phrase sur trois sert au test.
  Une action nouvelle demande 3 phrases apprises et 2 de test.
- **Actions et étapes :** toutes les actions de la liste blanche sauf 5 ; « puis », « ensuite », « ; » (5 étapes au plus).
- **Limites :** `~` n'est pas développé dans le code rendu. Les étapes ne se transmettent pas de résultat.
- **Modèle de demande :** toujours à 68 %, donc non activé.

## Résultats d'usage (1er janvier 2027)

- `donnees/resultats.jsonl` : une ligne par appel, reliée par `tool_call_id` ; issue `reussi`, `echec` ou `inconnu`.
- Rien n'entre dans le dataset sans `python3 -m entrainement.usage oui ID`.
- Les lignes notées avant ce changement n'ont pas d'identifiant : elles sont ignorées, et leurs secrets
  n'ont peut-être pas été masqués.
- Limite du masquage : un secret sans nom ni forme reconnaissable (`-p valeur`, « mot de passe X ») passe.
