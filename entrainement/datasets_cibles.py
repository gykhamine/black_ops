"""Datasets cibles de l'agent : python3 -m entrainement.datasets_cibles

Chaque exemple associe une demande au code que l'agent attend, repris de ses catalogues.
verifie = True : le code a été exécuté ici sur des données d'essai.
verifie = False : le code compile et passe les contrôles de l'exécuteur, sans résultat obtenu.
"""
from __future__ import annotations

import importlib
import sys
import warnings

from entrainement.datasets_serena import ecrire, est_eval, ligne
from introspection.serena.capacites import RACINE

for _d in ("commun", "agent", "entrainement", "spark"):
    sys.path.append(str(RACINE / "agentgy-lib" / _d))

import numpy as np
import pandas as pd

from engine import executor, i18n

DOSSIER = RACINE / "socle" / "agentgy" / "cibles"
N = 60
ALEA = np.random.default_rng(0)


def table() -> pd.DataFrame:
    a = ALEA.integers(20, 200, N).astype(float)
    return pd.DataFrame({
        "categorie": ["a", "b", "c"] * (N // 3),
        "zone": ["n", "n", "s", "s", "e", "e"] * (N // 6),
        "montant": a,
        "quantite": a / 2 + ALEA.integers(1, 30, N),
        "cout": ALEA.integers(1, 15, N).astype(float),
        "date": pd.date_range("2026-01-01", periods=N, freq="D"),
        "actif": [True, False] * (N // 2),
    })


def cibles(fiche: dict) -> list:
    """Données d'essai possibles pour une formule, de la plus probable à la moins probable."""
    df = table()
    if fiche["cible_type"] == "table":
        zones = {"zone_a": [[100.0], [250.0], [80.0]], "zone_b": [[18.0]]}
        return [df, df[["montant", "quantite", "cout"]], df[["categorie", "zone"]], zones]
    texte = pd.Series(["alpha beta", "gamma", "alpha", "delta epsilon"] * (N // 4))
    return [df["montant"], texte, df["date"], df["actif"], pd.Series(["01:30", "00:45"] * 30),
            pd.Series(["[1, 2, 3]", "[4, 5, 6]"] * 30), pd.Series(["a,b", "b,c", "a"] * 20)]


def charger(code: str, fonction: str, modules: set):
    """Mêmes contrôles que le bac à sable de l'agent, sans processus isolé (code de ses catalogues)."""
    erreur = executor._valider_code(code)
    if erreur:
        raise ValueError(erreur)
    espace = {"__builtins__": executor._builtins_surs(modules)}
    exec(code, espace)
    return espace[fonction]


def formule(fiche):
    f = charger(fiche["code"], "formule", executor.DEFAULT_MODULES_AUTORISES_FORMULE)
    for cible in cibles(fiche):
        try:
            if f(cible) is not None:
                return True
        except Exception:
            pass
    return False


def graphique(fiche):
    import matplotlib.pyplot as plt

    f = charger(fiche["code"], "dessiner", executor.DEFAULT_MODULES_AUTORISES_GRAPHIQUE_BI)
    df = table()
    mini = fiche.get("nombre_colonnes_min") or 1
    maxi = fiche.get("nombre_colonnes_max") or 6
    ordres = [["categorie", "montant", "quantite", "cout", "zone", "date"],
              ["montant", "quantite", "cout", "categorie", "zone", "date"],
              ["date", "montant", "quantite", "cout", "categorie", "zone"],
              ["categorie", "zone", "montant", "quantite", "cout", "date"]]
    for ordre in ordres:
        for n in {mini, min(maxi, 3), maxi}:
            try:
                if f(df, ordre[:max(n, mini)]) is not None:
                    return True
            except Exception:
                pass
            finally:
                plt.close("all")
    return False


def paire(canal, slug, langue, nom, desc, code, ok):
    return ligne("agentgy_cibles", f"agentgy:{canal}.{slug}", "execution" if ok else "catalogue",
                 canal=canal, langue=langue, demande=f"{nom} : {desc}" if desc else nom, cible=code) | {"verifie": ok}


def variables_test(test: dict, binaire: bool = False, facteurs: int = 1) -> dict:
    df = table()
    if binaire:          # deux modalités par variable qualitative
        df["categorie"] = ["a", "b"] * (N // 2)
        df["zone"] = ["n", "n", "s", "s"] * (N // 4)
    sortie = {}
    for role in test["roles"]:
        cle, genre = role["cle"], str(role.get("genre"))
        if cle == "groupe":
            v = ("categorie", "quali", df["categorie"])
        elif cle == "groupe2":
            v = ("zone", "quali", df["zone"])
        elif genre == "quali":
            colonne = "categorie" if cle == "a" else "zone"
            v = (colonne, "quali", df[colonne])
        else:
            colonne = "montant" if cle == "a" else "quantite"
            v = (colonne, "quanti_continue", df[colonne])
        item = {"nom": v[0], "genre": v[1], "valeurs": v[2].tolist()}
        if role.get("multiple") and cle == "explicatives":
            autre = "zone" if genre == "quali" else "cout"
            item = [item, {"nom": autre, "genre": v[1], "valeurs": df[autre].tolist()}][:facteurs]
        sortie[cle] = item
    return sortie


def essais_test(test: dict):
    """Jeux de variables possibles : complet, puis sans les groupes ou sans la seconde variable."""
    for binaire in (False, True):
        for facteurs in (1, 2):
            v = variables_test(test, binaire, facteurs)
            for retire in ((), ("groupe",), ("b",)):
                yield {k: x for k, x in v.items() if k not in retire}


PETITS = ("script", "document", "tache", "ontologie", "modele")


def essai_officiel(canal: str, code: str) -> bool:
    """Exécute un exemple officiel et contrôle le retour attendu par l'agent."""
    espace = {}
    try:
        exec(code, espace)
        if canal == "script":
            return executor._valider_structure_resultat(espace["executer"](table()), executor.CLES_RESULTAT) is None
        if canal == "document":
            enregistrement = {"id": 1, "nom": "Essai", "montant": 100, "quantite": 2, "date": "2026-01-01"}
            resultat = espace["executer"](enregistrement)
            return executor._valider_structure_resultat(resultat, executor.CLES_DOCUMENT) is None
        if canal == "tache":
            return "resume" in espace["executer"]()
        if canal == "ontologie":
            import networkx as nx

            g = nx.DiGraph()
            g.add_node("table:ventes", type="table", label="ventes")
            g.add_node("champ:montant", type="champ", label="montant")
            g.add_edge("table:ventes", "champ:montant")
            return isinstance(espace["etendre"](g), nx.DiGraph)
        X = ALEA.random((80, 3))
        y = (X.sum(axis=1) > 1.5).astype(float)
        sortie = espace["entrainer"](X, y)
        return sortie is not None
    except Exception:
        return False


def canaux_officiels(langue: str) -> list:
    """Les sept canaux de code de l'agent, à partir de ses exemples."""
    dossier = RACINE / "agentgy-lib" / "agent" / "exemples"
    import exemples.exemples_agent as ex

    importlib.reload(ex)
    D = {"fr": ("script d'analyse d'une table", "script qui produit un document depuis un enregistrement",
                "tâche planifiée ou conditionnelle", "couche personnalisée de l'ontologie",
                "modèle d'IA linéaire avec scikit-learn", "modèle d'IA perceptron avec Flax",
                "modèle d'IA : "),
         "en": ("table analysis script", "script producing a document from a record",
                "scheduled or conditional task", "custom ontology layer",
                "linear AI model with scikit-learn", "Flax perceptron AI model", "AI model: ")}[langue]
    liste = [("script", "analyse_decision", D[0], (dossier / "skill_exemple.py").read_text(encoding="utf-8")),
             ("script", "exemple", D[0], str(ex.EXEMPLE_SCRIPT_PYTHON)),
             ("document", "exemple", D[1], str(ex.EXEMPLE_SCRIPT_DOCUMENT)),
             ("tache", "exemple", D[2], str(ex.EXEMPLE_TACHE)),
             ("ontologie", "couche", D[3], str(ex.EXEMPLE_COUCHE_ONTOLOGIE)),
             ("modele", "sklearn", D[4], str(ex.EXEMPLE_MODELE_IA)),
             ("modele", "flax", D[5], str(ex.EXEMPLE_MODELE_IA_FLAX))]
    for f in sorted((RACINE / "agentgy-lib" / "entrainement" / "IA" / "modeles_scripts").glob("*.py")):
        liste.append(("modele", f.stem, D[6] + f.stem.replace("_", " "), f.read_text(encoding="utf-8")))
    for nom in ("EXEMPLE_FORMULE_COLONNE", "EXEMPLE_FORMULE_TABLE"):
        code = str(getattr(ex, nom))
        fiche = {"code": code, "cible_type": "table" if nom.endswith("TABLE") else "colonne"}
        try:
            ok = formule(fiche)
        except Exception:
            ok = False
        p = paire("formule", nom.lower(), langue, nom.replace("EXEMPLE_", "").replace("_", " ").lower(), "", code, ok)
        liste.append(p)
    for nom in ("EXEMPLE_GRAPHIQUE_BI_COLONNE", "EXEMPLE_GRAPHIQUE_BI_MULTIPLES"):
        code = str(getattr(ex, nom))
        try:
            ok = graphique({"code": code, "nombre_colonnes_min": 1, "nombre_colonnes_max": 3})
        except Exception:
            ok = False
        liste.append(paire("graphique", nom.lower(), langue, nom.replace("EXEMPLE_", "").replace("_", " ").lower(), "", code, ok))
    return [x if isinstance(x, dict) else paire(x[0], x[1], langue, x[2], "", x[3], essai_officiel(x[0], x[3]))
            for x in liste]


def construire():
    warnings.simplefilter("ignore")
    lignes, rejets = [], []
    for langue in ("fr", "en"):
        i18n.utiliser_langue(langue)
        # les textes des catalogues sont résolus à l'import : on recharge dans chaque langue
        import engine.formules_science, engine.formules_calcul, engine.graphiques_science, engine.graphiques_bi
        for m in (engine.formules_science, engine.formules_calcul, engine.graphiques_science, engine.graphiques_bi):
            importlib.reload(m)
        catalogues = (("formule", engine.formules_calcul.FORMULES_PREDEFINIES, formule),
                      ("graphique", engine.graphiques_bi.GRAPHIQUES_BI_PREDEFINIS, graphique))
        for canal, fiches, essai in catalogues:
            for fiche in fiches:
                try:
                    ok = essai(fiche)
                except Exception as e:
                    rejets.append((canal, fiche["slug"], langue, str(e)[:120]))
                    continue
                lignes.append(paire(canal, fiche["slug"], langue, str(fiche["nom"]),
                                    str(fiche["description"]), fiche["code"], ok))

        from engine import statistiques
        for test in statistiques.CATALOGUE_TESTS:
            cle = test["cle"]
            code = ("def script(variables, params=None):\n    from engine import statistiques\n"
                    f"    return statistiques.executer({cle!r}, variables, params)\n")
            ok = False
            for variables in essais_test(test):
                try:
                    statistiques.executer(cle, variables, {})
                    ok = True
                    break
                except Exception:
                    pass
            lignes.append(paire("statistique", cle, langue, str(test["nom"]), str(test["aide"]), code, ok))

        lignes += canaux_officiels(langue)

    for canal in sorted({l["canal"] for l in lignes}):
        du_canal = [l for l in lignes if l["canal"] == canal]
        ecrire(DOSSIER / f"{canal}.jsonl", [l for l in du_canal if canal in PETITS or not est_eval(l["source"])])
        evals = [l for l in du_canal if canal not in PETITS and est_eval(l["source"])]
        if evals:
            ecrire(DOSSIER / "eval" / f"{canal}.jsonl", evals)
        print(f"{canal} : {sum(l['verifie'] for l in du_canal)}/{len(du_canal)} exécutés")
    print("rejets :", len(rejets), rejets[:10])


if __name__ == "__main__":
    construire()
