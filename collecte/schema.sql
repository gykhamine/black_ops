-- README_PLAN.md, section 3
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

-- Services systemd (un relevé = une photo ; les photos successives montrent les redémarrages)
CREATE TABLE IF NOT EXISTS releve_services (
  id INTEGER PRIMARY KEY,
  boot_id TEXT, portee TEXT NOT NULL, releve_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS service (
  releve_id INTEGER NOT NULL REFERENCES releve_services(id),
  nom TEXT NOT NULL, description TEXT,
  load_state TEXT, active_state TEXT, sub_state TEXT, unit_file_state TEXT,
  genre TEXT, politique_restart TEXT, nrestarts INTEGER, resultat TEXT, code_sortie INTEGER,
  actif_depuis INTEGER, memoire_octets INTEGER,
  etat TEXT NOT NULL,              -- en_cours, termine, dormant, arrete, en_redemarrage, en_echec, masque, introuvable
  redemarre INTEGER NOT NULL,      -- redémarrage automatique, ou relancé depuis le relevé précédent
  PRIMARY KEY (releve_id, nom)
);

CREATE TABLE IF NOT EXISTS service_lien (
  releve_id INTEGER NOT NULL REFERENCES releve_services(id),
  service TEXT NOT NULL, relation TEXT NOT NULL, cible TEXT NOT NULL,
  PRIMARY KEY (releve_id, service, relation, cible)
);

CREATE TABLE IF NOT EXISTS service_journal (
  releve_id INTEGER NOT NULL REFERENCES releve_services(id),
  service TEXT NOT NULL, message TEXT NOT NULL, gabarit TEXT
);

-- Ce que Black Ops propose, ce que le superviseur décide, ce qui s'est passé
CREATE TABLE IF NOT EXISTS proposition (
  id INTEGER PRIMARY KEY,
  releve_id INTEGER NOT NULL REFERENCES releve_services(id),
  service TEXT NOT NULL, constat TEXT NOT NULL, cause TEXT NOT NULL,
  genre TEXT NOT NULL CHECK (genre IN ('diagnostic','action')),
  code TEXT NOT NULL,
  decision TEXT NOT NULL DEFAULT 'en_attente'
    CHECK (decision IN ('en_attente','acceptee','refusee','executee','perimee')),
  motif TEXT, code_retour INTEGER, sortie TEXT, etat_apres TEXT,
  cree_le TEXT NOT NULL, decide_le TEXT
);

-- Réseau, bus, entrées et sorties
CREATE TABLE IF NOT EXISTS releve_reseau (id INTEGER PRIMARY KEY, boot_id TEXT, releve_le TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sonde_reseau (
  releve_id INTEGER NOT NULL REFERENCES releve_reseau(id),
  sonde TEXT NOT NULL,
  statut TEXT NOT NULL CHECK (statut IN ('ok','absent','refus')),
  detail TEXT,
  PRIMARY KEY (releve_id, sonde)
);

CREATE TABLE IF NOT EXISTS element_reseau (
  releve_id INTEGER NOT NULL REFERENCES releve_reseau(id),
  sonde TEXT NOT NULL, cle TEXT NOT NULL, valeur TEXT NOT NULL,
  PRIMARY KEY (releve_id, sonde, cle, valeur)
);

-- Configurations (/etc)
CREATE TABLE IF NOT EXISTS releve_config (id INTEGER PRIMARY KEY, racine TEXT NOT NULL, releve_le TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS fichier_config (
  releve_id INTEGER NOT NULL REFERENCES releve_config(id),
  chemin TEXT NOT NULL,
  statut TEXT NOT NULL CHECK (statut IN ('lu','secret','refus','binaire','lien','special')),
  droits TEXT, uid INTEGER, gid INTEGER, taille INTEGER, cible TEXT,
  format TEXT, empreinte TEXT,
  modifie_du_paquet INTEGER,        -- NULL : non vérifié
  PRIMARY KEY (releve_id, chemin)
);

-- Rangés par contenu : un fichier inchangé n'est pas recopié à chaque relevé
CREATE TABLE IF NOT EXISTS reglage (
  empreinte TEXT NOT NULL, position INTEGER NOT NULL,
  section TEXT, cle TEXT NOT NULL, valeur TEXT,
  PRIMARY KEY (empreinte, position)
);

-- Épisodes provoqués sur les services d'exercice (README_APPRENTISSAGE.md)
CREATE TABLE IF NOT EXISTS episode (
  id INTEGER PRIMARY KEY,
  releve_avant INTEGER NOT NULL REFERENCES releve_services(id),   -- symptômes, avant réparation
  releve_apres INTEGER NOT NULL REFERENCES releve_services(id),
  service TEXT NOT NULL, faute TEXT NOT NULL, variante TEXT NOT NULL,
  reparation TEXT NOT NULL, repare INTEGER NOT NULL, lieu TEXT NOT NULL,
  symptomes TEXT NOT NULL,         -- JSON : ce qui était visible
  fait_le TEXT NOT NULL
);

-- /var : journaux (messages sans leurs valeurs), caches et autres (inventaire seul)
CREATE TABLE IF NOT EXISTS releve_var (id INTEGER PRIMARY KEY, racine TEXT NOT NULL, releve_le TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS dossier_var (
  releve_id INTEGER NOT NULL REFERENCES releve_var(id),
  chemin TEXT NOT NULL, fichiers INTEGER NOT NULL, octets INTEGER NOT NULL,
  ouverts_a_tous INTEGER NOT NULL, setuid INTEGER NOT NULL, refus INTEGER NOT NULL, age_jours REAL NOT NULL,
  PRIMARY KEY (releve_id, chemin)
);

CREATE TABLE IF NOT EXISTS evenement_var (
  releve_id INTEGER NOT NULL REFERENCES releve_var(id),
  source TEXT NOT NULL, gabarit TEXT NOT NULL,
  priorite INTEGER,                -- journald (0 à 7) ; NULL pour un fichier texte
  nombre INTEGER NOT NULL
);

-- Le noyau vu comme des fichiers : /proc, /sys, /dev, /run (seuls les deux derniers relevés sont gardés)
CREATE TABLE IF NOT EXISTS releve_noyau (id INTEGER PRIMARY KEY, boot_id TEXT, releve_le TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS entree_noyau (
  releve_id INTEGER NOT NULL REFERENCES releve_noyau(id),
  chemin TEXT NOT NULL, genre TEXT NOT NULL, droits INTEGER NOT NULL, uid INTEGER NOT NULL,
  majeur INTEGER, mineur INTEGER, cible TEXT, valeur TEXT,
  PRIMARY KEY (releve_id, chemin)
);

-- Environnement GNOME : réglages, API GTK, extensions, objets D-Bus, applications
CREATE TABLE IF NOT EXISTS element_gnome (
  genre TEXT NOT NULL,   -- reglage, methode, propriete, signal, extension, dbus, application
  cible TEXT NOT NULL, nom TEXT NOT NULL,
  detail TEXT, resume TEXT, description TEXT,
  PRIMARY KEY (genre, cible, nom)
);

CREATE TABLE IF NOT EXISTS essai_gnome (
  schema TEXT NOT NULL, cle TEXT NOT NULL, valeur TEXT NOT NULL, acceptee INTEGER NOT NULL,
  PRIMARY KEY (schema, cle, valeur)
);
