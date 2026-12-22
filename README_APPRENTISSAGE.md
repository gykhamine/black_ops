# Black Ops — apprendre à expliquer et à réparer (plan, 22 décembre 2026)

Complète `README_PLAN.md`. Aujourd'hui, Black Ops **observe** et signale ce qui est inhabituel. Il doit
apprendre à dire **pourquoi** ça ne va pas, puis à **proposer la réparation** en Python. Rien de ce plan
n'est encore écrit.

## 1. L'idée : provoquer les pannes

Attendre les vraies pannes donne trop peu d'exemples, et sans réponse connue. On les provoque sur une machine
jetable : comme on a cassé la chose soi-même, on connaît la cause et la réparation.

    état sain -> photo -> faute injectée -> symptômes (photo, journal) -> réparation en Python
      -> nouvelle photo : réparé ou non ? -> retour à l'état sain

Un épisode = un exemple complet : symptômes, cause, action, résultat.

## 2. Où le faire

| Lieu | Ce qu'on peut casser | Risque |
|---|---|---|
| Services `--user` créés pour l'exercice (`bo-exercice-*.service`) | démarrage, fichiers, droits, ports | faible |
| Machine virtuelle avec instantané | services système, SELinux, Polkit, pare-feu, DNS, réseau | nul pour votre machine |
| Votre machine réelle | **rien** : observation et propositions seulement | |

Le bac `bwrap` ne fait pas tourner systemd : il ne suffit pas ici. Commencez par les services `--user`.

## 3. Fautes à injecter

| Zone | Faute | Cause à apprendre | Réparation |
|---|---|---|---|
| Services | chemin `ExecStart` faux | fichier absent | corriger l'unité, `daemon-reload`, relancer |
| Services | dépendance arrêtée | dépendance en échec | démarrer la dépendance |
| Droits | `chmod` ou `chown` sur un fichier lu | permission refusée | rétablir droits et propriétaire |
| SELinux | mauvais label | refus SELinux | `restorecon` |
| Configuration | ligne cassée, directive inconnue | configuration invalide | restaurer la version précédente |
| Ports | port déjà pris | adresse occupée | changer le port ou arrêter l'intrus |
| Mémoire | `MemoryMax` trop bas | mémoire insuffisante | relever la limite |
| DNS, réseau | résolveur faux, connexion coupée | résolution ou lien en panne | rétablir par `nmcli` |
| Pare-feu | règle qui bloque | flux rejeté | retirer la règle |

Ajoutez des épisodes **sans faute** : le modèle doit savoir répondre « rien à faire ».

## 4. Fichiers à créer

    exercices/
      services.py      crée les services d'exercice
      fautes.py        une fonction injecter() et une fonction annuler() par faute
      reparations.py   gabarits Python, un par réparation
      episode.py       déroule un épisode, vérifie le retour à l'état sain
    entrainement/
      causes.py        symptômes -> cause
      actions.py       cause et contexte -> réparation

Table à ajouter : `episode (id, releve_avant, releve_apres, service, faute, variante, reparation,
repare, lieu, fait_le)`. Photos, journaux et propositions utilisent les tables existantes.

`episode.py` refuse de tourner hors des services d'exercice, sauf dans une machine virtuelle déclarée.

## 5. Les modèles

| Question | Entrées | Cible | Modèle |
|---|---|---|---|
| Quelle cause ? | gabarits du journal, état, résultat, ce qui a changé | faute | `train_sklearn_rf` ou `_lr` |
| Quelle réparation ? | cause, service, contexte | gabarit de réparation | `train_sklearn_dt` |
| Quels arguments ? | unité, chemins, ports du relevé | — | lus directement, pas appris |

- Les entrées ne contiennent que ce qui est visible **avant** la réparation, jamais le nom de la faute.
- Mesurer sur des **services et des variantes jamais vus**, pas sur un tirage au hasard.
- Référence à battre : les règles `CAUSES` de `moteur/superviseur.py`.

## 6. Vos décisions

Chaque `accepter`, `refuser "motif"` et `executer` est déjà enregistré dans `proposition`, avec l'état obtenu.
C'est la seule source d'exemples venant de la vraie machine. Un refus avec motif vaut autant qu'un accord.
Une réparation propose toujours comment revenir en arrière.

## 7. Étapes

On ne passe à la suivante que si la sortie est obtenue.

1. **Observer chez vous.** `python3 -m entrainement.continu --boucle 3600`.
   Sortie : les relevés réels sont lus correctement (systemd, réseau, `/etc`).
2. **Un premier épisode** (service `--user`, chemin faux).
   Sortie : faute, réparation et retour à l'état sain, sans rien laisser derrière.
3. **Quatre fautes** (chemin, droits, port, configuration), plusieurs services et variantes.
   Sortie : environ 200 épisodes, tous revenus à l'état sain ; deux passages donnent les mêmes causes.
4. **Modèle des causes.**
   Sortie : il bat les règles sur des services mis à part, sinon il n'est pas activé.
5. **Modèle des réparations**, branché dans `moteur.superviseur`.
   Sortie : la proposition répare un service d'exercice jamais vu, après votre accord.
6. **Machine virtuelle** : SELinux, Polkit, pare-feu, DNS.
   Sortie : ces refus sont distingués les uns des autres.
7. **Usage réel** : propositions seulement, réentraînement avec vos décisions.
   Sortie : la part de propositions acceptées est suivie et ne baisse pas après un réentraînement.

## 8. Limites

- Il n'expliquera bien que les familles de pannes qu'on lui a montrées ; le reste doit sortir en « cause inconnue ».
- Une panne provoquée est plus simple qu'une vraie : seules vos décisions diront s'il tient en réel.
- Le seuil de 200 épisodes est un point de départ, à revoir selon les mesures.
