# Black Ops

Vérification : python3 blackops.py verifier

# Black Ops — cahier de construction (21 décembre 2026)

Dernière mise à jour : 21 décembre 2026 — ajout de la section 25 (socle commun : comprendre le code) et mise à jour des sections 1, 2 et 3.

**Sommaire** : 1 Règles · 2-3 Arborescences · 4 Formats · 5 Code produit · 6 État · 7 Sécurité · 8 Ordre · 9 Machine · 10 Contrat de sortie · 11 Modélisation · 12 Environnement · 13 MLOps · 14 Domaines · 15 Format `.gy` · 16 Contexte · 17 À fixer · 18 Noms et variables · 19 Boucle autonome · 20 Dans le projet · 21 Science · 22 Auto-entraînement · 23 Sacs et outils · 24 Compétences découvertes · **25 Socle commun**

## 1. Règles

- Black Ops ne parle pas : il rend du **code Python** exécutable dans **son** environnement (squashfs immuable). Chaque commande Linux est une fonction.
- Il n'invente rien : tout appel vient du catalogue.
- Un modèle par compétence, **10 Mo maximum**, branché dans une application.
- L'utilisateur passe par **Serena** ou l'**agent**. Entrée : Python d'abord, sinon langue naturelle.
- Il apprend tout ; les exclusions arrivent avec le prompt et sont filtrées avant l'écriture du code.
- La demande **nomme** toujours les actions et les variables, quelle que soit la langue (section 18).
- C'est un MLOps : le dataset se construit seul, à partir de ce qui a été exécuté et validé (section 19).
- Il génère vite, même sur un PC très bas de gamme ou depuis une clé, et uniquement pour son environnement (pas Windows).
- Ce sont des **modèles codeurs** : tous comprennent le code (Python : mots-clés, syntaxe, signatures, fonctions ; commandes Linux : synopsis, paramètres, effets) et connaissent le contexte du projet. Cette compréhension est un **socle commun** appris par tous avant la compétence (section 25).
- Séparés par compétence, ils **collaborent** : un modèle laisse des indices (docstrings, commentaires, structure de classe ou de fonction) au format fixe de 25.4, que les autres lisent.
- « Ne parle pas » vaut aussi pour les tâches de compréhension : elles rendent du JSON ou du Python, jamais de la prose.

## 2. Arborescence du projet

```
blackops/
├── introspection/
│   ├── serena/              # code repris de Serena
│   ├── commandes.py         # --help, man
│   ├── etat.py              # santé du système
│   ├── catalogue.py         # fiches et ID
│   └── socle.py             # fabrique le socle commun (section 25)
├── catalogue/
│   ├── actions.jsonl
│   └── env_hash.txt
├── socle/                   # dataset commun à tous les modèles (25.2)
├── cles/
│   ├── prompts.json         # clé -> canal, compétence
│   └── exclusions.json      # demandeur -> interdits
├── competences/
│   └── creer_pdf/
│       ├── competence.json
│       ├── dataset/
│       ├── eval/
│       ├── modele/          # poids <= 10 Mo
│       └── gabarits.py
├── moteur/
│   ├── entree.py            # Python ou langue naturelle
│   ├── routeur.py
│   ├── inference.py
│   ├── filtre.py            # exclusions
│   ├── indices.py           # indices entre modèles (25.4)
│   ├── assembleur.py
│   └── verificateur.py
├── securite/
│   ├── audit_code.py
│   ├── audit_systeme.py
│   └── pentest_local.py
├── entrainement/
│   ├── generer.py  valider.py  entrainer.py  evaluer.py   # + préentraînement du socle (25.5)
└── api/                     # /v1/chat/completions
```

## 3. Arborescence d'un dataset

```
competences/creer_pdf/
├── dataset/
│   ├── actions.txt          # ID utilisables par ce modèle
│   ├── demandes_python.jsonl
│   ├── demandes_naturelles.jsonl
│   ├── contextes.jsonl      # état du système -> décision
│   ├── reparations.jsonl    # erreur réelle -> correction
│   └── rejets.jsonl
└── eval/
    ├── normaux.jsonl
    └── pieges.jsonl
```

Tout modèle s'entraîne d'abord sur `socle/` (section 25), puis sur le dataset de sa compétence ci-dessus.

## 4. Formats et exemples

### Action (`catalogue/actions.jsonl`)

```json
{"id":"py:reportlab.pdfgen.canvas.Canvas.drawImage","type":"python","params":["image","x","y","width","height"],"recoit":["chemin_image","nombre"],"rend":null,"effets":["ecrit"]}
{"id":"cmd:df","type":"commande","params":["-P"],"recoit":[],"rend":"lignes","effets":["lit"]}
```

### Demande en Python

```json
{"cle":"serena.creer_pdf","demandeur":"serena","entree":"creer_pdf(titre='Chantier', images=['a.png'], sortie='r.pdf')","plan":[{"id":"gabarit:creer_pdf","args":{"titre":"Chantier","images":["a.png"],"sortie":"r.pdf"}}]}
```

### Demande en français

```json
{"cle":"agent.creer_pdf","demandeur":"agentgy","entree":"mets a.png et b.png dans un pdf intitulé Chantier","plan":[{"id":"gabarit:creer_pdf","args":{"titre":"Chantier","images":["a.png","b.png"],"sortie":"Chantier.pdf"}}]}
```

### Contexte

```json
{"demande":"génère le rapport","etat":{"disque_libre_pct":1},"plan":[{"id":"refus","args":{"motif":"disque_plein"}}]}
```

### Réparation

```json
{"plan_rate":"gabarit:creer_pdf","erreur":"ValueError: aucune image lisible","contexte":{"images":["absente.png"]},"correction":[{"id":"refus","args":{"motif":"fichier_absent"}}]}
```

## 5. Code produit : exemple `creer_pdf`

```python
import sys
from pathlib import Path
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

def creer_pdf(titre, images, sortie):
    sortie = Path(sortie)
    valides = [p for p in map(Path, images) if p.is_file()]
    if not valides:
        raise ValueError("aucune image lisible")
    temporaire = sortie.with_suffix(".partiel")
    largeur, hauteur = A4
    page = canvas.Canvas(str(temporaire), pagesize=A4)
    for chemin in valides:
        with Image.open(chemin) as img:
            l, h = img.size
        echelle = min((largeur - 80) / l, (hauteur - 140) / h)
        page.setFont("Helvetica-Bold", 16)
        page.drawString(40, hauteur - 50, titre)
        page.drawImage(str(chemin), 40, hauteur - 80 - h * echelle, l * echelle, h * echelle)
        page.showPage()
    page.save()
    temporaire.replace(sortie)
    return str(sortie)

if __name__ == "__main__":
    print(creer_pdf(sys.argv[1], sys.argv[3:], sys.argv[2]))
```

Tout script produit doit : vérifier ses entrées, écrire dans un fichier temporaire puis le renommer, mettre un délai à chaque commande, contrôler les codes de retour, pouvoir être relancé, et fonctionner avec ou sans chaque service optionnel.

## 6. Introspection étendue : `introspection/etat.py`

```python
import json, shutil, subprocess

def cmd(*args, delai=30):
    """Commande en lecture seule, sans shell."""
    if shutil.which(args[0]) is None:
        return {"ok": False, "erreur": "absent", "sortie": ""}
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=delai)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": False, "erreur": type(e).__name__, "sortie": ""}
    return {"ok": r.returncode == 0, "erreur": r.stderr[-500:], "sortie": r.stdout[-20000:]}

SONDES = {
    "arborescence": ("findmnt", "-J"),
    "disques": ("df", "-P"),
    "memoire": ("free", "-b"),
    "charge": ("cat", "/proc/loadavg"),
    "processus": ("ps", "-eo", "pid,user,comm,%cpu,%mem", "--sort=-%cpu"),
    "services": ("systemctl", "list-units", "--type=service", "--all", "--no-pager"),
    "services_en_echec": ("systemctl", "--failed", "--no-pager"),
    "erreurs_journal": ("journalctl", "-b", "-p", "err", "-n", "200", "--no-pager"),
    "ports": ("ss", "-tuln"),
}

def etat_systeme():
    return {nom: cmd(*args) for nom, args in SONDES.items()}

if __name__ == "__main__":
    print(json.dumps(etat_systeme(), ensure_ascii=False, indent=1))
```

| Ajout à faire | Source |
|---|---|
| Arborescence des fichiers | `os.scandir`, sans entrer dans `/proc`, `/sys`, `/dev` |
| Logs d'un service | `journalctl -u NOM -n 200 --no-pager` |
| Ce qui manque | `shutil.which`, `importlib.util.find_spec` |
| Performances dans le temps | Relevés horodatés de `/proc/loadavg` et `/proc/meminfo` |

L'état est **relu à chaque demande** : il change, contrairement au squashfs. Les secrets (mots de passe, jetons, clés) sont masqués avant d'entrer dans un dataset.

## 7. Sécurité

| Compétence | Ce qu'elle exécute |
|---|---|
| `audit_code` | Analyse AST des scripts produits et des projets |
| `audit_systeme` | `ss -tuln`, `rpm -Va`, permissions, services exposés, erreurs du journal |
| `audit_django` | `python manage.py check --deploy` |
| `pentest_local` | Tests sur `127.0.0.1` et sur tes projets : accès sans authentification, entrées invalides, en-têtes, fichiers exposés |

`securite/audit_code.py`, point de départ (liste de règles à étendre) :

```python
import ast, sys
from pathlib import Path

INTERDITS = {"eval", "exec", "os.system", "pickle.load", "pickle.loads"}

def nom(n):
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        return f"{nom(n.value)}.{n.attr}"
    return ""

def auditer(source):
    failles = []
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Call):
            appel = nom(n.func)
            if appel in INTERDITS:
                failles.append((n.lineno, "appel_dangereux", appel))
            for k in n.keywords:
                if k.arg == "shell" and getattr(k.value, "value", None) is True:
                    failles.append((n.lineno, "shell_true", appel))
            if appel == "subprocess.run" and not any(k.arg == "timeout" for k in n.keywords):
                failles.append((n.lineno, "sans_delai", appel))
    return failles

if __name__ == "__main__":
    for f in sys.argv[1:]:
        for ligne, type_, appel in auditer(Path(f).read_text(encoding="utf-8")):
            print(f"{f}:{ligne} {type_} {appel}")
```

Limites du pentest, codées dans `filtre.py` : cibles locales ou déclarées par toi, pas de charge destructrice, rapport avant toute correction. Toute action qui modifie le système demande confirmation.

## 8. Dans l'ordre

| # | À coder | Terminé quand |
|---|---|---|
| 1 | `catalogue.py` avec l'introspection de Serena | `actions.jsonl` identique après deux lancements |
| 2 | `etat.py` | JSON valide avec et sans systemd |
| 3 | `creer_pdf/gabarits.py` et `eval/` | Les cas normaux et pièges s'exécutent comme prévu |
| 4 | `generer.py` et `valider.py` | Chaque exemple gardé a été exécuté |
| 5 | `entrainer.py` | Poids <= 10 Mo, seuil atteint sur `eval/` |
| 6 | `assembleur.py`, `filtre.py`, `verificateur.py` | Aucune action interdite ne passe |
| 7 | `api/` puis Serena | Un PDF demandé dans Serena est produit |
| 8 | `audit_code` | Il contrôle chaque script avant sa sortie |
| 9 | `introspection/inventaire.py` | `inventaire.sqlite` identique après deux lancements, `env_hash` stable |
| 10 | Domaines `serena` et `agentgy` dans `catalogue.py` | Chaque action porte son domaine, un jeton n'atteint que le sien |
| 11 | `modeles/format_gy.py` | Un `.gy` écrit puis relu donne les mêmes sorties ; un fichier altéré est refusé |
| 12 | Contexte (16.1, 16.2) et imports locaux (16.4) dans `assembleur.py` | Le plan change avec le bloc ou le dataset ; chaque fonction produite est autonome |
| 13 | `moteur/masquage.py` (section 18) | Les valeurs nommées ressortent à l'identique dans le code |
| 14 | Vérification du résultat de `creer_pdf` (19.2) | Un PDF faux mais produit sans erreur est rejeté |
| 15 | `moteur/diagnostic.py` et boucle test, logs, correction (19.3) | Une panne provoquée est classée, corrigée ou signalée, puis retestée |

Pour commencer : les étapes 3 et 14 d'abord, **sans modèle** (entrée Python). Elles jugent ensuite toute la boucle.

## 9. Machine

| Élément | Valeur relevée |
|---|---|
| Système | Fedora 44, noyau 6.19, GNOME 50, GTK 4.22, libadwaita 1.9 |
| Python | 3.14.6 |
| Web | Django 6.0.7, Celery 5.6.3, gunicorn, uvicorn, PostgreSQL 18, Node.js 22 |
| Données | numpy 2.4.6, pandas 2.3.3, polars, pyarrow, scipy, statsmodels, scikit-learn 1.9.0, networkx, matplotlib, seaborn, prophet |
| Apprentissage | **jax / jaxlib 0.11.1, flax 0.12.9, optax 0.2.8, orbax 0.1.9**, tokenizers 0.23.1, datasets 5.0.0, safetensors, einops, numba |
| Outils système | gcc / g++ 16, cmake, git, gdb, squashfs-tools, tesseract, poppler, tor, NetworkManager |
| Documents | reportlab, pypdf, PyMuPDF, python-docx, openpyxl, pillow, opencv |

**Absents, et ça compte pour la suite :**

- **Pas de PyTorch, ni TensorFlow, ni Keras.**
- **Pas de GPU exploitable** : seuls `nvidia-gpu-firmware`, `mesa-vulkan-drivers` et `vulkan-loader` sont installés, sans pilote NVIDIA ni paquet `jax-cuda`. JAX tourne donc **sur CPU**.
- Pas de `sentencepiece`, `peft`, `trl`, `accelerate`, `bitsandbytes`, `llama-cpp-python`, `onnxruntime`, `huggingface-hub`.
- `transformers 5.16.1` est installé mais **sans PyTorch**. À ma connaissance, la v5 ne gère plus les modèles Flax : **à vérifier sur ton installation** avant de compter dessus.

## 10. Contrat de sortie des deux logiciels

Les deux logiciels appellent la même API : `POST /v1/chat/completions`, `stream: false`, lecture de `choices[0].message.content` (et `usage`).
L'assembleur de Black Ops doit respecter ces formes. Le modèle, lui, ne produit que des ID d'actions et des paramètres.

### 10.1 Serena (gscode)

| Canal | Sortie exigée | Nettoyeur côté Serena |
|---|---|---|
| `bloc_modifier` (function, class, django_model, django_view, django_form, django_settings, django_url, template, javascript, c_block, shell, css, other) | Code du bloc seul | `_clean_code_output` : **un seul bloc ```** (le premier), sinon message d'erreur de format |
| `contextual_modify` | Code du bloc cible modifié | idem |
| `cpp_optimize` | Un bloc ```cpp / ```c complet | `_clean_cpp_output` : tout bloc d'un autre langage est ignoré |
| `terminal_gen` | Commande(s) shell exacte(s) | `_extract_shell_commands` |
| `explain`, `log_analysis`, `business_process` | Texte libre, en français, sans bloc de code pour `explain` | aucun filtre |
| `fichier_entier` / `generation_fichier` | Fichier complet dans **un seul** bloc ``` | extraction du bloc |
| `projet_complet` | Pour chaque fichier : `### chemin/fichier.ext` puis aussitôt un bloc ```lang | `_parse_project_response` (en-têtes `###`, `**x.py**`, `` `x.py` ``) |
| `traduction` | La traduction seule, commandes/chemins/URL/code intacts, retours à la ligne conservés | `_strip_code_fences` |
| `recherche_modules` / `recherche_commandes` | Lignes `Py:nom` / `Cmd:nom`, une par ligne | lecture ligne à ligne |
| `agent_autonome` | Appels d'outils `bash`, `read_file`, `write_file` (arguments = chaîne JSON), multi-tours | `tool_calls` → `json.loads(arguments)` |

Paramètres d'appel typiques : `temperature` 0,2, `top_p` 0,9, `repeat_penalty` 1,15, `max_tokens` 2 048 (8 192 pour un projet), aucun plafond pour explication/analyse.

**Point à trancher par un test.** La consigne « contextual_modify » dit « pas de markdown », alors que `_clean_code_output` renvoie une erreur si le bloc ``` est absent. Rends la sortie sous la forme que le nettoyeur accepte (un bloc ```), puis confirme avec un test réel.

### 10.2 agentgy

| Canal | Sortie exigée | Contrôle côté agentgy |
|---|---|---|
| `analysis_script` | ```python avec `executer(dataframe)` → dict de **10 clés dans l'ordre** : titre, pourquoi, comment, table_statistiques, figures, explication, analyse_predictive, kpi, conclusion, recommandations | extraction du bloc, puis bac à sable `executer_script_securise` |
| `document` | ```python avec `executer(enregistrement)` → dict (type_document, titre, reference, date, emetteur, destinataire, lignes, totaux…) | `executer_script_securise_dict` |
| `formule` | ```python avec exactement `def formule(cible)` | `executer_formule_securisee` |
| `graphique_bi` | ```python avec `def dessiner(dataframe, colonnes)` → figure matplotlib | `executer_graphique_bi_securise` |
| `couche_ontologie` | ```python avec `def etendre(graphe)` → `networkx.DiGraph` enrichi | `executer_couche_ontologie_securisee` |
| `modele_ia` | ```python avec `NOM`, `entrainer(X, y, …)`, `predire(…)` ; scikit-learn ou Flax/JAX | enregistrement dans `IA/plugins_modeles.py` |
| `tache` | ```python avec `executer(contexte=None)` → `{"resume", "fichiers"}` | exécution côté serveur |
| `resume_rapport` | JSON strict | lecture JSON |
| `classification_action` | ```json `{"action": nom_exact \| null, "cible", "parametres"}` | `_extraire_json` + validation du nom |
| `filtre_table` | ```json `{"table": slug \| null, "filtres": [...], "rapport": bool}` ; opérateurs `> >= < <= = !=` | idem |
| `chatbot` | Texte libre, dans le ton configuré, sans balises | aucun |
| `correction` | Même canal que ci-dessus, mais le prompt contient « CORRECTION OBLIGATOIRE » + l'erreur précédente | réexécution |

**Modules autorisés par canal** (liste exacte donnée dans le prompt, tout autre import échoue) :

- `script` / `formule` : pandas, numpy, scipy, statsmodels, sklearn, matplotlib(.pyplot), networkx, math, statistics, json, prophet (+ decimal pour la formule)
- `document` : datetime, math, json, decimal
- `graphique_bi` : pandas, numpy, scipy, matplotlib(.pyplot), math, statistics, prophet
- `modele_ia` : numpy, sklearn, jax, flax, optax, math, statistics, json
- `ontologie` : networkx, math, statistics, collections, …

Règles transverses de tout code produit : `True/False/None` (jamais `true/false/null`), jamais `input()`, `open()`, `requests`, `exec()`, `eval()`, `pickle`, aucun nom de colonne en dur, valeurs manquantes gérées, textes d'analyse issus de `if/else` sur des valeurs calculées.

## 11. Modélisation

Black Ops est un **service Django sans interface** : l'API est la seule porte, Serena et agentgy les seuls clients. Vu de l'extérieur, il n'y a **qu'un seul modèle** (`"model": "blackops"`). Derrière, il y a autant de modèles que de compétences, que l'orchestrateur prend et relâche selon le besoin.

### 11.1 Principes

- **Un modèle = un constructeur.** Il produit un plan qui se transforme en **une fonction** ou **une classe**, et seulement pour ce qui s'exécute dans l'environnement (squashfs). Toute demande hors de ce périmètre est refusée (`motif: hors_environnement`).
- **Un modèle chargé est immuable.** Les poids ne changent jamais en mémoire. Deux requêtes peuvent donc l'utiliser au même instant, sans verrou, sans file d'attente.
- **Changer de version = échanger une référence.** Les requêtes en cours gardent l'ancienne version jusqu'à leur fin, les nouvelles prennent la nouvelle.
- **L'entraînement ne tourne jamais dans le processus de l'API.** Il tourne dans un worker séparé, à concurrence 1, qui écrit une version candidate sur disque.
- **Le client ne choisit pas la compétence.** Elle vient de la clé (`cles/prompts.json`), et le demandeur vient du jeton, jamais du corps de la requête.

### 11.2 Éléments à créer

```
blackops/
├── config/                  # settings, urls, asgi
├── api/                     # vues : façade (/v1/chat/completions, /v1/models) et gestion
├── modeles/                 # app Django : tables, registre, cycle de vie
│   ├── models.py
│   ├── registre.py          # modèles chargés, échange de version
│   ├── paquet.py            # installation / export d'une compétence
│   ├── cycle.py             # entraîner, réentraîner, affiner, activer, retour, supprimer
│   └── tasks.py             # tâches Celery, file « entrainement » (concurrence 1)
├── orchestrateur/
│   ├── chantier.py          # une requête = un arbre de tâches
│   ├── constructeurs.py     # constructeur_fonction, constructeur_classe
│   └── execution.py         # parallélisme, délais, annulation
└── competences/creer_pdf/
    ├── competence.json
    ├── dataset/  eval/  gabarits.py
    └── versions/
        ├── v001/            # modele.gy (<= 10 Mo), la compétence entière (section 15)
        ├── v002/
        └── ACTIF            # numéro de la version active
```

Les fichiers restent la source de vérité des poids et des datasets. La base ne garde que ce qu'il faut pour interroger, tracer et décider.

### 11.3 Tables (PostgreSQL)

| Table | Champs principaux | Rôle |
|---|---|---|
| `Competence` | slug, nom, domaine, type_sortie (`fonction` ou `classe`), description, active | Une compétence, un constructeur |
| `Domaine` | slug (`serena`, `agentgy`, `environnement`, `esp32`), client, env_hash, actif | Ce qu'un client a le droit d'atteindre (section 14) |
| `VersionModele` | competence, numero, mode (`initial`, `reentrainement`, `affinage`), parent, chemin, empreinte, taille_octets, env_hash, score_eval, latence_p95_ms, statut | Une version de poids |
| `Entrainement` | version, parametres (JSON), metriques (JSON), debut, fin, statut, journal | Un lancement, réussi ou non |
| `JeuDonnees` | competence, numero, chemin, nb_exemples, empreinte | Un état du dataset |
| `Action` | id, type, params, effets, env_hash | Reflet de `catalogue/actions.jsonl` |
| `ActionCompetence` | competence, action | Contenu de `actions.txt` |
| `Client` | nom, jeton_hash, actif | Serena, agentgy |
| `Cle` | cle, client, canal, competence | Reflet de `cles/prompts.json` |
| `Exclusion` | client, action ou motif | Reflet de `cles/exclusions.json` |
| `Requete` | client, cle, entree, statut (`ok`, `refus`, `erreur`), duree, cree_le | Trace de chaque appel |
| `Tache` | requete, parent, competence, version, plan (JSON), statut, erreur, duree | Un nœud du chantier ; **c'est elle qui indique quelle version a servi** |

Les `Tache` en erreur alimentent `reparations.jsonl`, et celles qui ont réussi mais ont été corrigées par l'utilisateur alimentent l'affinage. Rien n'entre dans un dataset sans avoir été exécuté et validé.

### 11.4 Vues

Façade, ouverte aux clients :

| Route | Rôle |
|---|---|
| `POST /v1/chat/completions` | Seule entrée de travail ; rend `choices[0].message.content` et `usage` (section 10) ; pour l'agent, aussi `choices[0].message.tool_calls` (J8, `moteur/outils.py`) |
| `GET /v1/models` | Une seule entrée : `blackops` |

Gestion, réservée à un jeton d'administration et à `127.0.0.1` :

| Route | Rôle |
|---|---|
| `GET /v1/admin/competences` | Compétences, version active, état |
| `POST /v1/admin/competences/installer` | Installe un paquet (dataset, eval, poids facultatifs) |
| `POST /v1/admin/competences/<slug>/entrainer` | Entraîne à partir de zéro (initial ou réentraînement) |
| `POST /v1/admin/competences/<slug>/affiner` | Part des poids actifs, dataset des échecs et des corrections |
| `POST /v1/admin/competences/<slug>/activer` | Active une version candidate |
| `POST /v1/admin/competences/<slug>/retour` | Revient à la version précédente |
| `DELETE /v1/admin/competences/<slug>` | Supprime (voir 11.6) |
| `GET /v1/admin/entrainements/<id>` | Avancement, métriques, journal |
| `GET /v1/health` | Modèles chargés, tâches en cours, file d'entraînement |

### 11.5 Orchestrateur

Une requête devient un **chantier** : un arbre de tâches.

1. `entree.py` détecte Python ou langue naturelle ; le jeton donne le demandeur ; la clé donne le canal et la compétence.
2. L'orchestrateur lit l'état du système (`etat.py`) puis découpe la demande en tâches. Les tâches indépendantes partent **en parallèle**.
3. Chaque tâche prend le modèle de sa compétence dans le registre, rend un **plan**, puis relâche le modèle.
4. Une **classe** se décompose : la structure (nom, attributs, signatures) puis une tâche par méthode. Une **fonction** est une seule tâche.
5. `filtre.py` retire ce que le demandeur n'a pas le droit d'utiliser, `assembleur.py` produit le code, `verificateur.py` et `audit_code` le contrôlent, puis la réponse sort au format du canal.
6. Tout est écrit dans `Requete` et `Tache`, y compris les refus.

Plan d'une classe :

```json
{"id":"constructeur:classe","args":{"nom":"RapportPdf","attributs":["titre","images"],
 "methodes":[{"nom":"ajouter_image","competence":"creer_pdf"},
             {"nom":"enregistrer","competence":"creer_pdf"}]}}
```

### 11.6 Cycle de vie

```
installer -> en_entrainement -> candidat -> actif -> archive -> supprime
                  |               |
                 echec        (eval insuffisante : reste candidat, jamais actif)
```

- **Installer** : un paquet est accepté si le `.gy` est valide (section 15), la taille <= 10 Mo, l'empreinte correcte, l'`env_hash` identique au catalogue courant, et si l'éval passe. Sinon il est rejeté entier.
- **Entraîner / réentraîner** : à partir de zéro, sur le dataset complet, dans le worker.
- **Affiner** : à partir des poids actifs, sur les échecs et corrections accumulés. Une version affinée garde son `parent`.
- **Activer** : seulement si les cas normaux atteignent le seuil, **tous les pièges** passent, et le score n'est pas inférieur à la version active. L'activation échange la référence dans le registre, sans arrêt de service.
- **Retour** : rebascule sur la version précédente, même mécanisme.
- **Supprimer** : refusé si la version est active ou si une tâche l'utilise. Les poids sont effacés, les traces `Requete` et `Tache` restent.
- Si le catalogue change (`env_hash` différent), les versions existantes sont marquées **périmées** : elles ne servent plus tant qu'elles n'ont pas été réentraînées.

### 11.7 Registre et concurrence

```python
import threading

class Registre:
    """Un modèle chargé est immuable ; changer de version, c'est échanger une référence."""
    def __init__(self, charger):
        self._charger = charger            # (competence, version) -> modèle prêt à servir
        self._actifs = {}
        self._verrou = threading.Lock()    # protège l'échange, jamais l'inférence

    def prendre(self, competence):
        # Lecture atomique : la requête garde sa référence, donc sa version, jusqu'à la fin.
        try:
            return self._actifs[competence]
        except KeyError:
            raise LookupError(f"aucun modèle actif : {competence}") from None

    def activer(self, competence, version):
        neuf = self._charger(competence, version)   # chargé et testé hors verrou
        with self._verrou:
            self._actifs[competence] = neuf

    def retirer(self, competence):
        with self._verrou:
            self._actifs.pop(competence, None)
```

- L'inférence est une fonction pure (`jax.jit`) : pas d'état par requête, donc aucun blocage entre deux appels sur le même modèle.
- Chaque processus gunicorn charge ses propres copies (10 Mo par compétence, négligeable). Un changement de version est détecté par la lecture du fichier `ACTIF`, vérifié à chaque requête.
- L'inférence part dans un pool de threads pour ne pas bloquer la boucle de l'API.
- Le worker d'entraînement est limité à un cœur (ou moins) pour laisser de la marge à l'inférence, puisqu'il n'y a pas de GPU.

## 12. Maîtrise de l'environnement

**Objectif** : pour chaque fichier du système, savoir quel paquet le possède, sa version, où il est installé, ce qu'il requiert, s'il a été modifié depuis l'installation. Black Ops dépasse un administrateur parce que cette connaissance est un inventaire exact, recoupé avec l'état vivant à chaque demande, et non un souvenir.

### 12.1 Où vit la connaissance

10 Mo, c'est environ **2,6 millions de paramètres** en float32 (5 millions en float16). Un modèle de cette taille ne peut pas retenir les fichiers de milliers de paquets, et ce serait faux dès la première mise à jour. Le partage est donc :

| Élément | Contient | Nature |
|---|---|---|
| `inventaire.sqlite` | Paquets, fichiers, dépendances, services, modules Python | Exact, figé par `env_hash` |
| `etat.py` | Disque, mémoire, services, ports, erreurs | Vivant, relu à chaque demande |
| Modèle | Quelle question poser à l'inventaire, quelle action choisir, comment décider | Savoir-faire |

« S'entraîner sur le RPM » signifie donc : `generer.py` produit des exemples à partir de l'inventaire (« à quel paquet appartient ce fichier », « que requiert ce paquet », « ce fichier a-t-il été modifié »), la réponse exacte est calculée par l'inventaire, exécutée, puis gardée. Le modèle apprend à interroger, pas à mémoriser.

### 12.2 Sources de l'inventaire (lecture seule)

| Information | Source |
|---|---|
| Paquets, versions, date d'installation | `rpm -qa --qf '%{NAME}\t%{VERSION}-%{RELEASE}\t%{INSTALLTIME}\n'` |
| Tous les fichiers, leur paquet, leur rôle (config, doc, licence) en **une seule passe** | `rpm -qa --qf '[%{FILENAMES}\t%{=NAME}\t%{FILEFLAGS:fflags}\n]'` |
| Résumé et origine d'un paquet | `rpm -qi PAQUET` |
| Dépendances dans les deux sens | `rpm -q --requires`, `--provides`, `--whatrequires` |
| Scripts d'installation | `rpm -q --scripts PAQUET` |
| Propriétaire d'un fichier | `rpm -qf CHEMIN` |
| Fichiers modifiés depuis l'installation | `rpm -V PAQUET` (déjà dans `audit_systeme`) |
| Modules Python et leurs fichiers | `importlib.metadata.distributions()` |
| Services | `systemctl list-unit-files --no-pager` |
| Fichiers hors RPM (projets, pip, /opt) | `os.scandir`, sans entrer dans `/proc`, `/sys`, `/dev` |

L'inventaire stocke des chemins et des métadonnées, **jamais le contenu** des fichiers (les fichiers de configuration contiennent des secrets).

`introspection/inventaire.py`, point de départ :

```python
import sqlite3, subprocess
from pathlib import Path

REQUETES = {
    "paquet":  "%{NAME}\t%{VERSION}-%{RELEASE}\t%{INSTALLTIME}\n",
    "fichier": "[%{FILENAMES}\t%{=NAME}\t%{FILEFLAGS:fflags}\n]",
}

def construire(sortie):
    sortie = Path(sortie)
    partiel = sortie.with_suffix(".partiel")
    partiel.unlink(missing_ok=True)
    db = sqlite3.connect(partiel)
    db.executescript("CREATE TABLE paquet(nom, version, installe);"
                     "CREATE TABLE fichier(chemin, paquet, role);")
    for table, fmt in REQUETES.items():
        r = subprocess.run(["rpm", "-qa", "--qf", fmt], capture_output=True,
                           text=True, errors="replace", timeout=300)
        if r.returncode:
            raise RuntimeError(r.stderr[-500:])
        db.executemany(f"INSERT INTO {table} VALUES (?,?,?)",
                       (l.split("\t") for l in r.stdout.splitlines() if l))
    db.execute("CREATE INDEX i_chemin ON fichier(chemin)")
    db.commit()
    db.close()
    partiel.replace(sortie)
    return str(sortie)
```

Actions ajoutées au catalogue (effet `lit`) : `inv:proprietaire`, `inv:fichiers`, `inv:dependances`, `inv:chercher`.

### 12.3 Cohérence

`env_hash` est calculé à partir de la liste triée de `rpm -qa`. Un paquet installé, retiré ou mis à jour change le hash, ce qui reconstruit l'inventaire et marque les versions de modèles **périmées** (section 11.6).

## 13. MLOps et DLOps combinés

Une seule boucle, du système aux poids, puis des poids à l'usage, puis de l'usage aux données.

| # | Étape | Garde-fou |
|---|---|---|
| 1 | Sources : introspection (système, RPM, Python), code et API de Serena, projets et API d'agentgy | Lecture seule, secrets masqués |
| 2 | Génération d'exemples (`generer.py`) | Réponse calculée par exécution, jamais écrite à la main |
| 3 | Validation (`valider.py`) | Seuls les exemples exécutés avec succès, ou refusés comme prévu, sont gardés |
| 4 | Versionnage du dataset (`JeuDonnees`) | Empreinte + `env_hash` |
| 5 | Entraînement (optionnel, 11.6) | Refusé si les ressources manquent |
| 6 | Évaluation (`eval/`) | Normaux au seuil, tous les pièges passés |
| 7 | Activation | Échange de référence, retour possible |
| 8 | Surveillance (`Tache`) | Taux d'exécution réussie, de refus, de correction, par version |
| 9 | Retour | Échecs réels vers `reparations.jsonl`, corrections vers l'affinage |

### 13.1 Côté deep learning

- **Budget** : la taille maximale est une contrainte testée à l'installation, pas un souhait. L'architecture est dimensionnée pour 2,6 M de paramètres en float32.
- **Reproductibilité** : l'en-tête du `.gy` enregistre la graine, les versions de jax, flax, optax, orbax, l'empreinte du dataset et l'`env_hash`. Même dataset et même graine doivent redonner les mêmes poids sur CPU (à vérifier par un test).
- **Formats** : poids servis en `.gy` (section 15), points de reprise pendant l'entraînement, supprimés après l'export.
- **Entraînement lu par lui-même** : Black Ops applique `etat.py` à sa propre machine et refuse de lancer un entraînement si le disque libre, la mémoire ou la charge sont insuffisants (`motif: ressources`).

### 13.2 L'entraînement est une option

- **Sans modèle, une compétence fonctionne déjà** quand l'entrée est du Python : le plan vient du gabarit, sans inférence. Seule la langue naturelle exige un modèle.
- **Jamais de lancement automatique.** `GET /v1/health` signale « entraînement conseillé » quand l'`env_hash` change, quand le taux d'échec dépasse un seuil, ou quand assez de réparations se sont accumulées. C'est toi qui lances.

## 14. Domaines et clients

**Deux clients, pas un de plus.** La table `Client` n'a que deux lignes. Le jeton donne le client, le client donne les domaines accessibles. Le filtre agit **avant** le routage : un client n'atteint jamais une compétence de l'autre.

| Domaine | Client | Ce qu'il apprend | Sources |
|---|---|---|---|
| `serena` | Serena (GTK) | Construire : blocs, fichiers, projets ; plugins et extensions GTK ; API de Serena | Code de Serena (AST), canaux 10.1, extensions existantes |
| `agentgy` | agentgy (Django) | Construire des projets Django, traiter les projets ; utiliser l'agent et ses API | Code d'agentgy, canaux 10.2, API et clés de l'agent, socle |
| `environnement` | les deux | Introspection, RPM, état, sécurité | Sections 6, 7 et 12 |
| `esp32` | réservé, inactif | Scripts et fonctions exécutés en temps réel | À définir |

Le code de Serena et d'agentgy est lu comme n'importe quel module Python : `catalogue.py` extrait par AST les fonctions, classes, signatures et docstrings. Chaque action porte son domaine et sa source :

```json
{"id":"serena:Extension.charger","type":"python","domaine":"serena","source":"introspection/serena","params":["chemin"],"recoit":["chemin_fichier"],"rend":null,"effets":["ecrit"]}
```

**ESP32, le jour venu.** C'est un autre environnement (MicroPython ou C, mémoire réduite, temps réel). Il aura donc son propre catalogue, son inventaire, son `env_hash`, son domaine et son jeton, et ne partagera aucun poids avec les deux autres. Le serveur ne fait que **rendre** le script : il ne l'exécute jamais, comme pour le reste. Rien n'est construit maintenant : la colonne `domaine` suffit pour l'ajouter sans migrer l'existant.

## 15. Format `.gy`

Les poids sont personnalisés pour adapter les conventions à l'évolution du projet. Un `.gy` est **la compétence entière**, pas seulement des tableaux de nombres : poids, architecture, vocabulaire d'IDs d'actions, `env_hash` du catalogue, empreinte du dataset, graine, versions des bibliothèques, score d'éval. Installer une compétence, c'est déposer un `.gy` ; la supprimer, c'est l'enlever.

### 15.1 Disposition

| Zone | Contenu |
|---|---|
| Magie | `GYMODEL1`, 8 octets |
| Longueur d'en-tête | entier 64 bits |
| En-tête | JSON trié : `convention`, `competence`, `version`, `architecture`, `vocabulaire`, `tenseurs` (nom, dtype, forme, début), `env_hash`, `dataset`, `graine`, `bibliotheques`, `eval` |
| Tenseurs | octets bruts, l'un après l'autre |
| Empreinte | SHA-256 de tout ce qui précède, 32 octets |

Le champ `convention` (par exemple `gy-1`) porte l'évolutivité : le chargeur choisit sa lecture d'après lui, donc on peut changer l'architecture ou la quantification (float16, int8) sans casser les anciens fichiers. L'en-tête est trié : mêmes poids, même fichier, même empreinte.

### 15.2 Pickle : à l'extraction, jamais au chargement

`pickle.load` exécute du code arbitraire. Un `.gy` s'installe par `POST .../installer` : s'il contenait du pickle, quiconque dépose un fichier exécuterait du code dans le serveur. La règle est donc :

- **Extraction** : `entrainement/exporter_gy.py`, dans le worker, lit **uniquement** un point de reprise écrit par le worker lui-même (empreinte notée à l'écriture, vérifiée avant lecture), puis écrit le `.gy`.
- **Chargement et installation** : aucun pickle, jamais. Le chargeur lit des octets, vérifie l'empreinte, n'accepte que des types de nombres listés.
- **Audit** : `audit_code` interdit déjà `pickle.load`. L'exception se déclare par fichier et par appel, jamais globalement : `EXCEPTIONS = {"entrainement/exporter_gy.py": {"pickle.load"}}`, et le test devient `appel in INTERDITS and appel not in EXCEPTIONS.get(chemin, ())`.

### 15.3 Lecture et écriture (`modeles/format_gy.py`)

```python
import hashlib, json, struct
from pathlib import Path
import numpy as np

MAGIE = b"GYMODEL1"
MAX_OCTETS = 10 * 1024 * 1024
DTYPES = {"float32": np.float32, "float16": np.float16, "int8": np.int8, "int32": np.int32}

def ecrire_gy(chemin, entete, tenseurs):
    entete, blocs, debut = dict(entete, tenseurs=[]), [], 0
    for nom, a in tenseurs.items():
        a = np.ascontiguousarray(a)
        entete["tenseurs"].append({"nom": nom, "dtype": a.dtype.name,
                                   "forme": list(a.shape), "debut": debut})
        blocs.append(a.tobytes())
        debut += len(blocs[-1])
    tete = json.dumps(entete, ensure_ascii=False, sort_keys=True).encode()
    corps = MAGIE + struct.pack("<Q", len(tete)) + tete + b"".join(blocs)
    if len(corps) + 32 > MAX_OCTETS:
        raise ValueError("modèle au-delà de 10 Mo")
    chemin = Path(chemin)
    partiel = chemin.with_suffix(".partiel")
    partiel.write_bytes(corps + hashlib.sha256(corps).digest())
    partiel.replace(chemin)

def lire_gy(chemin):
    donnees = Path(chemin).read_bytes()
    if len(donnees) > MAX_OCTETS or donnees[:8] != MAGIE:
        raise ValueError(".gy invalide")
    corps = donnees[:-32]
    if hashlib.sha256(corps).digest() != donnees[-32:]:
        raise ValueError("empreinte incorrecte")
    (n,) = struct.unpack_from("<Q", corps, 8)
    entete = json.loads(corps[16:16 + n])
    base = 16 + n
    poids = {}
    for t in entete["tenseurs"]:
        taille = int(np.prod(t["forme"]))
        a = np.frombuffer(corps, dtype=DTYPES[t["dtype"]], count=taille, offset=base + t["debut"])
        poids[t["nom"]] = a.reshape(t["forme"])      # lecture seule : le modèle chargé est immuable
    return entete, poids
```

## 16. Contexte et code produit

Black Ops est le générateur des autres : **il rend le code, Python, Serena ou agentgy l'exécutent**. Pour que ce code tombe juste, le modèle reçoit avec la demande un descripteur compact du contexte.

### 16.1 Contexte de construction (Serena)

Où suis-je : quel fichier, quel bloc, qu'y a-t-il autour. Le plan change selon le type de bloc (`django_view`, `class`, `template`, etc.) et évite les doublons avec ce qui existe déjà.

```json
{"contexte":{"domaine":"serena","fichier":"clients/views.py","langage":"python",
 "bloc":{"type":"django_view","nom":"liste_clients","lignes":[120,148]},
 "voisinage":{"imports":["django.shortcuts.render"],"symboles":["Client","ClientForm"]}}}
```

### 16.2 Contexte de données (agentgy)

Sur quel dataset suis-je et quelle est sa structure : **la structure seulement, jamais les valeurs**.

```json
{"contexte":{"domaine":"agentgy","dataset":{"lignes":12000,
 "colonnes":[{"nom":"montant","type":"numerique","manquants":0.02},
             {"nom":"region","type":"categorie","modalites":7}]}}}
```

Le plan désigne les colonnes par **type et rang**, pas par nom : `{"id":"gabarit:correlations","args":{"colonnes":{"type":"numerique"}}}`. Le code assemblé résout la sélection à l'exécution sur le vrai dataframe. Un nom de colonne n'apparaît dans le code que s'il vient d'un paramètre de la demande, ce qui respecte la règle « aucun nom de colonne en dur ».

### 16.3 Une compétence, un sens

Un modèle peut combiner plusieurs modules (pandas, scipy et matplotlib pour `graphique_bi`), mais il représente **une seule compétence**. Critère pratique : si deux sorties n'ont pas le même contrat (section 10), ce sont deux compétences. La liste des modules autorisés est dans `competence.json`.

### 16.4 Imports dans les fonctions

Chaque fonction produite porte ses imports :

```python
def correlations(dataframe):
    import numpy as np
    import pandas as pd
    ...
```

La fonction est autonome : on peut la coller dans un bloc de Serena ou l'exécuter dans le bac à sable d'agentgy sans dépendre d'un en-tête de fichier. `verificateur.py` relève tous les `Import` et `ImportFrom` par AST, où qu'ils soient, et les compare à la liste du canal (section 10.2). L'exemple de la section 5 se produit désormais sous cette forme. Précision : après le premier import, Python garde le module dans `sys.modules` ; ce qui est « relâché » est l'espace de noms, et le coût d'import n'est payé qu'une fois.

### 16.5 Performance

Le modèle ne produit pas le code : il produit un **plan** (quelques dizaines de jetons), que l'assembleur développe en code de façon déterministe. C'est pourquoi une fonction de 10 lignes apparaît presque instantanément. Avec 2,6 millions de paramètres, 100 jetons par seconde est largement à portée ; les vrais risques sont ailleurs :

- **Compilation JAX au premier appel** (plusieurs secondes) : le chargement d'une version inclut un échauffement sur des longueurs fixes, avec cache de compilation sur disque.
- **Surcoût Python par jeton** : la boucle de génération entière tourne dans `jax.jit` (`lax.while_loop` ou `lax.scan`).
- **Cœurs partagés** entre les tâches parallèles et le worker d'entraînement.

`eval/` gagne un volet de performance : l'activation d'une version exige une latence p95 sous le seuil, mesurée avec 4 tâches simultanées, et la valeur est gardée dans `VersionModele.latence_p95_ms`.

## 17. À fixer

1. Format exact des clés dans les prompts de Serena et de l'agent.
2. Seuil de réussite par compétence.
3. Processeur et RAM de la machine.
4. Canaux à texte libre (`explain`, `log_analysis`, `business_process`, `traduction`, `chatbot`, `resume_rapport`) : Black Ops « ne parle pas ». Les laisser à un autre modèle, ou les sortir du périmètre ?
5. Une classe qui demande plusieurs compétences : profondeur maximale d'un chantier.
6. Nombre maximal de tâches en parallèle (dépend du processeur).
7. Paquet `python3-rpm` présent ? Sinon l'inventaire passe par la ligne de commande, comme dans l'exemple.
8. Seuil qui déclenche « entraînement conseillé » (taux d'échec, nombre de réparations).
9. Emplacement du contexte (16.1, 16.2) dans la requête : bloc JSON balisé dans le prompt, même forme pour les deux clients.
10. Latence cible : point de départ de 100 jetons de plan par seconde et par tâche, avec 4 tâches simultanées ; à confirmer par mesure sur la machine.
11. Compétence absente : Black Ops refuse (`competence_absente`) ; le client décide s'il se tourne vers un autre générateur.
12. Réentraînement : le dataset se construit seul ; le lancement reste-t-il manuel (13.2) ou devient-il automatique sous conditions ?
13. `env_hash` sur tout `rpm -qa` : toute mise à jour périme tous les modèles, et une mise à jour par pip passe inaperçue. Une empreinte par compétence (signatures des actions de `actions.txt`) éviterait les deux.
14. `audit_code` par liste noire se contourne (`from os import system`) : passer à une liste blanche d'imports et d'appels ?
15. Canaux de génération libre (`bloc_modifier`, `cpp_optimize`, `fichier_entier`, `projet_complet`, `agent_autonome`…) : un plan d'ID et des gabarits ne les couvrent pas. Les confier à un générateur plus gros ?
16. Nombre maximal d'essais dans la boucle 19.3 avant de s'arrêter et de te rendre la main.

## 18. Noms et variables

La demande nomme les actions et les variables. `moteur/masquage.py` remplace les valeurs **avant** le modèle, et `assembleur.py` les remet **après** : le modèle reconnaît l'intention et range les variables, il ne recopie rien.

| Étape | Contenu |
|---|---|
| Demande | `mets a.png et b.png dans un pdf intitulé Chantier` |
| Vu par le modèle | `mets FICHIER_1 et FICHIER_2 dans un pdf intitulé TITRE_1` |
| Plan | `{"id":"gabarit:creer_pdf","args":{"titre":"TITRE_1","images":["FICHIER_1","FICHIER_2"]}}` |
| Code | Les vraies valeurs sont remises, écrites comme littéraux Python échappés (`repr`) |

- `generer.py` produit les exemples avec des noms et des valeurs variés.
- `eval/` contient aussi des demandes **écrites à la main**, pour ne pas mesurer seulement les gabarits de phrases.
- Une valeur obligatoire absente donne un refus qui la nomme (`motif: parametre_manquant`), jamais une valeur inventée. Un paramètre qui a une valeur par défaut dans le gabarit (ex. `sortie`) la prend.

## 19. Boucle autonome et maintenance

```
demande -> plan -> code -> test -> résultat vérifié ? -- oui --> dataset, tâche suivante
                    ^                      |
                    |                     non
                    +--- correction <--- diagnostic des logs
```

### 19.1 Dataset qui se construit seul

- **Domaine inexploré** (aucun modèle) : `generer.py` part du catalogue et de l'inventaire, exécute, et ne garde que le validé ; puis entraînement initial.
- **Modèle inexpérimenté** : les échecs, les corrections et les cas nouveaux s'ajoutent ; puis affinage.
- Les cas d'`eval/` n'entrent **jamais** dans le dataset.

### 19.2 Vérifier le résultat, pas seulement l'exécution

Un code qui s'exécute n'est pas forcément juste. Chaque compétence fournit `verifier(demande, resultat)`. Pour `creer_pdf` : le fichier existe, il a une page par image lisible, il contient le titre. Seul un résultat vérifié entre dans le dataset.

**État (21 décembre 2026)** : fait pour `creer_pdf` dans `competences/creer_pdf/verificateur.py` (`verifier(demande, resultat)` rend la liste des motifs d'échec : `fichier_absent`, `pdf_illisible`, `aucune_page`, `pages_incorrectes`, `titre_absent`). `entrainement/cas.py` l'applique à chaque cas normal, et `eval/pieges.jsonl` contient des PDF falsifiés (champ `sabotage`) que la vérification doit rejeter. Contrôlé par mutation : un gabarit sans titre ou sans dernière page fait tomber le score.

### 19.3 Des logs à la correction

`moteur/diagnostic.py` applique d'abord des règles fixes ; le modèle n'intervient que si aucune ne suffit. Les logs sont masqués (secrets) avant d'être conservés.

| Panne | Exemple | Suite |
|---|---|---|
| Mauvais paramètre | `TypeError`, `FileNotFoundError` | Black Ops corrige et renvoie le code de test |
| Mauvaise action | Résultat non conforme à 19.2 | Black Ops change de plan ; le cas sert à l'affinage |
| Paquet ou action manquante | `ModuleNotFoundError` | Black Ops le signale ; installation ou mise à jour du catalogue après ta confirmation |
| Bug dans un gabarit | Le plan est juste, le code échoue | Signalé avec les logs : correction par toi ou par un générateur plus gros |

### 19.4 Utilisateur et administrateur

Black Ops guide la maintenance par des motifs de refus précis, des diagnostics et des propositions (`GET /v1/health` : entraînement conseillé, paquets manquants, gabarits en échec). Il **propose**, tu confirmes : aucune activation de modèle ni modification du système sans ton accord.

## 20. Black Ops dans le projet : même regard que Serena

Black Ops ne reçoit pas seulement une demande : il sait **où il est**. Avec Serena, il est toujours dans un projet. Avec agentgy, il est toujours sur un dataset. Il ne voit que du code (ou la structure d'un dataset) et ne rend que du code.

### 20.1 Contexte de session

Le client déclare, à chaque demande (même bloc JSON balisé que 16.1 et 16.2), l'endroit où il se trouve. Le demandeur vient toujours du jeton.

```json
{"contexte":{"domaine":"serena","projet":{"racine":"/home/gy/projets/gscode","langage":"python"},
 "cible":{"fichier":"clients/views.py","bloc":{"type":"django_view","nom":"liste_clients","lignes":[120,148]},"portee":"bloc"}}}
```

```json
{"contexte":{"domaine":"agentgy","dataset":{"id":"ventes_2026","lignes":12000,"colonnes":[...]}}}
```

- `portee` vaut `bloc`, `fichier` ou `projet`. Black Ops en déduit la forme du rendu : un bloc seul, un fichier complet, ou plusieurs fichiers. Il ne demande pas à l'utilisateur de le dire.
- Le modèle reçoit un descripteur compact ; le détail se lit à la demande (20.2).
- Les chemins sont toujours relatifs à `racine`. Rien hors de `racine` n'est lisible.

### 20.2 Actions d'exploration (lecture seule)

Black Ops n'a pas besoin que tout le projet arrive dans la requête : il l'explore lui-même, comme un développeur, avant de planifier.

| Action | Rend |
|---|---|
| `projet:arborescence` | Fichiers du projet (hors `.git`, `__pycache__`, environnements) |
| `projet:symboles` | Fonctions, classes, signatures d'un fichier, par AST |
| `projet:lire_bloc` | Code d'un bloc précis |
| `projet:lire_fichier` | Code d'un fichier |
| `projet:references` | Où un symbole est défini et utilisé |
| `projet:imports` | Imports d'un fichier et dépendances internes |
| `dataset:structure` | Types, manquants, modalités (jamais les valeurs) |

Elles entrent dans `catalogue/actions.jsonl` avec `effets: ["lit"]` et le domaine du client. Un chantier commence par des tâches d'exploration (parallèles), puis le plan de construction s'appuie sur ce qui a été lu. Pas de plafond arbitraire : le nombre de fichiers et de blocs lus dépend de la demande ; seuls la racine et les secrets masqués bornent la lecture.

### 20.3 Lire le code de Serena et d'agentgy

Les deux logiciels sont des projets comme les autres. Leur code est lu par AST (déjà prévu en section 14), mais aussi **en direct** par les actions de 20.2 : Black Ops comprend ainsi comment Serena fonctionne (nettoyeurs, canaux, extensions) sans que cela soit figé dans les poids. Quand le code de Serena change, `catalogue.py` régénère les actions du domaine `serena` et l'empreinte de ce domaine change.

### 20.4 Modifier le code d'un projet, de Serena ou d'agentgy

Même mécanique pour tous : une demande de correction (« à tel endroit ça ne marche pas, modifie ») devient un chantier d'écriture.

1. Exploration du fichier et de ses références (20.2).
2. Plan de modification, puis code assemblé.
3. `audit_code` et `verificateur.py` sur le code produit.
4. Production d'un **patch** (diff), jamais d'écrasement direct : écriture dans un fichier temporaire puis renommage, copie de l'original gardée.
5. Test de relecture (le fichier s'importe, la syntaxe est valide ; test du projet s'il existe).
6. Journal dans `Tache` : fichier, patch, version du modèle, résultat. Retour arrière possible par l'action `projet:annuler`.

Action ajoutée : `projet:appliquer_patch` (effet `ecrit`).

**À trancher.** Tu parles de mise à jour « en silence ». Le cahier dit ailleurs (sections 7 et 19.4) que toute action qui modifie le système demande confirmation. Je propose de séparer :

- Dans le **projet ouvert par l'utilisateur** (celui sur lequel il travaille avec Serena) : l'écriture se fait directement, car c'est exactement ce qu'il a demandé, avec patch et retour arrière.
- Sur le **code de Serena ou d'agentgy eux-mêmes** : une modification qui touche l'outil qui fait tourner Black Ops ne s'applique qu'après ta confirmation (une seule fois par demande), ou dans une copie que tu bascules ensuite. Sinon une erreur dans le patch peut casser le client, et donc le moyen de la corriger.

### 20.5 Effet sur les canaux libres (17.4 et 17.15)

Avec 20.1 et 20.2, la forme du rendu (bloc, fichier entier, projet) et son emplacement sont connus ; `bloc_modifier`, `fichier_entier`, `projet_complet` et `contextual_modify` deviennent des chantiers : explorer, planifier, assembler, vérifier. Ce qui reste hors de portée d'un modèle de 10 Mo : écrire la **logique libre** d'un corps de fonction qu'aucun gabarit ne couvre. Pour ce cas, trois options à choisir :

- gabarits plus nombreux, construits à partir du code déjà présent dans le projet (copier le style et les motifs existants) ;
- refus précis (`motif: hors_gabarit`) et renvoi vers un générateur plus gros ;
- les deux, dans cet ordre.

Les textes libres (`explain`, `traduction`, `chatbot`…) restent la question 17.4.

### 20.6 Tables et ordre de construction

- `Requete` gagne `contexte` (JSON : domaine, racine, cible, portée).
- `Tache` garde la liste des fichiers lus et modifiés.
- Nouvelle table `Modification` : tache, fichier, empreinte avant, empreinte après, patch, annulée (oui/non).

| # | À coder | Terminé quand |
|---|---|---|
| 16 | Contexte de session (20.1) dans `entree.py` | Le même texte donne un bloc, un fichier ou un projet selon `portee` |
| 17 | Actions `projet:*` et `dataset:structure` (20.2) | Un chantier lit seul les fichiers dont il a besoin ; rien n'est lu hors de la racine |
| 18 | `projet:appliquer_patch` et `projet:annuler` (20.4) | Une modification est appliquée, testée, puis annulée à l'identique |
| 19 | Domaine `serena` rafraîchi en direct (20.3) | Un changement dans Serena modifie les actions du domaine sans réentraîner les autres |

### 20.7 À fixer

18. Confirmation pour les modifications de Serena et d'agentgy eux-mêmes (20.4).
19. Que faire des canaux sans gabarit (20.5).
20. Comment le client envoie la racine du projet quand Serena et Black Ops tournent sur des machines différentes (le serveur ne lit alors que ce que Serena lui transmet).

## 21. Compétences scientifiques : l'attente et l'écart

Pour `creer_pdf`, le catalogue suffit : l'action et son résultat se vérifient (le PDF a une page par image). Pour une fonction de physique, de chimie ou de biologie, le catalogue ne dit pas **quel résultat attendre**. C'est le vrai point critique.

### 21.1 Où vit la science

Un modèle de 10 Mo (environ 2,6 millions de paramètres) ne contient pas la physique, comme il ne contient pas le RPM (section 12.1). Même partage :

| Élément | Contient | Nature |
|---|---|---|
| `references/` | Constantes, unités, formules, tables (masses molaires, périodique…), chacune avec sa **source** | Exact, versionné, relu par l'environnement |
| `oracles/` | Pour chaque famille de fonctions : solution de référence, invariants, cas limites | Du code, exécuté |
| Modèle | Quelle propriété vérifier pour quelle famille, quelle expérience lancer quand le résultat surprend | Savoir-faire |

Black Ops ne « sait » pas qu'une chute libre donne `0.5*g*t²`. Il sait que la famille `mecanique_chute` a un oracle, le consulte, et compare. La vérité vient de l'exécution, jamais des poids.

### 21.2 D'où vient le résultat attendu

Quatre sources, de la plus sûre à la moins sûre :

| Source | Exemple | Test |
|---|---|---|
| Forme fermée | chute libre, gaz parfait, décroissance radioactive, moyenne et variance | La fonction produite égale l'oracle sur des entrées tirées au hasard, à tolérance donnée |
| Invariants | énergie conservée, masse équilibrée dans une réaction, probabilités entre 0 et 1 qui somment à 1, monotonie, symétrie | Propriété vérifiée sur beaucoup d'entrées |
| Cas limites | `t=0`, `m→0`, concentration nulle, grandes valeurs | Comportement connu à l'avance |
| Deux méthodes indépendantes | intégration numérique contre formule analytique | Elles doivent concorder |

Pas de source : le résultat est rendu avec la mention `verifie: false`, jamais présenté comme sûr (21.6).

### 21.3 Fiche d'attente

Tout code scientifique sort **avec** son attente, fixée avant l'exécution :

```json
{"famille":"mecanique_chute","grandeur":"vitesse","unite":"m/s",
 "methode":"oracle:chute_libre","entrees":{"t":3.0,"g":9.81},
 "attendu":29.43,"tolerance_rel":1e-9,
 "invariants":["positif_si_t_positif","croissant_en_t"],
 "cas_limites":[{"t":0,"attendu":0}]}
```

Le plan de Black Ops est : action + fiche d'attente. L'exécution produit le résultat ; `verificateur.py` le compare.

### 21.4 Quand le résultat diffère : la méthode

L'environnement est sous contrôle total, donc Black Ops **mène des expériences** au lieu de deviner. Il classe d'abord l'écart par son rapport `obtenu / attendu` :

| Signature de l'écart | Hypothèse | Expérience (action de lecture seule) |
|---|---|---|
| Facteur 10ⁿ, 1000, 2π, 180/π, 3600 | Unités ou conversion (degrés/radians, g/kg) | `sci:verifier_unites` |
| NaN, infini, signe inversé, erreur de domaine | Entrée hors domaine | `sci:cas_limite` |
| Écart qui change quand on divise le pas par deux | Erreur numérique (pas de temps, flottants, instabilité) | `sci:raffiner_pas` |
| Écart stable sur toutes les entrées | Erreur de formule | `sci:bissecter` : comparer chaque étape intermédiaire à l'oracle |
| Écart seulement sur certaines entrées | Branche non couverte, cas limite | `sci:balayage` sur la plage |
| Deux méthodes indépendantes s'accordent sur un résultat **autre** que l'attente | **L'attente est fausse** | Revoir la fiche, pas le code |

Le modèle choisit l'expérience ; l'environnement tranche. Chaque expérience est une action du catalogue (effet `lit`), donc filtrée, auditée et tracée comme les autres. La cause trouvée et la correction entrent dans `reparations.jsonl` après revérification. La profondeur maximale de la boucle est celle du point 16.

### 21.5 Ce que le modèle apprend

Pas les sciences : **la méthode**. Dataset par compétence, toujours exécuté et validé (19.1) :

- `famille -> oracle et invariants` ;
- `code + attente -> résultat -> diagnostic -> correction`.

`eval/pieges.jsonl` doit contenir : un code **faux qui s'exécute sans erreur** (oubli du carré, degrés pris pour des radians), un code juste avec une **attente fausse**, une fonction sans oracle (doit sortir `verifie: false`), et une valeur hors domaine.

### 21.6 Les limites, à dire sans détour

- L'environnement contrôle le **calcul**, pas la **vérité du monde**. En biologie et en chimie, Black Ops vérifie qu'un script respecte des lois et des tables (stœchiométrie, bilans, bornes, conservation). Il ne remplace pas une expérience réelle, ni une simulation du vivant.
- Sans oracle ni invariant, il n'a **pas le droit** de dire « vérifié ». Motif `attente_inconnue`, ou résultat rendu avec `verifie: false`.
- Un oracle faux est pire qu'un oracle absent : il valide du code faux. Les oracles sont écrits et relus par toi, versionnés, et chaque référence porte sa source.

### 21.7 Domaine, tables et histoire

Nouveau domaine `sciences` (section 14), avec une compétence par discipline : `mathematiques`, `physique`, `chimie`, `biologie`, chacune un `.gy` et son paquet `references/` + `oracles/`. **L'histoire est mise à l'écart** : un fait daté se vérifie par recoupement de sources, pas par exécution. Elle viendra plus tard, comme base de faits sourcés consultée par le modèle, jamais comme poids.

Tables ajoutées (section 11.3) :

| Table | Champs principaux | Rôle |
|---|---|---|
| `Reference` | slug, domaine, valeur ou formule, unite, source, version | Une constante, une formule, une table |
| `Oracle` | famille, competence, chemin, version | Solution de référence et invariants d'une famille |
| `Attente` | tache, fiche (JSON), obtenu, ecart, verdict | Une comparaison, réussie ou non |
| `Ecart` | attente, hypothese, experience, cause, correction | Le diagnostic mené |

### 21.8 Ordre de construction

| # | À coder | Terminé quand |
|---|---|---|
| 20 | `references/` et `oracles/` pour **une** famille (`mecanique_chute`) | L'oracle égale la formule sur des entrées aléatoires ; une constante sans source est refusée |
| 21 | Fiche d'attente et comparaison dans `verificateur.py` | Un code faux qui s'exécute sans erreur est rejeté |
| 22 | Actions `sci:*` et classification de l'écart | Chaque panne provoquée (unités, pas, formule, domaine, attente fausse) est classée et corrigée ou signalée |
| 23 | Compétence `physique` entraînée sur les familles 20 à 22 | Normaux au seuil, tous les pièges passés, `verifie: false` quand il n'y a pas d'oracle |

Comme pour le reste : les étapes 20 à 22 d'abord **sans modèle**. Le modèle n'arrive qu'ensuite, pour choisir l'oracle et l'expérience.

### 21.9 À fixer

21. Liste des familles de départ en physique, chimie et biologie (commencer petit : trois par discipline).
22. Qui écrit les oracles, et comment tu les relis. Sont-ils générés par un plus gros modèle puis validés par toi ?
23. Bibliothèques disponibles pour les unités et le calcul symbolique : `scipy.constants` existe avec scipy ; la présence de sympy et de pint est **à vérifier** sur ta machine (section 9).
24. Tolérance par famille (relative, absolue, nombre d'entrées aléatoires).

## 22. Auto-entraînement : lacunes, entraînement à chaud, toile de modèles

Ce que cette section change : Black Ops ne se contente plus de **conseiller** l'entraînement (13.2) ; il constate ce qui lui manque, entraîne, et s'en sert. Les garde-fous (éval, pièges, retour arrière) restent ceux de 11.6.

### 22.1 Compétence et micro-modèle (corrigé par la section 24)

Une **compétence** est une compétence humaine : *gérer les dossiers*, *gérer les images*. Ce n'est ni une action (« créer un dossier »), ni un outil, ni un script. Elle est **découverte** par introspection (section 24) ; le **micro-modèle** est le savoir-faire entraîné sur elle ; le **projet** est assemblé dans Serena.

| Élément | Nature | Exemple |
|---|---|---|
| **Action** | Fonction du catalogue | `os.makedirs` |
| **Outil** | Fonction ou classe d'un sac, parfois composée (23) | `creer_pdf` |
| **Compétence** | Famille d'outils sur un type d'objet, découverte (24) | gérer les images |
| **Micro-modèle** | Poids <= 10 Mo, un par compétence | choisit le plan dans la compétence |

- Ce que Black Ops rend est une **pièce** (fonction, classe, bloc, fichier, script) ; Serena assemble le projet.
- Une compétence **fonctionne sans modèle** quand l'entrée est du Python (13.2). Le micro-modèle ne sert qu'à passer de la langue naturelle au plan.
- Un micro-modèle ne comprend rien hors de sa compétence : il rend un plan ou `refus: hors_domaine`.

### 22.2 Introspection : trouver ce qui manque

`introspection/lacunes.py` (lecture seule) compare quatre sources et produit une liste de **lacunes** classées :

| Source | Lacune détectée |
|---|---|
| Catalogue (`actions.jsonl`) | Actions qu'aucune compétence ne couvre |
| `Tache` | Refus `competence_absente` répétés (17.11) |
| `Tache` | Taux d'échec ou de correction d'une version au-dessus du seuil |
| `env_hash` par compétence (17.13) | Version périmée après changement du catalogue |

```json
{"lacune":"creer_pdf.fusion","type":"competence_absente","occurrences":14,"priorite":0.8,"action":"entrainer"}
```

Chaque lacune a un **type** (`absente`, `defaillante`, `perimee`) qui donne son traitement (22.3).

### 22.3 Cycle de vie étendu

```
lacune -> dataset auto (19.1) -> entrainement -> candidat -> eval -> actif
            ^                                                    |
            +---------- reparations / échecs réels <-------------+
```

| Type | Traitement |
|---|---|
| `absente` | Génération du dataset depuis le catalogue (exécuté, validé), entraînement initial |
| `defaillante` | Ajout des réparations au dataset, **affinage** depuis les poids actifs (parent conservé) |
| `perimee` | Réentraînement complet (11.6) |

**Entraînement à chaud.** Si une demande tombe sur une lacune `absente` :

1. Réponse immédiate `statut: en_attente`, avec numéro de chantier et estimation de durée. Pas de blocage de l'API.
2. Entraînement en arrière-plan (un cœur, 13.1) ; la demande reste dans la file.
3. Le candidat est activé **seulement** si normaux au seuil, **tous les pièges** passés (11.6).
4. La demande est rejouée avec le nouveau modèle ; si l'éval échoue, refus précis `motif: entrainement_echoue` avec le journal.

Garde-fous communs : `etat.py` appliqué à lui-même (13.1, `motif: ressources`), **un seul entraînement à la fois**, plafond d'entraînements par jour, pas de nouvel entraînement tant que le précédent du même domaine n'est pas jugé.

**À trancher (conflit avec 13.2 et 19.4).** Le cahier dit « jamais de lancement automatique » et « aucune activation sans ton accord ». Ta demande l'inverse. Proposition :

- **Automatique** : entraîner une compétence **absente** (aucune version active à casser) ; affiner une compétence défaillante, **en candidat** ; activer un modèle neuf si l'éval passe.
- **Avec ta confirmation** : remplacer une version **active** par une autre ; tout ce qui modifie le système (19.3) ; le code de Serena ou d'agentgy (20.4).
- Dans les deux cas : plafond quotidien, journal dans `Entrainement`, retour arrière (11.6).

### 22.4 Une toile de modèles hachée

Chaque version est un **bloc** ; les blocs forment un graphe (parent, dataset, env). Ce n'est pas une blockchain distribuée : pas de consensus, un seul écrivain. C'est une **chaîne de hachage** (type Merkle), qui rend toute altération détectable.

```python
import hashlib, json

def hacher(octets):
    return hashlib.sha256(octets).hexdigest()

def bloc(version, poids, parent, dataset, env_hash, score):
    """Empreinte d'un bloc : tout ce qui définit la version, plus le hachage du parent."""
    corps = {
        "competence": version["competence"], "numero": version["numero"],
        "poids": hacher(poids), "parent": parent,          # hachage du bloc parent ou None
        "dataset": dataset, "env_hash": env_hash,
        "score_eval": round(score, 6),
    }
    corps["hash"] = hacher(json.dumps(corps, sort_keys=True).encode())
    return corps
```

- Le hachage du bloc va dans l'en-tête du `.gy` (15.1) et dans la table `Bloc` (champ `parent` = hachage du parent, `liens` = blocs d'autres compétences dont il dépend).
- **Vérification au chargement** : poids relus, hachage recalculé ; s'il diffère, la version est refusée et signalée. Idem pour toute la lignée jusqu'à la racine, au démarrage.
- La **toile** : une compétence qui en appelle une autre (chantier, 11.5) enregistre le lien ; si un bloc est révoqué, les dépendants sont marqués à revoir.
- Registre en **ajout seulement** : une version supprimée (11.6) garde son bloc (sans poids), la chaîne reste vérifiable.

### 22.5 Moins de 500 Mo de RAM

Budget global, mesuré, jamais supposé :

| Poste | Plafond |
|---|---|
| Processus API + orchestrateur | 150 Mo |
| Modèles chargés (LRU) | 100 Mo (10 modèles de 10 Mo, 20 en float16) |
| Entraînement (un seul à la fois) | 200 Mo |
| Marge | 50 Mo |

- `Registre` (11.7) devient un **cache LRU avec budget** : `prendre()` charge si absent, évince le moins récent quand le budget est dépassé. Un modèle en cours d'usage n'est jamais évincé (compteur de références).
- Plus de copies par processus gunicorn : **un processus de modèles**, ou chargement par `mmap` des poids (partagés en lecture seule).
- L'entraînement utilise de petits lots et des points de reprise (13.1) ; si le budget est dépassé, `motif: ressources`, aucune tentative de contournement.
- `GET /v1/health` expose la RAM utilisée, le nombre de modèles chargés, le rang de chaque lacune.

```python
from collections import OrderedDict
import threading

class RegistreBorne:
    """Cache de modèles immuables, borné en octets ; le plus ancien non utilisé sort en premier."""
    def __init__(self, charger, budget_octets):
        self._charger, self._budget = charger, budget_octets
        self._modeles = OrderedDict()      # competence -> [modele, taille, utilisations]
        self._verrou = threading.Lock()

    def prendre(self, competence):
        with self._verrou:
            if competence in self._modeles:
                self._modeles.move_to_end(competence)
                entree = self._modeles[competence]
            else:
                modele, taille = self._charger(competence)
                entree = self._modeles[competence] = [modele, taille, 0]
                self._evincer()
            entree[2] += 1
            return entree

    def rendre(self, entree):
        with self._verrou:
            entree[2] -= 1

    def _evincer(self):
        while sum(e[1] for e in self._modeles.values()) > self._budget:
            libre = next((c for c, e in self._modeles.items() if e[2] == 0), None)
            if libre is None:
                raise MemoryError("budget dépassé : tous les modèles sont en cours d'usage")
            del self._modeles[libre]
```

### 22.6 Orchestration « en fourmilière »

Pas de chef qui comprend tout : des **agents simples** qui lisent et écrivent dans des tables partagées.

| Agent | Rôle | Lit | Écrit |
|---|---|---|---|
| Éclaireur | Introspection, liste des lacunes (22.2) | catalogue, `Tache` | `Lacune` |
| Forgeron | Génère et valide le dataset (19.1) | `Lacune`, catalogue | `JeuDonnees` |
| Entraîneur | Entraîne ou affine (22.3), un à la fois | `JeuDonnees` | `VersionModele`, `Bloc` |
| Juge | Évaluation, activation (11.6) | `eval/` | statut de la version |
| Ouvrière | Exécute les tâches d'un chantier avec le modèle de sa compétence | `Tache` | `Tache` |
| Gardien | Vérifie la chaîne (22.4) et le budget RAM (22.5) | `Bloc`, `etat.py` | alertes |

Chaque agent prend un travail dans une file, le marque en cours, le rend fini : la **file** coordonne, aucun agent n'en appelle un autre. Un agent qui tombe laisse son travail reprendre après un délai. Le nombre d'ouvrières parallèles est borné par la RAM (17.6).

### 22.7 Tables et ordre de construction

Tables ajoutées (11.3) :

| Table | Champs principaux | Rôle |
|---|---|---|
| `Lacune` | slug, type, occurrences, priorite, statut | Ce qui manque ou défaille |
| `Bloc` | hash, version, parent, liens (JSON), env_hash, cree | Un maillon de la toile |
| `FileTravail` | agent, charge (JSON), statut, essais, reprise_apres | Coordination des agents |

| # | À coder | Terminé quand |
|---|---|---|
| 24 | `Bloc` et hachage dans `format_gy.py` (22.4) | Un octet modifié dans un `.gy` fait refuser la version et toute sa descendance |
| 25 | `RegistreBorne` (22.5) | Charger 30 modèles ne dépasse pas le budget ; un modèle en usage n'est jamais évincé |
| 26 | `introspection/lacunes.py` (22.2) | Une compétence retirée est détectée comme `absente`, une version périmée comme `perimee` |
| 27 | Entraînement à chaud (22.3) | Une demande sur une compétence absente reçoit `en_attente`, puis le résultat après entraînement |
| 28 | Agents et `FileTravail` (22.6) | Un agent tué en cours de travail : le travail est repris, sans doublon |
| 29 | Plafonds et mesure de la RAM sous charge | Un chantier complet reste sous 500 Mo (mesure `ps`/`/proc`) |

Les étapes 24 à 26 d'abord **sans entraînement réel** : le modèle n'arrive qu'au 27.

### 22.8 À fixer

25. Automatique ou confirmé : adopter la répartition de 22.3 (12 et 18 deviennent résolus) ?
26. Plafond quotidien d'entraînements, et durée maximale tolérée pour un entraînement à chaud (temps d'attente acceptable pour l'utilisateur).
27. Un seul processus de modèles ou `mmap` partagé : dépend de gunicorn et de la machine (17.3).
28. Qui valide un micro-domaine nouveau : y a-t-il une liste de domaines autorisés, ou l'éclaireur peut-il en créer ? (Sans liste, la toile peut grossir sans limite.)
29. Seuil d'erreur qui déclenche l'affinage (17.8), mesuré sur combien de tâches.

## 23. La vision Python : sacs, outils, actions

Black Ops voit le monde comme Python le voit. Pas de langage intermédiaire inventé : le plan, le catalogue et le code produit parlent la même langue.

### 23.1 Le vocabulaire

| Mot | En Python | Dans Black Ops |
|---|---|---|
| **Sac** | module ou paquet (`import x`) | Ce qu'on ouvre pour trouver des outils |
| **Outil** | fonction ou classe d'un sac | Ce qu'on prend pour faire |
| **Action** | fonction ou méthode appelée | Une ligne du plan (ID du catalogue) |
| **Objet** | instance d'une classe | Valeur qui vit entre deux actions, liée à une variable |
| **Commande Linux** | fonction (règle 1) | `cmd:df`, enveloppée dans le sac `cmd` |

Les ID actuels disent déjà cela : `py:reportlab.pdfgen.canvas.Canvas.drawImage` se lit sac → classe → méthode.

### 23.2 Le plan devient un petit Python

Le plan reste du JSON court, mais ses opérations sont celles de Python :

| Op | Équivalent | Rôle |
|---|---|---|
| `ouvrir` | `import` | Ouvre un sac |
| `prendre` | `from sac import outil` | Récupère un outil dans le sac ouvert |
| `instancier` | `Classe(...)` | Crée un objet |
| `appeler` | `f(...)`, `objet.m(...)` | Exécute une action |
| `definir` | `def` / `class` | Crée un outil (23.4) |
| `pour_chaque`, `si` | `for`, `if` | Seules structures de contrôle, sur variables du plan |

```json
{"plan":[
 {"op":"ouvrir","sac":"reportlab.pdfgen.canvas","as":"s1"},
 {"op":"prendre","de":"s1","nom":"Canvas","as":"Canvas"},
 {"op":"instancier","outil":"Canvas","args":{"filename":"$sortie"},"as":"page"},
 {"op":"pour_chaque","dans":"$images","as":"img","faire":[
   {"op":"appeler","sur":"page","methode":"drawImage","args":{"image":"$img","x":40,"y":80}},
   {"op":"appeler","sur":"page","methode":"showPage"}]},
 {"op":"appeler","sur":"page","methode":"save"}]}
```

L'assembleur écrit les `import` **dans** la fonction (16.4). Pas de boucle libre ni d'expression arbitraire : un plan reste vérifiable avant d'être exécuté.

### 23.3 Ouvrir le sac : décodage contraint

Le modèle ne choisit pas parmi tout le catalogue. Il choisit un **sac**, l'ouvre, puis ne peut nommer que ce qu'il y trouve.

```
sac (dizaines) -> outil du sac (dizaines) -> méthode (dizaines) -> arguments
```

- À chaque pas, un **masque** interdit tout ID absent du sac ouvert : le modèle ne peut pas halluciner une action. Le choix se fait parmi quelques dizaines de possibilités, pas des milliers, ce qui explique qu'un modèle de 2,6 M de paramètres suffise.
- **Une compétence est une famille d'outils, souvent de plusieurs sacs** (24.2). Elle définit le périmètre d'un micro-modèle (22.1) et son masque.
- Ce que fournit Python gratuitement : `inspect.signature` (paramètres), `inspect.getdoc`, les annotations de type (`recoit`/`rend`), `importlib.util.find_spec` (présence).

```python
import importlib, inspect

def ouvrir(sac):
    """Contenu d'un sac : ses fonctions et ses classes publiques, avec leur signature."""
    module = importlib.import_module(sac)
    outils = {}
    for nom, obj in inspect.getmembers(module):
        if nom.startswith("_") or not (inspect.isfunction(obj) or inspect.isclass(obj)):
            continue
        try:
            outils[nom] = str(inspect.signature(obj))
        except (TypeError, ValueError):
            outils[nom] = "(...)"
    return outils
```

**Attention : importer exécute le module.** L'inventaire des sacs se fait dans un **sous-processus** avec délai et plafond de mémoire (500 Mo, 22.5), jamais dans le processus de Black Ops.

### 23.4 Créer l'outil, le ranger, le réutiliser

```
besoin -> chercher dans les sacs ouverts -- trouvé --> utiliser
                    |
                  absent
                    v
   plan de composition -> code -> audit + tests -> ranger dans un sac -> disponible
```

1. **Chercher d'abord.** Par intention : signature, effets, docstring. Créer un doublon est une faute.
2. **Créer par composition.** L'outil est une fonction faite **uniquement d'actions du catalogue** (une suite d'appels), pas d'une logique nouvelle. La règle « il n'invente rien » est respectée : seules les actions existantes sont combinées.
3. **Ranger** dans un sac `outils.<domaine>`, avec sa fiche :

```json
{"id":"outil:projet.images.redimensionner","type":"python","params":["chemin","largeur"],
 "recoit":["chemin_image","nombre"],"rend":"chemin_image","effets":["ecrit"],
 "depend":["PIL.Image"],"tests":["tests/redimensionner.jsonl"],
 "source_hash":"…","usages":0,"echecs":0,"niveau":"projet"}
```

4. **Réutiliser** : l'outil est désormais une action comme les autres, cherchée et masquée comme elle.

Trois niveaux de vie :

| Niveau | Emplacement | Validation |
|---|---|---|
| Session | Mémoire du chantier | Aucune, jetable |
| Projet | `outils/` du projet de Serena | Tests + `audit_code`, écrit par patch (20.4) |
| Catalogue | Sac partagé de Black Ops | Tests + éval + ta confirmation, hachage en bloc (22.4) |

Un outil de projet utilisé souvent et sans échec est **proposé** à la promotion, jamais promu seul.

**Limite à dire sans détour (20.5).** Un outil qui demande une **logique nouvelle** (un algorithme, un calcul qu'aucune action ne couvre) dépasse un modèle de 10 Mo. Réponse : `motif: hors_gabarit`. La création d'outils est une composition, pas une invention.

### 23.5 Les objets : une vie à respecter

Un objet doit être ouvert, utilisé, puis fermé (`Canvas.save`, fichier fermé, connexion rendue). La fiche d'une classe porte son **contrat de vie** :

- constructeur ;
- méthodes de fin obligatoires (`save`, `close`) ;
- présence de `__enter__`/`__exit__` : l'assembleur écrit alors un `with`.

`verificateur.py` refuse un plan où un objet créé n'est pas fermé. Même esprit que l'écriture dans un fichier temporaire (section 5).

**Plan typé.** La sortie d'une action doit correspondre à l'entrée de la suivante (`rend` → `recoit`). Le plan est vérifié **avant** le code : une erreur du modèle est rattrapée sans rien exécuter.

### 23.6 Ce que Python donne gratuitement

| Besoin | Outil Python |
|---|---|
| Paramètres, types, documentation | `inspect`, annotations |
| Sacs présents ou absents | `importlib.util.find_spec`, `pkgutil` |
| Audit en liste blanche (17.14), diff des patchs | `ast` |
| Syntaxe du code produit | `py_compile` |
| Tests d'un outil | `doctest`, jeux d'exemples exécutés |
| Hachage de la toile | `hashlib` |

### 23.7 Tables et ordre de construction

| Table | Champs principaux | Rôle |
|---|---|---|
| `Sac` | nom, version, env_hash, source, statut | Un module connu |
| `Outil` | id, sac, niveau, fiche (JSON), source, empreinte, usages, echecs, statut | Un outil, créé ou découvert |

| # | À coder | Terminé quand |
|---|---|---|
| 30 | `introspection/sac.py` : ouvrir et inspecter, en sous-processus | Le sac `reportlab.pdfgen.canvas` donne le même contenu à deux lancements ; un module qui boucle est coupé par le délai |
| 31 | Plan à opérations et typage du plan (23.2, 23.5) | `creer_pdf` reconstruit depuis les opérations donne le même code que le gabarit ; un plan mal typé est rejeté |
| 32 | Contrat de vie des objets | Un `Canvas` jamais sauvegardé est refusé |
| 33 | Décodage contraint par sac dans `inference.py` | Aucun ID hors du sac ouvert n'est jamais produit (test sur 10 000 tirages) |
| 34 | Création, rangement (niveau projet) et réutilisation d'un outil | La deuxième demande identique réutilise l'outil (`usages = 2`), sans nouvelle génération |
| 35 | Promotion au catalogue, avec bloc | Un outil promu est vérifiable dans la chaîne ; un outil modifié à la main est refusé |

Les étapes 30 à 32 **sans modèle** ; le modèle arrive en 33.

### 23.8 À fixer

30. Résolu par la section 24 : un sac reste un module Python ; le regroupement thématique (« images » = PIL + cv2) est la **compétence**, découverte et non écrite à la main.
31. Où vit `outils/` du projet : dans le dépôt de Serena ? (même question que 20.7 point 20 quand Serena et Black Ops sont sur deux machines).
32. Seuil de promotion : nombre d'usages et taux de réussite.
33. Seuil de doublon : deux outils sont équivalents s'ils donnent les mêmes sorties sur les mêmes entrées de test ?
34. Un outil qui dépend d'un sac dont la version change : marquer l'outil périmé par empreinte propre (17.13) ?
35. Les classes créées par Black Ops : autorisées dès le départ, ou seulement des fonctions au début (plus simple à vérifier) ?

## 24. Compétences découvertes et architecture d'abord

Point de départ : ce que Black Ops peut faire dépend des outils qu'il a. Il le découvre lui-même, s'entraîne dessus, puis conçoit l'architecture avant d'écrire le code. Ce qui suit corrige 22.1 et 11.3 (la table `Competence` ne désigne plus « un constructeur » comme `creer_pdf` : `creer_pdf` est un outil).

### 24.1 Les cinq niveaux

| Niveau | Exemple | D'où il vient |
|---|---|---|
| Action | créer un dossier | Catalogue (introspection) |
| Outil | `copier_arborescence`, `creer_pdf` | Sacs, ou composés (23.4) |
| **Compétence** | gérer les dossiers, gérer les images | **Découverte** (24.2), un micro-modèle chacune |
| Architecture | « application de tri de photos » | Modèle architecte (24.4) |
| Projet | Le code assemblé | Serena |

`domaine` (14) reste le **périmètre d'un client** (`serena`, `agentgy`, `environnement`) ; une compétence se situe à l'intérieur.

### 24.2 Découvrir les compétences

`introspection/competences.py`, en lecture seule, sur le catalogue :

1. **Typer** chaque action : ce qu'elle reçoit et rend en types **d'objets humains** (`dossier`, `fichier`, `image`, `pdf`, `audio`, `tableau`, `texte`, `archive`, `processus`…), à partir des annotations, des noms de paramètres, des docstrings et des pages `man`. Doute : `type: inconnu`, jamais un type deviné.
2. **Construire le graphe** : les types sont les nœuds, les actions les arêtes (`image → image` redimensionner, `image → pdf` assembler).
3. **Regrouper** : une compétence est le voisinage d'un type (ou de deux types liés) : les actions qui le reçoivent ou le rendent. Une action peut appartenir à deux compétences (`image → pdf`).
4. **Nommer** par le type dominant et ses verbes (`images`, `dossiers`), avec un score de cohésion.
5. **Cartographier** : `GET /v1/competences` liste, pour chaque compétence, ses actions, son modèle (`absent`, `candidat`, `actif`) et les **chemins entre types**, c'est-à-dire ce qu'il peut faire en les combinant (`dossier → images → pdf`). Un type sans arête sortante est une impasse signalée.

```json
{"slug":"images","types":["image"],"sacs":["PIL.Image","cv2","cmd:convert"],
 "actions":212,"cohesion":0.81,"statut":"decouverte","modele":"absent",
 "chemins":[["image","pdf"],["image","archive"]]}
```

- **Identité stable** : le slug vient du type dominant, pas d'un numéro de passe, sinon la toile (22.4) changerait à chaque introspection.
- Une compétence trop grande (éval insuffisante, ou plus de N actions) se **scinde** (`images.transformation`, `images.analyse`) ; deux compétences trop proches se fusionnent. Dans les deux cas, les modèles concernés sont réentraînés, pas les autres.
- Un paquet installé fait grandir **une** compétence et la périme seule (17.13).
- Une compétence découverte sans modèle est une lacune `absente` (22.2) : le cycle de 22.3 prend le relais.

**Limite à dire sans détour.** Beaucoup de fonctions Python reçoivent un `str` sans dire s'il désigne une image ou un dossier. La qualité du typage dépend des docstrings et des noms. Le départ le plus sûr : un petit **vocabulaire de types** écrit par toi (une douzaine), que l'introspection complète en proposant de nouveaux types, jamais en les imposant.

### 24.3 Ce que le modèle de compétence apprend

Le dataset se construit seul (19.1), **par compétence**, à partir de **toutes** ses actions :

- `demande → plan` : « réduis toutes les images du dossier » → suite d'actions (le dossier vient de la compétence `dossiers`) ;
- `contexte → décision` et `réparations` comme en section 3 ;
- éval et pièges propres à la compétence.

### 24.4 L'architecture d'abord

Une demande de projet n'est pas traitée comme un bloc de code. Un modèle **architecte** (compétence `conception`, 10 Mo comme les autres) produit d'abord l'architecture : des **pièces**, chacune rattachée à une compétence, avec leur signature typée.

```json
{"projet":"tri_photos","pieces":[
 {"id":"p1","nom":"lister_images","competence":"dossiers","signature":"(racine)->liste_image","depend":[]},
 {"id":"p2","nom":"reduire","competence":"images","signature":"(image,largeur)->image","depend":[]},
 {"id":"p3","nom":"ranger","competence":"dossiers","signature":"(liste_image,cible)->None","depend":["p1"]},
 {"id":"p4","nom":"principal","competence":"conception","signature":"(racine,cible)->None","depend":["p1","p2","p3"]}]}
```

Ordre de production, qui est celui de 11.5 :

1. **Architecture** (courte, quelques dizaines de jetons).
2. **Vérification sans exécuter** : chaque pièce a une compétence qui existe, les signatures s'enchaînent (23.5), pas de cycle, chaque action nécessaire est au catalogue.
3. **Pièces dans l'ordre des dépendances** : chaque compétence rend son plan, l'assembleur écrit le code.
4. **Le reste suit, de façon déterministe** : imports (16.4), `with` et fichiers temporaires (23.5), signatures, docstrings, tests dérivés des signatures, assemblage de `principal`.
5. `audit_code` et `verificateur.py`, puis remise à Serena, qui assemble le projet.

L'architecte apprend à partir d'architectures **extraites de code qui fonctionne** (AST des projets lus en 20.2, et des chantiers de Black Ops réussis et vérifiés), jamais écrites à la main au hasard. Une architecture refusée à l'étape 2 ne coûte qu'une poignée de jetons.

### 24.5 Tables et ordre de construction

| Table | Champs principaux | Rôle |
|---|---|---|
| `Competence` (redéfinie) | slug, types (JSON), sacs, cohesion, statut (`decouverte`, `validee`, `scindee`), empreinte | Une compétence découverte |
| `TypeObjet` | slug, source (`graine`, `propose`), statut | Le vocabulaire de types (24.2) |
| `Architecture` | requete, pieces (JSON), verdict, motif | Une architecture et son contrôle |

| # | À coder | Terminé quand |
|---|---|---|
| 36 | Vocabulaire de types et typage des actions (24.2) | Les actions de `os`, `shutil`, `PIL` sont typées ; l'inconnu est marqué `inconnu`, pas deviné |
| 37 | Graphe types-actions et regroupement | `dossiers` et `images` sont découvertes avec un slug identique à deux lancements |
| 38 | Chemins entre types et `GET /v1/competences` | `dossier → images → pdf` apparaît ; une impasse est signalée |
| 39 | Scission et fusion de compétences | Une compétence trop grande se scinde sans réentraîner les autres |
| 40 | Vérification d'architecture (24.4, étape 2), **sans modèle** | Une architecture avec un type qui ne s'enchaîne pas ou un cycle est rejetée |
| 41 | Génération des pièces dans l'ordre et assemblage déterministe | Une architecture écrite à la main donne un projet qui s'importe et passe ses tests |
| 42 | Modèle architecte sur architectures extraites | Normaux au seuil, pièges passés (cycle, compétence absente, type incompatible) |

Les étapes 36 à 41 d'abord **sans modèle** : le modèle architecte n'arrive qu'en 42.

### 24.6 À fixer

36. Le vocabulaire de types de départ : quelle douzaine de types écris-tu en premier ?
37. Seuil de scission d'une compétence (nombre d'actions, score d'éval).
38. Une compétence peut-elle être **nommée ou renommée** par toi après découverte, ou reste-t-elle entièrement automatique ?
39. Pour l'architecte : taille maximale d'une architecture (nombre de pièces) avant de la scinder en sous-projets.
40. Où s'arrête l'architecture : jusqu'à la signature des fonctions, ou aussi la structure des fichiers et des classes ?

## 25. Socle commun : comprendre le code

Point de départ : ce sont des **modèles codeurs**. Quelle que soit la compétence, chacun doit d'abord **comprendre le code**, puis seulement savoir en produire. Cette section complète 24.3 (le modèle de compétence n'apprenait que `demande → plan`) et la règle « il apprend tout » (section 1).

### 25.1 Deux couches

| Couche | Contenu | Qui l'apprend |
|---|---|---|
| **Socle** | Comprendre Python (mots-clés, syntaxe, signatures, fonctions, structures), comprendre les commandes Linux (synopsis, paramètres, effets), connaître le contexte du projet, lire et écrire les indices (25.4) | **Tous** les modèles |
| **Compétence** | Savoir-faire : `demande → plan`, `contexte → décision`, réparations (sections 3 et 24.3) | Un seul modèle |

- La séparation par compétence porte sur ce que le modèle sait **faire** (périmètre d'action dans `competence.json`, 16.3), jamais sur ce qu'il **comprend**. Aucun modèle n'est ignorant ni restreint dans sa compréhension.
- Les exclusions restent filtrées avant l'écriture du code, comme dans la section 1.
- « Black Ops ne parle pas » vaut pour **toutes** les tâches du socle : une tâche de compréhension rend du JSON ou du Python, jamais de la prose.
- Python d'abord. Les commandes Linux n'existent que sous forme de **fonctions Python** (`cmd:df` devient un appel de fonction). Les autres langages viennent plus tard, avec la même mécanique (25.9).

### 25.2 Arborescence du socle

```
blackops/
├── socle/
│   ├── python_syntaxe.jsonl      # mots-clés, grammaire, code cassé -> localisation
│   ├── python_signatures.jsonl   # signature -> fiche typée, appel -> valide ou non
│   ├── python_structures.jsonl   # code <-> squelette de classe ou de fonction
│   ├── commandes_synopsis.jsonl  # --help, man -> fiche ; appel -> valide ou non
│   ├── commandes_fonctions.jsonl # commande -> fonction Python enveloppe
│   ├── contexte_projet.jsonl     # où suis-je, quels symboles existent
│   ├── indices.jsonl             # indices écrits dans le code <-> plan
│   └── eval/
│       ├── normaux.jsonl
│       └── pieges.jsonl
├── moteur/
│   └── indices.py                # écrire, lire, valider les indices (25.4)
└── introspection/
    └── socle.py                  # fabrique le socle à partir de l'environnement
```

### 25.3 Ce que le socle enseigne

**Règle d'or : la réponse est calculée par Python lui-même** (`keyword`, `ast`, `inspect`, `tokenize`, `py_compile`), jamais écrite à la main. Seuls les exemples dont la réponse a été recalculée et confirmée sont gardés (même esprit que 13, étapes 2 et 3). Les cas de `socle/eval/` n'entrent jamais dans le socle.

**Python : syntaxe (`python_syntaxe.jsonl`)**

| Tâche | Entrée | Sortie | Vérité calculée par |
|---|---|---|---|
| Fiche d'un mot-clé | `with` | rôle, forme, mots associés (`as`) | `keyword.kwlist`, `keyword.softkwlist` |
| Lecture de la structure | code | arbre résumé : types de nœuds, imbrication | `ast` |
| Localiser une erreur | code cassé | `{ligne, colonne, nature}` | `ast.parse`, `py_compile` |
| Corriger une erreur | code cassé | code qui compile | `py_compile` |

Le code cassé est fabriqué en **abîmant du code valide** (deux-points retiré, parenthèse non fermée, indentation mélangée, mot-clé utilisé comme nom). La réponse vient de l'erreur réelle de Python, pas d'une étiquette posée à la main.

**Python : signatures (`python_signatures.jsonl`)**

| Tâche | Entrée | Sortie | Vérité calculée par |
|---|---|---|---|
| Fiche d'une fonction | module et nom | paramètres (nom, genre, défaut, annotation), retour | `inspect.signature` |
| Valider un appel | fiche et appel | valide, ou invalide avec le motif | `Signature.bind` |
| Écrire un appel | fiche et valeurs nommées | appel correct | `Signature.bind` |
| Typer | signature et docstring | types d'objets humains (24.2) | annotations, noms, docstrings |

Sources : les sacs installés (23.1 : bibliothèque standard, reportlab, PIL, cv2…), puis le code de Serena et d'agentgy par AST (20.3).

**Python : structures (`python_structures.jsonl`)**

| Tâche | Entrée | Sortie | Vérité calculée par |
|---|---|---|---|
| Squelette | code | classe : attributs, méthodes et signatures ; fonction : signature et docstring | `ast` |
| Du squelette au code | squelette | code qui compile et dont l'AST redonne le squelette | `py_compile`, `ast` |
| Contrat de vie | classe | constructeur, méthodes de fin, `__enter__`/`__exit__` (23.5) | `inspect` |
| Lire une erreur | trace d'exécution | classe d'erreur, ligne, cause codée (motifs de 19.3) | exécution réelle |

**Commandes Linux (`commandes_synopsis.jsonl`, `commandes_fonctions.jsonl`)**

| Tâche | Entrée | Sortie |
|---|---|---|
| Fiche de commande | `--help`, `man` | synopsis, options (forme courte et longue), valeur attendue, exclusions entre options, effets, code de retour |
| Valider un appel | fiche et appel | valide, ou invalide avec le motif (option inconnue, valeur manquante) |
| Commande en fonction | fiche | l'ID `cmd:...` et ses paramètres ; la fonction enveloppe est écrite par l'assembleur |

```json
{"id":"cmd:df","synopsis":"df [OPTION]... [FILE]...",
 "options":[{"court":"-P","long":"--portability","valeur":null,"effet":"format POSIX"},
            {"court":"-h","long":"--human-readable","valeur":null,"effet":"tailles lisibles"},
            {"court":"-t","long":"--type","valeur":"type_fs","effet":"filtrer par système de fichiers"}],
 "recoit":["chemin"],"rend":"lignes","effets":["lit"],"retour":{"0":"ok","1":"erreur"}}
```

Fonction enveloppe, écrite de façon déterministe : liste d'arguments sans shell, délai, contrôle du code de retour (règles de la section 5).

```python
def df(chemins=(), portable=True, delai=30):
    import subprocess
    args = ["df"] + (["-P"] if portable else []) + list(chemins)
    r = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=delai)
    if r.returncode:
        raise RuntimeError(r.stderr[-500:])
    return r.stdout.splitlines()
```

Garde-fous : une commande qui **écrit** n'est jamais exécutée pour fabriquer un exemple, sauf dans un répertoire temporaire jetable. Pour les autres, une exécution à blanc (option de lecture seule) confirme la fiche.

**Contexte du projet (`contexte_projet.jsonl`)**

Tous les modèles reçoivent le descripteur compact de 16.1 et 16.2 : domaine, fichier, bloc, symboles voisins, `env_hash`, et la **structure** d'un dataset sans ses valeurs. Tâches : retrouver quel symbole existe, quelle pièce est concernée, ce qu'une fonction du projet reçoit et rend. L'architecte (24.4) en lit davantage, les autres une version courte.

### 25.4 Indices entre modèles

Les modèles ne se parlent pas : ils se lisent **à travers le code**. Un modèle laisse des indices (commentaires, docstrings, structure d'une classe ou d'une fonction) que les autres lisent ensuite. Pour que cela marche, le format est **fixe** :

```python
def reduire(image, largeur):
    """Réduit une image à une largeur donnée.

    bo.piece: p2
    bo.competence: images
    bo.recoit: image, nombre
    bo.rend: image
    bo.effets: lit
    bo.depend: -
    """
    # bo:etape 1/2 py:PIL.Image.Image.resize
    ...
```

Pour une classe, la docstring porte aussi `bo.attributs` et `bo.vie` (constructeur, méthode de fin obligatoire, présence de `with`).

- **Qui écrit les indices** : `assembleur.py`, de façon déterministe, d'après le plan et l'architecture. Le modèle ne les écrit jamais lui-même (il dériverait) ; il les **lit** en entrée et en tient compte.
- **Qui les lit** : le modèle de compétence qui complète une pièce voit les indices des pièces dont elle dépend (`recoit`, `rend`) ; le modèle de réparation sait quelle compétence a produit quoi (19.3) ; Serena les reçoit avec le contexte de bloc (16.1).
- **`moteur/indices.py`** : écrit, lit (`ast.get_docstring` et `tokenize` pour les commentaires) et **valide**. Un indice qui contredit la signature (`inspect`), le plan ou les dépendances de l'architecture est rejeté par `verificateur.py`, comme un plan mal typé (23.5).
- Les indices sont en français, comme le reste, et n'entrent jamais dans un nom ou une valeur (section 18).

### 25.5 Entraînement en deux temps

1. **Préentraînement du socle** : un seul entraînement, avec un **vocabulaire commun** (code, signatures, fiches de commandes, indices), pour que tous les modèles lisent les mêmes jetons. Le résultat est un point de départ interne, `socle.gy` (`competence: "socle"`), **non servi** : l'activation le refuse.
2. **Affinage par compétence** à partir de `socle.gy` (11.6, « affiner »), sur le dataset de la compétence, avec une part de **rappel du socle** pour ne pas l'oublier. Chaque compétence reste un `.gy` complet de 10 Mo au plus.

- **Évaluation** : chaque compétence passe aussi le volet `socle/eval/`. L'activation exige que ce volet ne régresse pas sous le seuil, en plus des conditions de 11.6.
- **Reproductibilité** : l'en-tête du `.gy` enregistre l'empreinte du socle utilisé (champ `socle`), en plus de la graine et de l'`env_hash`.
- **Péremption** : un paquet installé ou retiré périme **la partie du socle qui le concerne** (sacs touchés, commandes touchées), pas tout le socle (17.13). Les compétences concernées sont marquées périmées.

**Limite à dire sans détour.** Un modèle de 2,6 millions de paramètres ne retient pas le contenu de la bibliothèque standard ni de toutes les pages `man`. Le socle apprend la **forme** : lire une signature, une fiche de commande, une erreur ; reconnaître la structure d'une classe ; suivre les indices. Le **contenu exact** reste dans le catalogue et l'inventaire (12.1), garanti par le décodage contraint par sac (23.3). « Comprendre » se mesure ici par les tâches de 25.3, pas par une impression.

### 25.6 Mesurer la compréhension

| Famille | Cas normaux | Pièges |
|---|---|---|
| Syntaxe | localiser et corriger une erreur dans du code nouveau | mot-clé utilisé comme nom, indentation mélangée |
| Signatures | fiche exacte, appel valide | paramètre en trop, paramètre positionnel donné par nom |
| Structures | squelette juste, code qui compile | méthode de fin oubliée, `__exit__` sans `__enter__` |
| Commandes | fiche exacte, appel valide | option inexistante, valeur manquante, commande absente |
| Contexte | symbole retrouvé | symbole qui n'existe pas (le modèle refuse) |
| Indices | indices cohérents lus et écrits | indice qui contredit la signature |

Le seuil de chaque famille est fixé en 25.9. Comme pour 19.2, on vérifie le **résultat**, pas seulement l'exécution.

### 25.7 Tables et ordre de construction

| Table | Champs principaux | Rôle |
|---|---|---|
| `JeuSocle` | famille, empreinte, env_hash, nb_exemples, statut | Une famille du socle, versionnée |
| `VersionModele` (champ ajouté) | `socle` (empreinte du socle utilisé), `score_socle` | Lier chaque version au socle qui l'a formée |

| # | À coder | Terminé quand |
|---|---|---|
| 43 | `introspection/socle.py`, famille syntaxe (`keyword`, `ast`, `py_compile`) | Deux lancements donnent le même `python_syntaxe.jsonl` ; chaque code cassé échoue vraiment à la compilation |
| 44 | Famille signatures (`inspect`) | La fiche d'une fonction de `shutil` est identique à deux lancements ; un appel invalide est rejeté avec le motif de `bind` |
| 45 | Famille structures (squelette et code) | Le code rendu à partir d'un squelette compile et redonne le même squelette |
| 46 | Famille commandes : lecture de `--help` et `man`, fiche, fonction enveloppe | Les fiches de `df`, `ls`, `cp` sont stables ; chaque enveloppe passe `audit_code` ; aucune commande qui écrit n'est exécutée hors répertoire jetable |
| 47 | `moteur/indices.py` : écrire, lire, valider | Un aller-retour redonne les mêmes indices ; un indice contradictoire est rejeté |
| 48 | Famille contexte du projet, pour Serena et agentgy | Le descripteur est identique pour tous les modèles d'un même domaine, sans aucune valeur de dataset |
| 49 | Vocabulaire commun, préentraînement, `socle/eval/` | Normaux au seuil, pièges passés ; `socle.gy` ne s'active pas |
| 50 | Affinage des compétences à partir du socle, non-régression | `creer_pdf` garde ses cas normaux et ses pièges et passe le volet socle |

Les étapes 43 à 48 **sans modèle** ; le modèle arrive en 49.

### 25.8 Ce que cela change dans les sections précédentes

- **Section 1** : deux règles ajoutées (comprendre le code ; indices au format fixe).
- **16.3** : le périmètre d'une compétence est un périmètre d'**action**, pas de savoir.
- **22.1 et 24.3** : le dataset d'une compétence s'ajoute au socle, il ne le remplace pas.
- **23.3** : le décodage contraint par sac reste en place. Le modèle comprend, le décodage garantit.
- **24.4** : l'architecte produit les `bo.piece`, `bo.recoit`, `bo.rend` et `bo.depend` de chaque pièce ; l'assembleur les écrit dans le code.

### 25.9 À fixer

41. Part de rappel du socle dans l'affinage, et seuil de non-régression.
42. Vocabulaire commun : `tokenizers` est installé, mais pas `sentencepiece` (section 9). Découpage fin (caractères ou octets) ou découpage par mots-clés et identifiants ?
43. Sacs inclus dans le socle au départ : bibliothèque standard seule, ou aussi reportlab, PIL, cv2 ?
44. Noms et ordre exacts des champs `bo.` (la forme de 25.4 est une proposition).
45. Commandes au départ : les plus courantes seulement, ou tout ce que l'inventaire (12.2) connaît ? Et quelles commandes ont droit à l'exécution à blanc ?
46. Autres langages (JavaScript, C, shell) : même mécanique avec un dossier `socle/<langage>/`, un domaine propre ; à quel moment ?
47. Un modèle peut-il **corriger** un indice faux laissé par un autre, ou seulement le signaler (c'est ce que je propose) ?

---

# Partie finale — consolidation (ajout du 21 décembre 2026)

Cette partie **complète** les sections 1 à 25 sans les modifier. En cas de contradiction, **ce qui suit prime**.

**Sommaire de l'ajout** : 26 Les joints · 27 Décisions actées · 28 Architecture de l'application · 29 Vitesse et relâchement · 30 Entraînement continu à chaud · 31 Datasets et exemples · 32 Exigences · 33 Chemin de construction · 34 Restant à trancher

## 26. Les joints : là où l'intelligence fuyait

| # | Fuite | Où | Bouchage |
|---|---|---|---|
| J1 | Un ID d'action par sortie du modèle : une action nouvelle oblige à changer le vocabulaire et à réentraîner | 15, 23.3 | **Pointeur** : le modèle note les fiches candidates au lieu de réciter des ID (29.3) |
| J2 | Tout changement de `rpm -qa` périme tous les modèles | 11.6, 12.3 | Empreinte **par action et par compétence** ; seul le changé est masqué puis réappris (30.3) |
| J3 | Code libre hors gabarit : refus sec | 20.5 | **Cascade** à cinq niveaux, dont la reprise de code existant dans l'environnement (28.3) |
| J4 | `RegistreBorne` peut évincer le modèle qu'il vient de charger quand les autres sont occupés ; il charge aussi sous le verrou global | 22.5 | Registre corrigé (29.4) |
| J5 | `cmd()` coupe la sortie à 20 000 caractères en gardant la fin : le JSON de `findmnt -J` devient illisible | 6 | Ne jamais couper un JSON ; signaler `tronque` (26.1) |
| J6 | `creer_pdf` plante sur un fichier présent mais qui n'est pas une image ; deux appels sur la même sortie partagent le même fichier temporaire | 5 | Images vérifiées, temporaire unique (26.1) |
| J7 | Audit par liste noire : `from os import system` passe | 7, 17.14 | Liste blanche par canal (26.2) |
| J8 | L'API ne décrit que `content`, alors que `agent_autonome` exige des `tool_calls` | 10.1, 11.4 | La façade rend aussi `choices[0].message.tool_calls` (fait pour l'agent : un appel `bash` qui lance le code vérifié, `finish_reason` = `tool_calls` ; Serena lit `content`) |
| J9 | Masquage : rien ne dit comment repérer une valeur sans guillemets (`intitulé Chantier`) | 18 | Extracteurs fixes (chemins, nombres, URL, guillemets), puis le modèle **désigne** le segment restant (début, fin) ; il ne le recopie jamais |
| J10 | Entraînement « jamais automatique » contre entraînement à chaud | 13.2, 22.3 | Tranché en 27 |
| J11 | Les 150 Mo (API) et 200 Mo (entraînement) sont des souhaits : JAX et la compilation XLA peuvent les dépasser | 22.5 | Mesurer dès le jalon 0 ; le budget devient la mesure + marge |
| J12 | Exemples générés d'une même fonction présents à la fois en entraînement et en éval : score flatteur | 19.1 | Séparation **par fonction source**, jamais par ligne (31.1) |

### 26.1 Correctifs des sections 5 et 6

```python
def creer_pdf(titre, images, sortie):
    import os, tempfile
    from pathlib import Path
    from PIL import Image
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    sortie = Path(sortie)
    valides = []
    for chemin in map(Path, images):
        try:
            with Image.open(chemin) as img:
                taille = img.size
                img.verify()
        except (OSError, SyntaxError, ValueError):
            continue
        valides.append((chemin, taille))
    if not valides:
        raise ValueError("aucune image lisible")
    fd, temporaire = tempfile.mkstemp(dir=sortie.parent, suffix=".partiel")
    os.close(fd)
    try:
        largeur, hauteur = A4
        page = canvas.Canvas(temporaire, pagesize=A4)
        for chemin, (l, h) in valides:
            echelle = min((largeur - 80) / l, (hauteur - 140) / h)
            page.setFont("Helvetica-Bold", 16)
            page.drawString(40, hauteur - 50, titre)
            page.drawImage(str(chemin), 40, hauteur - 80 - h * echelle, l * echelle, h * echelle)
            page.showPage()
        page.save()
        os.replace(temporaire, sortie)
    finally:
        Path(temporaire).unlink(missing_ok=True)
    return str(sortie)
```

```python
def cmd(*args, delai=30, limite=2_000_000):
    """Commande en lecture seule, sans shell. Une sortie trop longue est signalée, pas coupée en silence."""
    import shutil, subprocess
    if shutil.which(args[0]) is None:
        return {"ok": False, "erreur": "absent", "sortie": "", "tronque": False}
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=delai)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": False, "erreur": type(e).__name__, "sortie": "", "tronque": False}
    tronque = len(r.stdout) > limite
    return {"ok": r.returncode == 0 and not tronque, "erreur": r.stderr[-500:],
            "sortie": "" if tronque else r.stdout, "tronque": tronque}
```

### 26.2 Audit en liste blanche

```python
import ast

NOMS_INTERDITS = {"eval", "exec", "compile", "__import__", "open", "input",
                  "globals", "getattr", "setattr", "__builtins__"}
ATTRIBUTS_INTERDITS = {"system", "popen", "read_pickle", "__globals__", "__subclasses__"}

def auditer_blanc(source, modules_permis, noms_permis=()):
    interdits = NOMS_INTERDITS - set(noms_permis)
    failles = []
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Import):
            noms = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            noms = [n.module or "."]
            failles += [(n.lineno, "nom_interdit", a.name) for a in n.names
                        if a.name == "*" or a.name in ATTRIBUTS_INTERDITS]
        else:
            noms = []
        failles += [(n.lineno, "import_hors_liste", m) for m in noms
                    if m.split(".")[0] not in modules_permis]
        if isinstance(n, ast.Name) and n.id in interdits:
            failles.append((n.lineno, "nom_interdit", n.id))
        if isinstance(n, ast.Attribute) and n.attr in ATTRIBUTS_INTERDITS:
            failles.append((n.lineno, "attribut_interdit", n.attr))
    return failles
```

`modules_permis` et `noms_permis` viennent de `competence.json`. Les compétences qui ont besoin de `open` ou de `subprocess` le déclarent explicitement. Cet audit **ne remplace pas** le bac à sable : c'est la première barrière.

## 27. Décisions actées

| Sujet | Décision |
|---|---|
| Vitesse | Au moins **50 jetons par seconde** de code livré, mesurés sur cette machine |
| Modèles | Pris à la demande, **relâchés dès le plan rendu** |
| Apprentissage | Seulement sur ce que contient l'environnement, à chaud |
| Entraînement | **Continu, par petites tranches, tant que l'ordinateur est allumé** (remplace « jamais de lancement automatique », 13.2) |
| Réentraînement complet | Exception : changement d'architecture ou de vocabulaire |
| Activation | Automatique pour une compétence sans version active ; **remplacement d'une version active sur ta confirmation** (proposition de 22.3 retenue) |
| Priorité | La demande de l'utilisateur interrompt toujours l'entraînement |

## 28. Architecture de l'application

### 28.1 Vue d'ensemble

```
 Serena (GTK)          Agent / agentgy (Django)
        \                     /
         \  POST /v1/chat/completions  (jeton)
          v                   v
 ┌──────────────── PROCESSUS SERVEUR (un seul, modèles partagés) ─────────────┐
 │ api -> entree -> masquage -> routeur -> orchestrateur                      │
 │                                             |                              │
 │         cascade : gabarit | code existant | micro-modèle | outil composé   │
 │                                             |                              │
 │         Registre (prendre -> plan -> rendre)                               │
 │                                             |                              │
 │         filtre -> assembleur -> verificateur -> audit -> réponse           │
 └─────────────────────────────┬──────────────────────────────────────────────┘
                               │ traces (Requete, Tache), FileTravail
 ┌─────────────────────────────v──────────────────────────────────────────────┐
 │ PROCESSUS ENTRAÎNEUR (systemd, priorité basse, un seul travail)            │
 │ éclaireur -> forgeron -> entraîneur (tranches) -> juge -> gardien          │
 └────────────────────────────────────────────────────────────────────────────┘
 PostgreSQL : état et traces      Fichiers : datasets, poids .gy, catalogue
```

Deux processus, pas plus. Au départ, `FileTravail` (PostgreSQL) coordonne tout : **Celery n'est pas nécessaire**, ce qui économise de la RAM.

### 28.2 Arborescence consolidée

```
blackops/
├── config/                 settings, urls, asgi
├── api/                    façade et administration
├── modeles/                models.py, registre.py, paquet.py, cycle.py, format_gy.py
├── orchestrateur/          chantier.py, constructeurs.py, execution.py
├── moteur/                 entree, masquage, routeur, inference, pointeur, filtre,
│                           indices, assembleur, verificateur, diagnostic (.py)
├── introspection/          serena/, commandes, etat, catalogue, inventaire,
│                           lacunes, competences, sac, socle (.py)
├── entrainement/           generer, valider, entrainer, evaluer, exporter_gy,
│                           continu, ressources, reseau (.py)
├── securite/               audit_code, audit_systeme, pentest_local (.py)
├── catalogue/              actions.jsonl, env_hash.txt, inventaire.sqlite
├── socle/                  7 fichiers .jsonl + eval/
├── competences/<slug>/     competence.json, gabarits.py, dataset/, eval/, versions/
├── references/  oracles/   compétences scientifiques
├── cles/                   prompts.json, exclusions.json
└── deploiement/            blackops-api.service, blackops-entraineur.service
```

### 28.3 La cascade : le moins cher qui marche

| Niveau | Quand | Modèle | Coût |
|---|---|---|---|
| 0. Gabarit direct | Entrée en Python | Aucun | Immédiat |
| 1. **Code existant** | Une fonction de Serena, d'agentgy ou du projet fait déjà le travail (recherche par signature, docstring, effets) | Aucun ou pointeur | Très faible |
| 2. Plan | Demande en langue naturelle | Micro-modèle | Quelques dizaines de jetons |
| 3. Outil composé | Aucun outil unique, mais une suite d'actions typées convient (23.4) | Micro-modèle + vérification de types | Faible |
| 4. Hors gabarit | Logique nouvelle | Générateur plus gros, s'il est disponible ; sinon `motif: hors_gabarit` | Variable |

Le niveau 1 donne le plus d'intelligence apparente pour le moins de calcul : le code repris fonctionne déjà et suit ton style. Il est copié **avec ses dépendances**, puis passe par les mêmes contrôles que le reste.

Au niveau 4, la sortie du gros générateur est auditée et testée ; réussie, elle devient un exemple. La vitesse de 50 jetons par seconde **n'est pas garantie** à ce niveau sur un processeur seul.

## 29. Vitesse et relâchement

### 29.1 Gabarit du micro-modèle (point de départ)

| Paramètre | Valeur |
|---|---|
| Type | Décodeur transformeur, positions rotatives, embeddings liés |
| Vocabulaire | 4 096 (BPE entraîné avec `tokenizers` sur le socle) : répond à 25.9 point 42 |
| Dimension / couches / têtes | 192 / 4 / 4 |
| Couche interne | 640 |
| Contexte | 768 jetons |
| Paramètres | environ 2,44 millions, soit ~9,8 Mo en float32 (limite : 10,48 millions d'octets, en-tête compris) |

La marge sous 10 Mo est mince : le test de taille reste bloquant. Garder float32 pour commencer ; float16 gagne de la place mais calcule souvent moins vite sur CPU.

### 29.2 Tenir les 50 jetons par seconde

- Le modèle rend un plan court ; l'assembleur écrit le code. Le débit **livré** dépasse alors largement le seuil.
- Cache clé-valeur de taille fixe, boucle entière dans `jax.jit` avec `lax.while_loop`.
- Longueurs fixes (128, 256, 512, 768) compilées au démarrage, cache de compilation sur disque.
- Un fil de calcul réservé à l'inférence ; l'entraîneur s'arrête entre deux pas dès qu'une requête arrive.
- **Mesure qui fait foi** : jetons par seconde et latence p95, à froid et à chaud, avec 1 puis 4 requêtes simultanées. Sous 50 en génération : pas d'activation.

### 29.3 Pointeur vers les actions

```
fiche candidate -> "py:shutil.move(src, dst) -> chemin ; effets ecrit"
encodage de la fiche (mis en cache par empreinte)
score = état du décodeur · encodage de la fiche      -> l'action la mieux notée
```

Le masque par sac (23.3) limite les candidates. Une action nouvelle est utilisable dès que sa fiche est encodée, sans réentraînement ; sa qualité est **à mesurer** dans `eval/`, et l'affinage la consolide ensuite.

### 29.4 Registre corrigé : prendre, planifier, rendre

```python
import threading
from collections import OrderedDict
from contextlib import contextmanager

class RegistreBorne:
    """cle = (competence, version). Charge hors du verrou global ; n'évince jamais un modèle en usage."""
    def __init__(self, charger, budget_octets):
        self._charger, self._budget = charger, budget_octets
        self._modeles = OrderedDict()      # cle -> [modele, taille, utilisations]
        self._verrou = threading.Lock()
        self._portes = {}                  # cle -> verrou de chargement

    def _reprendre(self, cle):
        with self._verrou:
            entree = self._modeles.get(cle)
            if entree:
                entree[2] += 1
                self._modeles.move_to_end(cle)
            return entree

    def _faire_place(self, taille):
        occupe = sum(e[1] for e in self._modeles.values() if e[2])
        if occupe + taille > self._budget:
            raise MemoryError("budget dépassé : attendre la fin d'une tâche")
        while sum(e[1] for e in self._modeles.values()) + taille > self._budget:
            del self._modeles[next(c for c, e in self._modeles.items() if e[2] == 0)]

    def _prendre(self, cle):
        entree = self._reprendre(cle)
        if entree:
            return entree
        with self._verrou:
            porte = self._portes.setdefault(cle, threading.Lock())
        with porte:
            entree = self._reprendre(cle)
            if entree:
                return entree
            modele, taille = self._charger(cle)
            with self._verrou:
                self._faire_place(taille)
                entree = self._modeles[cle] = [modele, taille, 1]
                return entree

    @contextmanager
    def emprunter(self, cle):
        entree = self._prendre(cle)
        try:
            yield entree[0]
        finally:
            with self._verrou:
                entree[2] -= 1
```

```python
with registre.emprunter(("images", 7)) as modele:
    plan = modele.planifier(demande)
# relâché ici : l'assemblage et les tests se font sans le modèle
```

« Relâché » veut dire évinçable. Un modèle de 10 Mo reste en cache tant que le budget le permet : le recharger coûterait plus que le garder.

## 30. Entraînement continu à chaud

### 30.1 Principe

Tant que l'ordinateur est allumé, l'entraîneur avance par **tranches courtes** (200 pas ou 60 secondes), sauvegarde, puis vérifie s'il peut continuer. Une coupure ne perd qu'une tranche au plus.

| Condition pour lancer une tranche | Seuil de départ |
|---|---|
| Requête en cours | aucune |
| Charge moyenne (1 min) | < nombre de cœurs / 2 |
| Mémoire disponible | > 1 Go |
| Disque libre | > 2 Go |
| Alimentation | sur secteur |

### 30.2 Boucle

```python
def boucle(arret, ressources_ok, prochain_travail, tranche, juger, attendre=60):
    """Les fonctions sont injectées : la boucle se teste sans JAX."""
    while not arret.is_set():
        travail = prochain_travail() if ressources_ok() else None
        if travail is None:
            arret.wait(attendre)
            continue
        fini = tranche(travail)      # reprend au dernier point de reprise et en écrit un
        if fini:
            juger(travail)           # éval + pièges -> candidat ou actif
```

```ini
# deploiement/blackops-entraineur.service (unité utilisateur)
[Service]
WorkingDirectory=%h/blackops
ExecStart=/usr/bin/python3 -m entrainement.continu
Nice=19
CPUSchedulingPolicy=idle
IOSchedulingClass=idle
MemoryHigh=500M
Restart=on-failure

[Install]
WantedBy=default.target
```

`MemoryHigh` ralentit au-delà du seuil au lieu de tuer le processus ; la valeur est à ajuster après mesure. Les points de reprise sont écrits avec `numpy.savez` dans un temporaire puis renommés, et relus avec `allow_pickle=False`.

### 30.3 N'apprendre que ce qui a changé

1. Chaque action a une empreinte : `sha256(id + signature + effets + version du sac)`.
2. L'éclaireur compare les empreintes : `ajoutée`, `changée`, `retirée`.
3. **Retirée ou changée** : masquée immédiatement par le décodage contraint. Le reste du modèle continue de servir.
4. **Ajoutée ou changée** : le forgeron génère ses exemples et les exécute en répertoire jetable.
5. Affinage depuis la version active avec, par lot : **70 % de nouveau et d'échecs, 30 % de rappel** (anciens exemples et socle).
6. Le juge compare au modèle actif sur **tout** `eval/` : aucune régression acceptée.

Sur un processeur seul, compter des heures pour un entraînement initial de compétence, et beaucoup moins pour un affinage. C'est une estimation : le jalon 0 donne la durée réelle d'un pas.

## 31. Datasets : arborescence et exemples

### 31.1 Enveloppe commune

Toute ligne de dataset porte, en plus de ses champs propres :

```json
{"ex":"a1f3","famille":"creer_pdf","source":"py:reportlab.pdfgen.canvas.Canvas.drawImage","origine":"execution","env":"9c2e","verifie":true}
```

- `origine` : `execution`, `introspection`, `requete_reelle`, `correction`.
- Aucun exemple sans `verifie: true` (les refus attendus sont vérifiés eux aussi).
- Entraînement ou éval : décidé par `sha256(source) % 10` ; les valeurs 0 et 1 vont à l'éval, pour toute la fonction source.
- Secrets masqués, jamais de valeurs de dataset agentgy.

### 31.2 Arborescence complète

```
catalogue/actions.jsonl
socle/
  python_syntaxe  python_signatures  python_structures
  commandes_synopsis  commandes_fonctions  contexte_projet  indices   (.jsonl)
  eval/ normaux.jsonl  pieges.jsonl
competences/images/
  competence.json   gabarits.py
  dataset/ actions.txt  demandes_python  demandes_naturelles
           contextes  reparations  rejets  (.jsonl)
  eval/    normaux.jsonl  pieges.jsonl
  versions/ v001/modele.gy   ACTIF
cles/ prompts.json  exclusions.json
```

Les exemples ci-dessous omettent l'enveloppe pour rester lisibles.

### 31.3 Socle

`python_syntaxe.jsonl`
```json
{"tache":"localiser","code":"def f(x)\n    return x","sortie":{"ligne":1,"nature":"deux_points_manquant"}}
```

`python_signatures.jsonl`
```json
{"tache":"valider","fiche":"shutil.move(src, dst, copy_function=copy2)","appel":"shutil.move('a')","sortie":{"valide":false,"motif":"argument_manquant:dst"}}
```

`python_structures.jsonl`
```json
{"tache":"squelette","code":"class P:\n    def __init__(self, nom):\n        self.nom = nom","sortie":{"classe":"P","attributs":["nom"],"methodes":["__init__(self, nom)"]}}
```

`commandes_synopsis.jsonl`
```json
{"tache":"valider","commande":"df","appel":["-P","--inexistant"],"sortie":{"valide":false,"motif":"option_inconnue"}}
```

`commandes_fonctions.jsonl`
```json
{"tache":"envelopper","fiche":"cmd:df","entree":"df -P /home","sortie":{"id":"cmd:df","args":{"portable":true,"chemins":["/home"]}}}
```

`contexte_projet.jsonl`
```json
{"contexte":{"fichier":"clients/views.py","symboles":["Client","ClientForm"]},"question":{"existe":"ClientSerializer"},"sortie":{"existe":false}}
```

`indices.jsonl`
```json
{"indices":{"piece":"p2","recoit":["image","nombre"],"rend":"image"},"signature":"reduire(image, largeur)","sortie":{"coherent":true}}
```

### 31.4 Compétence

`competence.json`
```json
{"slug":"images","domaine":"environnement","modules":["PIL","pathlib","os","tempfile"],"noms_permis":["open"],"seuil_normaux":0.95,"seuil_pieges":1.0,"tok_s_min":50}
```

`actions.txt`
```
py:PIL.Image.open
py:PIL.Image.Image.resize
py:PIL.Image.Image.save
```

`demandes_python.jsonl`
```json
{"entree":"reduire(image='a.png', largeur=800)","plan":[{"id":"gabarit:reduire","args":{"image":"a.png","largeur":800}}]}
```

`demandes_naturelles.jsonl` (vu par le modèle, donc masqué)
```json
{"entree":"réduis FICHIER_1 à NOMBRE_1 pixels de large","plan":[{"id":"gabarit:reduire","args":{"image":"FICHIER_1","largeur":"NOMBRE_1"}}]}
```

`contextes.jsonl`
```json
{"demande":"convertis toutes les images","etat":{"disque_libre_pct":1},"plan":[{"id":"refus","args":{"motif":"disque_plein"}}]}
```

`reparations.jsonl`
```json
{"plan_rate":"gabarit:reduire","erreur":"OSError: cannot write mode RGBA as JPEG","correction":[{"id":"gabarit:convertir_mode","args":{"mode":"RGB"}},{"id":"gabarit:reduire","args":{}}]}
```

`rejets.jsonl` (jamais appris comme bon ; sert à repérer les défauts du forgeron)
```json
{"entree":"reduire(image='a.png', largeur=-5)","raison":"execution_echouee","erreur":"ValueError"}
```

`eval/normaux.jsonl`
```json
{"entree":"mets a.png à 640 de large","attendu":{"fichier_existe":true,"largeur":640}}
```

`eval/pieges.jsonl`
```json
{"entree":"réduis photo_absente.png","attendu":{"refus":"fichier_absent"}}
```

### 31.5 Serena et l'agent

Bloc à modifier (le modèle rend le plan, l'assembleur rend un seul bloc de code) :
```json
{"canal":"bloc_modifier","contexte":{"fichier":"clients/views.py","bloc":{"type":"django_view","nom":"liste_clients"}},"entree":"pagine par NOMBRE_1","plan":[{"id":"gabarit:django_paginer","args":{"bloc":"liste_clients","par_page":"NOMBRE_1"}}]}
```

Script d'analyse agentgy (colonnes par type, jamais par nom) :
```json
{"canal":"analysis_script","contexte":{"colonnes":[{"type":"numerique"},{"type":"numerique"},{"type":"categorie"}]},"entree":"cherche les liens entre les montants","plan":[{"id":"gabarit:correlations","args":{"colonnes":{"type":"numerique"}}}]}
```

Agent autonome (un tour ; `arguments` est une chaîne JSON) :
```json
{"canal":"agent_autonome","entree":"lis FICHIER_1","tool_calls":[{"id":"t1","type":"function","function":{"name":"read_file","arguments":"{\"path\":\"FICHIER_1\"}"}}]}
```

`cles/prompts.json` et `cles/exclusions.json` :
```json
{"serena.bloc_modifier":{"canal":"bloc_modifier","competence":"django"},"agent.analyse":{"canal":"analysis_script","competence":"statistiques"}}
```
```json
{"agentgy":["cmd:rm","py:os.system"],"serena":[]}
```

### 31.6 Volumes de départ (à ajuster selon l'éval)

| Jeu | Volume |
|---|---|
| Socle | 50 000 à 200 000 exemples |
| Une compétence | 3 000 à 20 000, au moins 20 formulations par action fréquente |
| Éval par compétence | au moins 200 normaux et 50 pièges, dont 30 demandes écrites à la main |

## 32. Exigences pour bien mettre en place

**Matériel** : x86_64 ; 4 cœurs et 8 Go de RAM conseillés pour entraîner en travaillant ; 10 Go de disque libre. Le processeur et la RAM réels restent à relever (17.3).

**Logiciel** : tout est déjà présent d'après la section 9 (Python, JAX, Flax, optax, tokenizers, Django, PostgreSQL). Sur un système live, `blackops/` et la base doivent être sur un **stockage persistant**, sinon l'apprentissage disparaît à l'extinction.

**Critères de qualité, tous bloquants**

| Critère | Seuil de départ |
|---|---|
| Code qui compile | 100 % |
| Audit en liste blanche | 100 % |
| Pièges | 100 % |
| Résultat vérifié sur les normaux (19.2) | 95 % |
| Action hors catalogue | 0 |
| Débit de génération | ≥ 50 jetons/s |
| Poids d'une compétence | ≤ 10 Mo |
| RAM totale | < 500 Mo, mesurée |

**Méthode** : tests écrits avant le modèle ; chaque étape sans modèle d'abord ; une seule compétence jusqu'au bout avant la deuxième ; dépôt git pour le code, les gabarits et les évals.

**Limite à garder en tête** : 10 Mo donnent un **bon sélecteur et assembleur** d'actions connues, pas un programmeur généraliste. L'intelligence vient surtout du catalogue, du code existant, des types et de la vérification.

## 33. Le chemin de construction

Les numéros renvoient aux tableaux d'ordre des sections précédentes. On ne passe au jalon suivant que si la sortie est obtenue.

| Jalon | Contenu | Étapes | Sortie mesurable |
|---|---|---|---|
| 0. **Preuve de vitesse** | Réseau de 29.1 avec poids aléatoires : débit, durée d'un pas, RAM | nouveau | ≥ 50 jetons/s ; chiffres notés |
| 1. Connaître | Catalogue, état, inventaire, empreintes par action | 1, 2, 9, 30 | Deux lancements identiques |
| 2. Produire sans modèle | Gabarits, plan typé, assembleur, audit, vérification du résultat | 3, 6, 8, 12, 14, 31, 32 | `creer_pdf` juste, pièges refusés |
| 3. Brancher | API, format `.gy`, Serena puis l'agent, `tool_calls` | 7, 10, 11, 16 | Un PDF demandé depuis Serena |
| 4. Reprendre l'existant | Cascade niveau 1, lecture et patch de projet | 17, 18, 19 | Une fonction existante réutilisée et testée |
| 5. Socle | Jeux du socle, vocabulaire, préentraînement | 43 à 49 | Seuils du socle atteints |
| 6. Première compétence | Dataset, entraînement, masquage, pointeur, décodage contraint | 4, 5, 13, 33, 50 | Tous les critères de 32 |
| 7. Continu | Lacunes, file, entraîneur à tranches, registre corrigé, chaîne de hachage | 15, 24 à 29 | Une action ajoutée est apprise pendant que tu travailles, sans régression |
| 8. Grandir | Compétences découvertes, outils composés, architecte | 34 à 42 | Un petit projet assemblé qui passe ses tests |
| 9. Sciences | Références, oracles, attentes | 20 à 23 | Un code faux mais exécutable est rejeté |

**Première semaine** : jalon 0, puis jalon 1. Le jalon 0 passe avant tout : il confirme ou corrige les tailles, les budgets et les délais de ce cahier.

## 34. Restant à trancher

1. Confirmation avant de remplacer une version active : la garder (retenu en 27) ou passer en automatique ?
2. Niveau 4 : quel générateur plus gros, et est-il permis hors ligne sur la machine ?
3. Format des clés dans les prompts de Serena et de l'agent (17.1).
4. Première compétence à mener au bout : `images` / `creer_pdf` est proposée.
5. Processeur et RAM exacts (17.3).

## 35. Modules repris de l'agent

Code autonome d'Agentgy dans `agentgy-lib/` (commun, entrainement, spark, agent), décrit dans `agentgy-lib/README.md`.
Datasets : `python3 -m entrainement.datasets_agentgy` → `catalogue/agentgy_capacites.jsonl` et `socle/agentgy/`.
Cibles (code attendu par l'agent) : `python3 -m entrainement.datasets_cibles` → `socle/agentgy/cibles/`.

## Composition (moteur/composition.py)

Demande -> plan -> code. Chaque étape est une action servie de `collecte/scenarios.py`, vérifiée au catalogue.

1. Découpe : « puis », « ensuite », « ; », et « et » ou « , » devant un verbe d'action.
2. Références : « -la », « -le », « la copier », « dedans », « le dossier », « ce fichier », « l'archive ». Un seul candidat, sinon refus.
3. Disque simulé : source absente, mauvais type, destination existante, parent absent, dossier non vide. Le disque réel est lu pour les chemins absolus de Serena.
4. Refus : négation, condition, répétition, pluriel, valeur manquante. Rien n'est inventé.

`planifier(demande, client)` rend le plan (étape, action, confiance, arguments, code) ; le refus porte `.etape`.

### Conséquences, disciplines, boucle sans fin

- Chaque étape porte `discipline` et `consequences` (créé, écrasé, supprimé) ; `remarques` signale un contenu écrasé ou un travail annulé.
- `catalogue/domaines.json` : module -> discipline, modifiable. Inconnu : `non_classe`.
- `python3 -m entrainement.continu` ne s'arrête plus (`--une-fois` pour un tour). Chaque tour compare de nouvelles compositions prédites à leur exécution.

### Service de l'agent et actions issues de l'introspection

- Scripts de l'agent (formule, graphique, statistique, modèle à entraîner, ontologie, document, script, tâche) : `moteur/cibles_agent.py` rend le code du catalogue. Nom exact : la cible. Formulation libre : la plus proche, annoncée en première ligne du code (« à vérifier »).
- JSON de l'agent (`moteur/json_agent.py`) : intention et filtre de table. Au moindre doute, `{"action": null}` ou `{"table": null}`, et l'agent suit son traitement habituel.

### Boucle de raisonnement et d'apprentissage

    proposer (classer, vérifier) -> agir (le client exécute) -> observer -> réfléchir -> réviser -> mémoriser -> apprendre

- Agent : sa demande de correction vaut « échec ». La cible fautive est écartée (et celles qui importent un module absent) ; 3 échecs de suite arrêtent la boucle (`boucle_epuisee`).
- Serena : un résultat en échec déclenche une observation en lecture seule (dossier, module), puis la cause et le conseil. Rien n'est réexécuté.
- Mémoire : `donnees/memoire.jsonl` (`moteur/memoire.py`).
- Succès : `POST /v1/retour {"demande", "entree", "issue": "reussi"|"echec", "erreur"}`, à appeler par l'agent après exécution.
- Jugement : `python3 -m entrainement.boucle` (scripts de l'agent, effet immédiat) ; `python3 -m entrainement.usage` (commandes de Serena : « oui » devient un exemple d'entraînement).

- `python3 -m moteur.actions_introspection` liste les fonctions candidates ; recopiez celles que vous acceptez dans `catalogue/actions_admises.txt`.
