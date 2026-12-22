"""Datasets bloc par bloc et par canal, tirés du code réel de Serena.

python3 -m entrainement.datasets_blocs /chemin/gscode
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import types
from collections import Counter
from pathlib import Path

from introspection.serena.nettoyeurs import Moteur, Projet

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "socle" / "serena"
LANGAGES = {".py": "python", ".js": "javascript", ".sh": "bash", ".css": "css", ".html": "html",
            ".c": "c", ".h": "c", ".cpp": "cpp", ".json": "json"}
EXCLUS = {"__pycache__", "i18n", "i18n_defaults", "icon", "legal", ".git"}
SECRET = re.compile(r"PRIVATE KEY|(?i:api[_-]?key|secret|token|password)\s*=\s*['\"][A-Za-z0-9+/_\-]{16,}['\"]")
MAX_CARACTERES = 2500  # au-delà, le bloc ne tient pas dans le contexte prévu (29.1)


def bouchon_gtk():
    """Permet d'importer les modules de Serena sans GTK (rien n'est affiché)."""
    class Meta(type):
        def __getattr__(c, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return Meta(n, (Base,), {})

        def __or__(c, o):
            return c

    class Base(metaclass=Meta):
        def __init__(self, *a, **k):
            pass

        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return lambda *a, **k: Base()

    class Module(types.ModuleType):
        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return Meta(n, (Base,), {})

    gi, depot = types.ModuleType("gi"), types.ModuleType("gi.repository")
    gi.require_version = lambda *a: None
    depot.__getattr__ = Module
    gi.repository = depot
    sys.modules.update({"gi": gi, "gi.repository": depot})


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode()).hexdigest()


def est_eval(source: str) -> bool:  # 31.1 : séparation par fichier source
    return int(empreinte(source), 16) % 10 in (0, 1)


class Ecrivain:
    def __init__(self):
        self.lots, self.vus, self.compte = {}, set(), Counter()

    def ajouter(self, groupe, nom, source, **champs):
        ex = empreinte(json.dumps([groupe, nom, champs], sort_keys=True))[:12]
        if ex in self.vus:
            return
        self.vus.add(ex)
        chemin = Path(groupe) / ("eval" if est_eval(source) else "") / f"{nom}.jsonl"
        self.lots.setdefault(chemin, []).append({"ex": ex, "source": source, "verifie": True, **champs})

    def ecrire(self):
        for groupe in ("interfaces", "projets", "canaux", "contrats"):
            shutil.rmtree(SORTIE / groupe, ignore_errors=True)
        for chemin, lignes in sorted(self.lots.items()):
            (SORTIE / chemin).parent.mkdir(parents=True, exist_ok=True)
            (SORTIE / chemin).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes),
                                         encoding="utf-8")
            self.compte[chemin.parts[0]] += len(lignes)


def lire(racine: Path, fichiers=None):
    for f in sorted(fichiers or racine.rglob("*")):
        if not f.is_file() or f.suffix not in LANGAGES or EXCLUS & set(f.relative_to(racine).parts):
            continue
        try:
            code = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if code.strip():
            yield f.relative_to(racine).as_posix(), code


def demande(bloc: dict) -> tuple[str, str]:
    """(texte, origine) : docstring, sinon titre construit sur le type et le nom."""
    if bloc["type"] in ("function", "class"):
        trouve = re.search(r'(?:def|class)[^\n]*:\n\s+[rf]?"""\s*([^\n"]{12,})', bloc["code"])
        if trouve:
            return trouve.group(1).strip(), "docstring"
    return f"Écrire le bloc {bloc['type']} {bloc['name']}".strip(), "nom"


def interface_de(chemin: str, langage: str, bloc: dict) -> str:
    nom = Path(chemin).name
    django = {"models.py": "django_model", "views.py": "django_view", "vues.py": "django_view",
              "forms.py": "django_form", "urls.py": "django_url", "settings.py": "django_settings"}
    if langage == "python" and nom in django and bloc["type"] in ("class", "function", "other"):
        return django[nom]
    if langage == "bash":
        return "shell"
    if langage in ("c", "cpp"):
        return "c_block"
    if langage in ("css", "javascript"):
        return langage
    if langage == "html":
        return "template"
    return bloc["type"] if bloc["type"] in ("function", "class") else "other"


def construire(serena: Path):
    bouchon_gtk()
    lien = Path(tempfile.mkdtemp()) / "serena_source"
    lien.symlink_to(serena, target_is_directory=True)
    sys.path.insert(0, str(lien.parent))
    mod = lambda nom: importlib.import_module(f"serena_source.{nom}")
    parser, base = mod("parser"), mod("database")
    prompts = base.DEFAULT_AI_PROMPTS
    fr = json.loads((serena / "i18n_defaults" / "fr.json").read_text(encoding="utf-8"))
    gabarit = fr["ai_engine/block_engine.py:prompt:gabarit"]
    sans_dep = fr["ai_engine/block_engine.py:prompt:sans_dependance"]
    moteur, projet = Moteur(), Projet()
    w = Ecrivain()

    # ── projets générés par les créateurs de Serena ─────────────────
    tmp = Path(tempfile.mkdtemp())
    plugin = mod("widgets.plugin_creator").creer(tmp / "p", "Mon outil")
    ext = mod("widgets.extension_creator").creer(tmp / "e", "Mon ajout")
    gnome = mod("widgets.gnome_extension_creator").creer(tmp / "g", "essai@gscode.local", "Essai")
    django = [p for p in RACINE.rglob("*.py") if p.relative_to(RACINE).parts[0] in ("config", "modeles", "api")]
    projets = {
        "plugin_gtk": list(lire(plugin)), "extension_serena": list(lire(ext)),
        "extension_gnome": list(lire(gnome)), "application_gtk": list(lire(serena)),
        "django": list(lire(RACINE, django)),
    }

    refus = Counter()
    blocs_par_type = {}
    for type_projet, fichiers in projets.items():
        for chemin, code in fichiers:
            langage, source = LANGAGES[Path(chemin).suffix], f"{type_projet}/{chemin}"
            blocs = parser.parse_blocks(code, chemin)
            assert "".join(b["code"] for b in blocs) == code, source
            faits = []
            for i, bloc in enumerate(blocs):
                texte = bloc["code"]
                resume = f"{bloc['type']}:{bloc['name']}"[:80]
                if not texte.strip():
                    continue
                if SECRET.search(texte):
                    refus["secret_possible"] += 1
                elif len(texte) > MAX_CARACTERES:
                    refus["bloc_trop_long"] += 1
                else:
                    interface = interface_de(chemin, langage, bloc)
                    role = prompts.get(f"Bloc: {interface}") or prompts["Bloc: other"]
                    consigne, origine = demande(bloc)
                    contexte = {"projet": type_projet, "fichier": chemin, "langage": langage,
                                "position": i, "blocs_avant": faits[-12:]}
                    w.ajouter("projets", type_projet, source, contexte=contexte, demande=consigne,
                              origine_demande=origine, cible=texte)
                    w.ajouter("interfaces", interface, source, role=role, contexte=contexte,
                              demande=consigne, origine_demande=origine, cible=texte)
                    blocs_par_type.setdefault((type_projet, langage), []).append(
                        (source, chemin, bloc, consigne, interface))
                faits.append(resume)

    # ── canaux : prompts réels, réponse contrôlée par le nettoyeur réel ──
    fence = chr(96) * 3

    def prompt_bloc(interface, avant, consigne, mode_format):
        role = prompts.get(f"Bloc: {interface}") or prompts["Bloc: other"]
        return gabarit.format(role, sans_dep, avant, consigne, prompts[f"Système: format — {mode_format}"])

    for (type_projet, langage), blocs in blocs_par_type.items():
        for source, chemin, bloc, consigne, interface in blocs[::7] if type_projet == "application_gtk" else blocs:
            cible = bloc["code"].strip()
            if fence in cible:
                continue
            reponse = f"{fence}{langage}\n{cible}\n{fence}"
            sig = cible.splitlines()[0]
            for canal, format_ in (("modify", "par défaut"), ("contextual_modify", "modification contextuelle")):
                if moteur._clean_code_output(reponse, interface) == cible:
                    w.ajouter("canaux", canal, source, systeme=prompts["Système: génération de code"],
                              prompt=prompt_bloc(interface, sig, consigne, format_), reponse=reponse,
                              attendu=cible)
            if langage in ("c", "cpp") and moteur._clean_cpp_output(reponse) == cible:
                w.ajouter("canaux", "cpp_optimize", source, systeme=prompts["Système: génération de code"],
                          prompt=prompt_bloc("c_block", cible, "Optimise ce code", "optimisation C/C++"),
                          reponse=reponse, attendu=cible)
            entete = f"### {chemin}\n{reponse}\n"
            lus = projet._parse_project_response(entete)
            if lus == [{"path": chemin, "code": cible}]:
                w.ajouter("canaux", "projet_complet", source,
                          systeme=prompts["Système: générateur de projet complet"],
                          prompt=f"{consigne} (un seul bloc, fichier {chemin})", reponse=entete, attendu=lus)

    for type_projet, fichiers in projets.items():
        for chemin, code in fichiers:
            cible, langage = code.strip(), LANGAGES[Path(chemin).suffix]
            source, reponse = f"{type_projet}/{chemin}", f"{fence}{langage}\n{cible}\n{fence}"
            if len(cible) > MAX_CARACTERES or fence in cible or SECRET.search(cible):
                continue
            if moteur._clean_code_output(reponse, langage) != cible:
                continue
            nom = Path(chemin).name
            w.ajouter("canaux", "generation_fichier", source,
                      systeme=prompts["Système: génération de fichier"].replace("{fichier}", nom),
                      prompt=f"INSTRUCTION : écrire {chemin}", reponse=reponse, attendu=cible)
            premier = next((b for b in parser.parse_blocks(code, chemin) if b["code"].strip()), None)
            avant = code.replace(premier["code"], "", 1) if premier else ""
            w.ajouter("canaux", "fichier_entier", source,
                      systeme=prompts["Système: modification de fichier entier"],
                      prompt=fr["ai_engine/explain_dialogs.py:prompt:fichier_entier"].format(
                          avant, premier["name"], "", "Ajoute ce bloc au début du fichier"),
                      reponse=reponse, attendu=cible)
            for outil, args in (("write_file", {"path": chemin, "content": code}), ("read_file", {"path": chemin})):
                w.ajouter("canaux", "agent_autonome", source,
                          prompt=f"{'Écris' if outil == 'write_file' else 'Lis'} le fichier {chemin}",
                          tool_calls=[{"id": "t1", "type": "function",
                                       "function": {"name": outil, "arguments": json.dumps(args, ensure_ascii=False)}}])

    for nom in sorted(sys.stdlib_module_names):
        if nom.startswith("_") or nom in ("this", "antigravity", "idlelib"):
            continue
        try:
            doc = (importlib.util.find_spec(nom) and importlib.import_module(nom).__doc__) or ""
        except Exception:
            continue
        doc = doc.strip().split("\n")[0]
        if len(doc) > 15:
            w.ajouter("canaux", "recherche_modules", f"module:{nom}",
                      systeme=prompts["Système: recherche de modules Python"], prompt=doc, reponse=f"Py:{nom}",
                      attendu=f"Py:{nom}")

    commandes = {
        "Afficher l'espace disque libre": "df -h", "Afficher la mémoire utilisée": "free -h",
        "Lister tous les fichiers avec leurs détails": "ls -la", "Afficher le dossier courant": "pwd",
        "Compter les lignes du fichier notes.txt": "wc -l notes.txt",
        "Chercher les fichiers Python du dossier courant": "find . -name '*.py'",
        "Chercher le mot erreur dans app.log": "grep -n erreur app.log",
        "Afficher les 20 dernières lignes de app.log": "tail -n 20 app.log",
        "Afficher les 10 premières lignes de app.log": "head -n 10 app.log",
        "Afficher la taille du dossier courant": "du -sh .", "Afficher la version du noyau": "uname -r",
        "Lister les processus par usage processeur": "ps aux --sort=-%cpu",
        "Afficher les ports ouverts": "ss -tuln", "Trier le fichier noms.txt": "sort noms.txt",
        "Créer le dossier sauvegarde": "mkdir -p sauvegarde",
        "Copier le dossier src dans sauvegarde": "cp -r src sauvegarde",
    }
    for consigne, cmd in commandes.items():
        reponse = f"{fence}bash\n{cmd}\n{fence}"
        assert moteur._extract_shell_commands(reponse) == cmd
        assert subprocess.run(["bash", "-n", "-c", cmd], capture_output=True, timeout=10).returncode == 0
        w.ajouter("canaux", "terminal_gen", f"cmd:{cmd}", systeme=prompts["Système: génération de code"],
                  prompt=prompt_bloc("shell", "", consigne, "commande shell"), reponse=reponse, attendu=cmd)
        outil = shlex.split(cmd)[0]
        w.ajouter("canaux", "recherche_commandes", f"cmd:{cmd}",
                  systeme=prompts["Système: recherche de commandes Linux"], prompt=consigne,
                  reponse=f"Cmd:{outil}", attendu=f"Cmd:{outil}")

    # ── contrats : ce que Serena attend d'un plugin et d'une extension ──
    for type_projet, manifeste in (("plugin_gtk", "plugin.json"), ("extension_serena", "extension.json"),
                                   ("extension_gnome", "metadata.json")):
        fichiers = dict(projets[type_projet])
        definitions = {}
        for chemin, code in fichiers.items():
            if chemin.endswith(".py") and "/" not in chemin:
                definitions[chemin] = [n.name for n in ast.parse(code).body
                                       if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        w.ajouter("contrats", type_projet, type_projet, manifeste=json.loads(fichiers[manifeste]),
                  fichiers=sorted(fichiers), definitions=definitions,
                  origine="genere_par_le_createur_de_serena")
    from introspection.serena.capacites import extraire
    for fiche, _ in extraire(serena)[0]:
        if fiche["source"] == "extensions.py" and fiche["nom"].startswith("ExtensionAPI."):
            w.ajouter("contrats", "api_extension", fiche["id"], methode=fiche["nom"], params=fiche["params"],
                      resume=fiche["resume"])
    from introspection.serena.contrats import verifier_extension
    motifs = verifier_extension(dict(projets["extension_gnome"]))
    assert not motifs, motifs
    assert mod("widgets.plugin_install").entry_of(plugin) == plugin / "plugin.py"

    w.ecrire()
    return w.compte, refus, {k: len(v) for k, v in projets.items()}


def revalider() -> tuple[int, int]:
    """Repasse les réponses enregistrées dans les nettoyeurs copiés de Serena."""
    m, p = Moteur(), Projet()
    nettoyeurs = {
        "modify": lambda r: m._clean_code_output(r, ""), "contextual_modify": lambda r: m._clean_code_output(r, ""),
        "generation_fichier": lambda r: m._clean_code_output(r, ""),
        "fichier_entier": lambda r: m._clean_code_output(r, ""), "cpp_optimize": m._clean_cpp_output,
        "terminal_gen": m._extract_shell_commands, "projet_complet": p._parse_project_response,
    }
    total = erreurs = 0
    for f in (SORTIE / "canaux").rglob("*.jsonl"):
        if f.stem in nettoyeurs:
            for x in map(json.loads, f.read_text(encoding="utf-8").split("\n")[:-1]):
                total += 1
                erreurs += nettoyeurs[f.stem](x["reponse"]) != x["attendu"]
    return total, erreurs


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage : python3 -m entrainement.datasets_blocs /chemin/gscode")
    compte, refus, projets = construire(Path(sys.argv[1]).resolve())
    print("exemples", dict(compte), "\nécartés", dict(refus), "\nfichiers par projet", projets)
