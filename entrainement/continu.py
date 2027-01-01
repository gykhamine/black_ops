"""Apprentissage progressif (cahier 27 et 30 ; README_PLAN.md, étape 7).

    python3 -m entrainement.continu [--activer] [--boucle SECONDES] [--une-fois] [--sans-exercices]

Nouvelle empreinte -> nouveaux essais -> réentraînement -> jugement.
Une version active n'est remplacée qu'avec --activer (confirmation).
"""
from __future__ import annotations

import sys
import time

from collecte import bac_a_sable, base, catalogue_geant, configuration, noyau, reseau, scenarios, services, statique, var

from . import journaux, juger, modeles_systeme, reparer, zones


def a_essayer(db, module: str) -> bool:
    """Vrai si le module a des essais manquants ou une empreinte changée."""
    avant = dict(db.execute("SELECT id, empreinte FROM action WHERE module=?", (module,)))
    statique.remplir(db, module)
    apres = dict(db.execute("SELECT id, empreinte FROM action WHERE module=?", (module,)))
    faits = set(db.execute("SELECT action_id, scenario FROM essai WHERE env_hash=?", (base.env_hash(),)))
    voulus = {(e["action_id"], e["scenario"]) for e in scenarios.pour_module(module)}
    return any(avant.get(i) != h for i, h in apres.items()) or bool(voulus - faits)


def un_cycle(modules=None, activer: bool = False) -> dict | None:
    db = base.ouvrir()
    modules = modules or [*scenarios.ACTIONS, "commandes"]
    nouveaux = [m for m in modules if a_essayer(db, m)]
    db.commit()
    db.close()
    candidat = base.dossier_donnees() / "modeles" / "issue_candidat.gy"
    if nouveaux:
        bac_a_sable.main(nouveaux)
    elif candidat.exists() and not activer:
        return None
    return modeles_systeme.construire(activer)


def observer_services() -> None:
    """Photo des services et propositions. Aucune action sur la machine."""
    from moteur import superviseur
    db = base.ouvrir()
    try:
        releve_id = services.relever(db)
        print(services.resume(db, releve_id))
        print(f"{superviseur.proposer(db, releve_id)} proposition(s) pour le superviseur")
    except services.SystemdIndisponible as e:
        print(f"services non relevés : {e}")
    finally:
        db.close()


def observer_reseau() -> None:
    db = base.ouvrir()
    try:
        print(reseau.resume(db, reseau.relever(db)))
    finally:
        db.close()


def observer_configuration() -> None:
    db = base.ouvrir()
    try:
        print(configuration.resume(db, configuration.relever(db)))
    finally:
        db.close()


def apprendre_var(activer: bool = False) -> None:
    db = base.ouvrir()
    try:
        print(var.resume(db, var.relever(db)))
        print("\n".join(journaux.apprendre(db, activer)))
    finally:
        db.close()


def apprendre_noyau() -> None:
    db = base.ouvrir()
    try:
        print(noyau.resume(db, noyau.relever(db)))
        r = zones.entrainer_zone(db, "noyau")
        print(f"noyau : {r['exemples']} exemples, {len(r['inhabituels'])} inhabituel(s)" if r["entrainee"]
              else f"noyau : NON entraînée ({r['exemples']} exemples)")
    finally:
        db.close()


def apprendre_gnome() -> None:
    from . import gnome
    db = base.ouvrir()
    try:
        print("\n".join(gnome.apprendre(db)))
    except Exception as e:  # pas de session graphique, gi absent : la boucle continue
        print(f"GNOME non relevé : {e}")
    finally:
        db.close()


def apprendre_du_catalogue() -> None:
    """Catalogue -> essais dans le bac -> datasets."""
    from . import datasets_catalogue, essais_catalogue
    try:
        print(f"essais du catalogue : {essais_catalogue.essayer_tout()}")
    except bac_a_sable.BacIndisponible as e:
        print(f"essais du catalogue non lancés : {e}")
    print(f"datasets : {datasets_catalogue.construire()}")


def apprendre_phrases(activer: bool = False) -> None:
    from . import apprendre_demandes, modele_demande
    from . import boucle
    print(f"{len(apprendre_demandes.a_etiqueter())} demande(s) refusée(s) à étiqueter")
    print(f"{len(boucle.a_juger())} réponse(s) approchée(s) à juger (entrainement.boucle)")
    if modele_demande.exemples():
        print(modele_demande.construire(activer))


def tester_compositions() -> None:
    from moteur import domaines
    from . import essais_compositions
    print(f"disciplines : {domaines.classer_catalogue()}")
    print(f"compositions testées : {essais_compositions.un_tour()}")


def _sans_arret(etape, *args):
    """Une étape en échec est dite, jamais fatale : la boucle continue."""
    try:
        return etape(*args)
    except Exception as e:
        print(f"{etape.__name__} : échec ({type(e).__name__}: {e})")


def demarrer_continu(intervalle: int = 3600, activer: bool = False, exercices: bool = True) -> None:
    """Un cycle à la fois ; interruptible entre deux cycles."""
    while True:
        for etape, args in ((observer_services, ()), (observer_reseau, ()), (observer_configuration, ()),
                            (apprendre_var, (activer,)), (apprendre_noyau, ()), (apprendre_gnome, ()),
                            (catalogue_geant.construire, ()),  # avant les modèles ; ne refait que ce qui a changé
                            (apprendre_du_catalogue, ()), (apprendre_phrases, (activer,))):
            _sans_arret(etape, *args)
        r = _sans_arret(un_cycle, None, activer)
        print(juger.texte(r) if r else "rien de nouveau à apprendre : tests")
        _sans_arret(tester_compositions)  # toujours du nouveau à vérifier
        if exercices:
            print("\n".join(_sans_arret(reparer.un_tour, activer) or []) or "réparation : rien de nouveau")
        if not intervalle:
            return
        time.sleep(intervalle)


if __name__ == "__main__":
    # Sans fin par défaut ; --une-fois pour un seul tour.
    pause = int(sys.argv[sys.argv.index("--boucle") + 1]) if "--boucle" in sys.argv else 60
    pause = 0 if "--une-fois" in sys.argv else max(pause, 1)
    demarrer_continu(pause, "--activer" in sys.argv, "--sans-exercices" not in sys.argv)
