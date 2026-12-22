# Black Ops — plan de mise en place (22 décembre 2026)

Complète le cahier (`README.md`). Sur les données et les modèles, ce plan remplace les jeux textuels
comme cible principale : **on apprend le fonctionnement observé du système**.

État d'avancement et écarts : `README_ETAT.md`.

## 1. Principe

Un exemple = une observation : (action, paramètres, contexte) → issue réelle.

```
INTROSPECTION        EXPÉRIMENTATION          TABLES          MODÈLES        SORTIE
inspect, --help, --> exécuter en bac à   -->  SQLite    -->  un par    -->  plan --> code
man, journaux        sable, faire varier      (pandas)       question       vérifié
     ^               paramètres et droits                                      |
     +------------------------ résultat réel réinjecté -----------------------+
```

SQLite est la source. CSV et Excel sont des exports de relecture, jamais relus pour entraîner.

## 2. Fichiers à créer

```
collecte/
  __init__.py
  schema.sql          tables (section 3)
  base.py             ouvrir la base, insérer, exporter (pandas)
  statique.py         actions et paramètres, sans exécution
  bac_a_sable.py      lancer un essai isolé
  scenarios.py        variations à essayer, module par module
  executer.py         un essai dans le bac, résultat en JSON
  etiqueter.py        exception, code retour, journal -> issue
  contexte.py         droits, SELinux, Polkit, ports, pare-feu (lecture seule)
entrainement/
  encoder.py          tables -> matrices numériques
  decouper.py         séparation par module
  modeles_systeme.py  appelle les fonctions de agentgy-lib
  juger.py            mesures, comparaison à la référence
donnees/              observations.sqlite3, exports/ (à ajouter au .gitignore)
```

Repris de l'existant : `introspection/sac.py` (`ouvrir_isole`), `introspection/inventaire.py`,
`introspection/etat.py`, `securite/`, `agentgy-lib/entrainement/IA/`.

`introspection/catalogue.py` (`extraire_actions_python`) importe le module dans le processus courant :
passer par un sous-processus, comme `ouvrir_isole`.

À ajouter à `requirements.txt` : `pandas`, `scikit-learn` (`jax`, `flax`, `optax` pour les réseaux ;
`openpyxl` pour l'export Excel).

## 3. Schéma (`collecte/schema.sql`)

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS action (
  id TEXT PRIMARY KEY,             -- py:shutil.move, cmd:df
  type TEXT NOT NULL CHECK (type IN ('python','commande')),
  module TEXT NOT NULL,
  nom TEXT NOT NULL,
  description TEXT,
  effets TEXT NOT NULL,            -- lit, ecrit, supprime, reseau, droits
  empreinte TEXT NOT NULL          -- signature + version
);

CREATE TABLE IF NOT EXISTS parametre (
  action_id TEXT NOT NULL REFERENCES action(id),
  position INTEGER NOT NULL,
  nom TEXT NOT NULL,
  genre TEXT,
  type_attendu TEXT,
  requis INTEGER NOT NULL,
  defaut TEXT,
  PRIMARY KEY (action_id, nom)
);

CREATE TABLE IF NOT EXISTS appel (
  action_id TEXT NOT NULL REFERENCES action(id),
  forme TEXT NOT NULL,             -- shutil.move(src, dst)
  PRIMARY KEY (action_id, forme)
);

CREATE TABLE IF NOT EXISTS contexte (
  id INTEGER PRIMARY KEY,
  uid INTEGER, sudo TEXT, polkit TEXT, selinux TEXT,
  ports_ecoute TEXT, connexions_sortantes TEXT, pare_feu TEXT,
  releve_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS essai (
  id INTEGER PRIMARY KEY,
  action_id TEXT NOT NULL REFERENCES action(id),
  contexte_id INTEGER REFERENCES contexte(id),
  scenario TEXT NOT NULL,
  -- connu AVANT l'exécution (entrées des modèles)
  args_json TEXT NOT NULL,
  nb_requis_manquants INTEGER, nb_args_inconnus INTEGER,
  source_existe INTEGER, source_type TEXT, dest_existe INTEGER,
  parent_ecrivable INTEGER, disque_libre_octets INTEGER,
  -- connu APRÈS l'exécution
  code_retour INTEGER, exception TEXT, stderr TEXT, delta_etat TEXT,
  duree_ms REAL,
  issue TEXT NOT NULL,
  env_hash TEXT NOT NULL,
  UNIQUE (action_id, scenario, args_json, env_hash, contexte_id)
);

CREATE TABLE IF NOT EXISTS journal (
  essai_id INTEGER REFERENCES essai(id),
  source TEXT NOT NULL,
  message TEXT NOT NULL,           -- secrets masqués
  gabarit TEXT                     -- message sans ses valeurs
);

CREATE TABLE IF NOT EXISTS arbre (
  chemin TEXT PRIMARY KEY,
  parent TEXT,
  type TEXT NOT NULL,
  droits TEXT, proprietaire TEXT, label_selinux TEXT,
  releve_le TEXT NOT NULL
);
```

Valeurs de `issue` : `succes`, `parametre_manquant`, `parametre_invalide`, `ressource_absente`,
`existe_deja`, `mauvais_type`, `refus_permission`, `refus_selinux`, `refus_polkit`, `delai_depasse`,
`autre`.

## 4. Sécurité des essais

Aucun essai hors du bac. Une machine virtuelle jetable est préférable pour les droits et le réseau.

```
systemd-run --user --scope -p MemoryMax=500M -p TasksMax=64 -- \
bwrap --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib \
      --symlink usr/lib64 /lib64 --proc /proc --dev /dev --tmpfs /tmp \
      --bind "$ESSAI" /travail --ro-bind "$CODE" /code --chdir /travail \
      --clearenv --unshare-all --die-with-parent --new-session \
      /usr/bin/python3 -I /code/executer.py
```

- `$ESSAI` : dossier neuf à chaque essai. `$CODE` : dossier `collecte/`, en lecture seule.
- `executer.py` est autonome : avec `-I`, il n'importe rien depuis son propre dossier.
- Délai imposé par l'appelant (`subprocess.run(..., timeout=30)`).
- Liste blanche d'actions : rien n'est exécuté parce qu'il a été découvert.
- Droits : observation seulement (`sudo -n -l`, `pkcheck`, `getenforce`, `matchpathcon`,
  `ausearch -m avc` si lisible). Jamais de mot de passe saisi ni d'essai en root sur la machine réelle.
- Secrets masqués avant insertion (`moteur/masquage.py` à étendre).

## 5. Du tableau au modèle

| Question | Entrées | Cible | Modèle (agentgy-lib) |
|---|---|---|---|
| Quelle action pour cette demande ? | description, formes d'appel, demandes | `action_id` | `train_slm_classifier` |
| L'appel va-t-il réussir, sinon pourquoi ? | colonnes « avant » + action + droits | `issue` | `train_sklearn_dt`, `_rf`, `_gbm` |
| Quelle cause derrière ce journal ? | `journal.gabarit`, `stderr` | `issue` | `train_slm_classifier` ou `train_sklearn_nb` |
| Cet état est-il anormal ? | relevés de contexte et de charge | aucune | `train_sklearn_isoforest` |
| Quelle action ensuite ? | suites d'actions réussies | action suivante | `train_transformer` |

Trois précautions pour la mesure :

1. **Fuite de la cible.** Pour prédire `issue`, n'utiliser que les colonnes connues avant l'exécution.
   `exception`, `stderr`, `code_retour`, `delta_etat` et `duree_ms` sont interdites.
2. **Découpage.** Les fonctions `train_sklearn_*` font leur propre séparation aléatoire. Elle ne mesure pas
   la généralisation : garder à part des modules entiers, **avant** l'appel, et les évaluer après.
3. **Encodage.** `X` doit être numérique : `encoder.py` code les catégories et écrit la table de codage
   à côté du `.gy`. La même table sert à l'inférence.

Mesures : F1 par classe et matrice de confusion (les classes seront déséquilibrées), exactitude sur
modules jamais vus, taille du `.gy` (10 Mo maximum), latence p95.

Référence à battre : des règles (`inspect.signature(...).bind`, existence des fichiers, `os.access`).
Un modèle qui ne fait pas mieux n'est pas activé.

## 6. Étapes

On ne passe à l'étape suivante que si la sortie est obtenue.

### Étape 1 — Base et introspection statique
- Écrire `schema.sql`, `base.py`, `statique.py` sur `shutil`.
- Commande : `python3 -m collecte.statique shutil`
- **Sortie :** `action`, `parametre`, `appel` remplies ; deux lancements donnent les mêmes lignes.

### Étape 2 — Bac à sable
- Écrire `bac_a_sable.py`, `executer.py`.
- **Sortie :** un essai ne peut ni écrire hors de `/travail`, ni joindre le réseau, ni lire le dossier
  personnel ; un essai trop long est tué. Ces quatre points ont chacun un test.

### Étape 3 — Essais sur un module
- Actions : `copy`, `copy2`, `copyfile`, `move`, `rmtree`, `which`, `disk_usage`, `make_archive`.
- Scénarios : nominal, paramètre manquant, mauvais type, source absente, destination existante,
  dossier en lecture seule, dossier à la place d'un fichier, noms avec espaces et accents.
- Commande : `python3 -m collecte.bac_a_sable shutil` (un bac neuf par essai).
- **Sortie :** chaque couple action et scénario applicable a une issue ; `autre` sous 5 % ;
  deux passages donnent les mêmes issues.

### Étape 4 — Premier modèle : prédire l'issue
- Écrire `encoder.py`, `decouper.py`, `modeles_systeme.py`, `juger.py`.
- Ajouter d'abord des modules : `os`, `pathlib`, `zipfile`, `tarfile`, `tempfile`. Un seul module ne
  permet pas d'évaluer la généralisation.
- Commencer par l'arbre de décision (lisible), puis forêt et boosting.
- **Sortie :** rapport avec la référence à règles et les modèles, sur des modules mis à part.

### Étape 5 — De la demande au code
- SLM classifieur pour `action_id`, extraction des arguments, gabarit existant, `moteur/verificateur.py`
  et `securite/audit_code.py`.
- Brancher dans `moteur/chaine.py`, qui refuse aujourd'hui la langue naturelle.
- **Sortie :** une demande en français produit un appel correct et exécutable sur des formulations inédites.

### Étape 6 — Commandes, journaux, droits
- Mêmes tables avec `type = 'commande'` ; liste blanche de commandes en lecture d'abord.
- `contexte.py`, `journal`, `arbre`.
- **Sortie :** les refus de permission, SELinux et Polkit sont distingués sur des cas provoqués en
  machine virtuelle.

### Étape 7 — Apprentissage progressif
- `entrainement/continu.py` : nouvelle empreinte -> nouveaux essais -> réentraînement -> jugement.
- Remplacement d'une version active sur confirmation (décision 27 du cahier).
- **Sortie :** une action ajoutée est apprise sans régression sur l'évaluation existante.

## 7. Failles : ce qu'il faut suivre

- **À distance :** ports en écoute et pare-feu, mais aussi les connexions que la machine ouvre elle-même
  (navigateur, téléchargements, mises à jour).
- **À proximité :** permissions, sudo, Polkit, SELinux, périphériques, fichiers apportés.

Le modèle signale des configurations à risque connues ; il ne prouve pas l'absence de faille.

## 8. Limites

- Le modèle apprend ce que les scénarios ont provoqué, rien d'autre.
- Une issue dépend de l'environnement : toujours garder `env_hash` et `contexte_id`.
- Ce qui se lit directement (signature, existence, droits) reste une règle, pas un apprentissage.

## 9. Comprendre son environnement : les services systemd

Plusieurs petits modèles, chacun sur sa zone, qui réunis comprennent la machine. L'action passe toujours par
du Python (y compris pour produire du C : Python qui écrit le C). Black Ops **propose**, le superviseur décide.

    relevé (collecte/services.py) -> état et journal -> proposition en Python (moteur/superviseur.py)
      -> accord du superviseur -> exécution -> état obtenu (l'exemple à apprendre)

Modèles à entraîner quand les tables auront assez de relevés réels et de décisions :
état anormal (`train_sklearn_isoforest`), cause d'un journal (`service_journal.gabarit`),
action à proposer (`proposition` : décision et `etat_apres`).

## 10. Réseau, bus, entrées et sorties

`collecte/reseau.py` photographie interfaces, routes, ARP, DNS, pare-feu (nftables, iptables, firewalld), ports,
bus (D-Bus, PCI, USB), NetworkManager, ModemManager et compteurs d'entrées/sorties. Les changements entre deux
photos et les séries de compteurs serviront à entraîner la détection d'anomalie (`train_sklearn_isoforest`).

## 11. Configurations (/etc)

`collecte/configuration.py` relève fichiers, droits et réglages ; deux relevés montrent ce qui a changé.
Pour entraîner : modifier des **copies** dans le bac, les faire contrôler par l'outil du service
(`sshd -t`, `nginx -t`, `systemd-analyze verify`...) et apprendre la cause des rejets. À écrire.

## 12. Une zone, un modèle

`entrainement/zones.py` entraîne un IsolationForest par zone (configuration, services, réseau) sur les relevés.
