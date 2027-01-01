"""Chaîne complète (section 8) ; la langue naturelle passe par moteur/systeme.py."""
from __future__ import annotations

import ast
import json
from pathlib import Path

from competences.creer_pdf.gabarits import gabarit_creer_pdf
from securite.audit_code import auditer_blanc
from .assembleur import assembler
from .filtre import filtrer
from .routeur import charger_cles, router
from .verificateur import verifier_syntaxe

RACINE = Path(__file__).resolve().parent.parent
GABARITS = {"creer_pdf": gabarit_creer_pdf}
PARAMS = ("titre", "images", "sortie")


class Refus(Exception):
    """Demande refusée ; le message est un code d'erreur court."""


def lire_arguments(demande: str) -> dict:
    """Lit un appel creer_pdf(...) ou un objet JSON, sans rien exécuter."""
    demande = (demande or "").strip()
    try:
        try:
            args = json.loads(demande)
        except json.JSONDecodeError:
            appel = ast.parse(demande, mode="eval").body
            if isinstance(appel, ast.Name):  # un mot seul (ex. en chinois) : langue naturelle
                raise Refus("modele_indisponible")
            if not (isinstance(appel, ast.Call) and getattr(appel.func, "id", "") == "creer_pdf"):
                raise Refus("demande_non_reconnue")
            if len(appel.args) > len(PARAMS):
                raise Refus("parametres_invalides")
            args = {n: ast.literal_eval(v) for n, v in zip(PARAMS, appel.args)}
            for k in appel.keywords:
                if k.arg in args:
                    raise Refus("parametres_invalides")
                args[k.arg] = ast.literal_eval(k.value)
    except SyntaxError:
        # La langue naturelle demande le micro-modèle, pas encore entraîné.
        raise Refus("modele_indisponible") from None
    except ValueError:
        raise Refus("parametres_invalides") from None
    if not (
        isinstance(args, dict)
        and set(args) == set(PARAMS)
        and isinstance(args["titre"], str)
        and isinstance(args["sortie"], str)
        and isinstance(args["images"], list)
        and all(isinstance(i, str) for i in args["images"])
    ):
        raise Refus("parametres_invalides")
    return args


def _naturel(demande: str, client: str) -> str:
    """Langue naturelle : seulement si un modèle de demande a été activé."""
    from .systeme import Refus as RefusSysteme, traiter_naturel
    try:
        return traiter_naturel(demande, client)
    except RefusSysteme as e:
        raise Refus(str(e)) from None


def traiter(demande: str, cle: str = "serena.creer_pdf") -> str:
    """Retourne le code Python vérifié (il n'est pas exécuté ici)."""
    try:
        route = router(cle, charger_cles(RACINE / "cles" / "prompts.json"))
    except LookupError:
        raise Refus("cle_inconnue") from None
    competence = route["competence"]
    fiche = json.loads((RACINE / "competences" / competence / "competence.json").read_text(encoding="utf-8"))
    exclusions = json.loads((RACINE / "cles" / "exclusions.json").read_text(encoding="utf-8"))

    try:
        args = lire_arguments(demande)
    except Refus as e:
        if str(e) != "modele_indisponible":
            raise
        return _naturel(demande, route["client"])
    plan = {"args": args, "actions": [{"id": a} for a in fiche["actions"]]}
    plan = filtrer(plan, set(exclusions.get(route["client"], [])))
    if len(plan["actions"]) != len(fiche["actions"]):
        raise Refus("action_interdite")

    code = assembler(plan, GABARITS[competence])
    code += "\n" + competence + "(" + ", ".join(f"{n}={args[n]!r}" for n in PARAMS) + ")\n"

    if verifier_syntaxe(code) or auditer_blanc(code, set(fiche["modules_permis"])):
        raise Refus("code_rejete")
    return code
