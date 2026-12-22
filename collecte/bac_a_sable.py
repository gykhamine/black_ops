"""Lancer un essai isolé (README_PLAN.md, section 4 et étape 2).

Deux isolations : bwrap (celle du plan) ou, s'il est absent, unshare + chroot.
Sans aucune des deux, rien n'est exécuté.

    python3 -m collecte.bac_a_sable shutil [os ...]
"""
from __future__ import annotations

import functools
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CODE = Path(__file__).resolve().parent
MARQUE = "@@RESULTAT@@"


class BacIndisponible(RuntimeError):
    pass


def _commande_bwrap(code: Path, script: str) -> list[str]:
    python = os.path.realpath("/usr/bin/python3")
    cmd = ["bwrap", "--ro-bind", "/usr", "/usr"]
    for lien in ("bin", "sbin", "lib", "lib64"):
        cmd += ["--symlink", f"usr/{lien}", f"/{lien}"]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/travail",
            "--ro-bind", str(code), "/code", "--remount-ro", "/", "--chdir", "/travail",
            "--clearenv", "--setenv", "PATH", "/usr/bin", "--setenv", "LANG", "C.UTF-8",
            "--unshare-all", "--cap-drop", "ALL", "--die-with-parent", "--new-session",
            python, "-I", f"/code/{script}"]
    return cmd


def _commande_unshare(code: Path, script: str, racine: str) -> list[str]:
    return ["unshare", "--user", "--map-root-user", "--mount", "--net", "--pid", "--ipc", "--uts",
            "--fork", "--kill-child", "sh", str(CODE / "bac_unshare.sh"), racine, str(code), script]


@functools.lru_cache(maxsize=None)
def _scope() -> tuple[str, ...]:
    """Limites systemd si une session utilisateur est là (sinon rlimits de executer.py)."""
    base = ["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=500M", "-p", "TasksMax=64", "--"]
    try:
        ok = subprocess.run(base + ["true"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    return tuple(base) if ok else ()


def _executer(isolation: str, entree: str, delai: float, code: Path, script: str):
    with tempfile.TemporaryDirectory(prefix="bac-") as racine:
        if isolation == "bwrap":
            cmd = _commande_bwrap(code, script)
        else:
            cmd = _commande_unshare(code, script, racine)
        p = subprocess.Popen([*_scope(), *cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
        try:
            sortie, erreur = p.communicate(entree, timeout=delai)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
            raise
        return p.returncode, sortie, erreur


@functools.lru_cache(maxsize=None)
def isolation() -> str:
    """Première isolation qui fonctionne vraiment sur cette machine."""
    with tempfile.TemporaryDirectory(prefix="sonde-") as d:
        Path(d, "sonde.py").write_text("print('ok')\n", encoding="utf-8")
        for nom, outil in (("bwrap", "bwrap"), ("unshare", "unshare")):
            if shutil.which(outil) is None:
                continue
            try:
                code, sortie, _ = _executer(nom, "", 20, Path(d), "sonde.py")
            except subprocess.TimeoutExpired:
                continue
            if code == 0 and sortie.strip() == "ok":
                return nom
    raise BacIndisponible("ni bwrap ni unshare ne fonctionnent : aucun essai n'est lancé")


def lancer(entree: str, delai: float = 30, code: Path = CODE, script: str = "executer.py"):
    """Retourne (code_retour, stdout, stderr) ; lève subprocess.TimeoutExpired."""
    return _executer(isolation(), entree, delai, Path(code), script)


def essayer(essai: dict, delai: float = 30) -> dict:
    """Un essai, un bac neuf. Le résultat est le JSON écrit par executer.py."""
    try:
        code, sortie, erreur = lancer(json.dumps(essai), delai)
    except subprocess.TimeoutExpired:
        return {"delai_depasse": True}
    if MARQUE not in sortie:
        return {"echec_bac": f"code {code} : {erreur[-500:]}"}
    return json.loads(sortie.rsplit(MARQUE, 1)[1])


def main(modules: list[str]) -> int:
    from collections import Counter
    from . import base, contexte, etiqueter, scenarios, statique
    from moteur.masquage import masquer_secrets

    print(f"isolation : {isolation()}")
    db = base.ouvrir()
    contexte_id = contexte.relever(db)
    env = base.env_hash()
    for module in modules:
        statique.remplir(db, module)
        essais = scenarios.pour_module(module)
        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
            resultats = list(pool.map(essayer, essais))
        compte = Counter()
        for essai, r in zip(essais, resultats):
            if "echec_bac" in r:
                raise BacIndisponible(r["echec_bac"])
            issue = etiqueter.issue(r)
            compte[issue] += 1
            cle = (essai["action_id"], essai["scenario"], env)
            db.execute("DELETE FROM journal WHERE essai_id IN (SELECT id FROM essai "
                       "WHERE action_id=? AND scenario=? AND env_hash=?)", cle)
            db.execute("DELETE FROM essai WHERE action_id=? AND scenario=? AND env_hash=?", cle)
            message = masquer_secrets(r.get("stderr") or r.get("message") or "")
            essai_id = base.inserer(db, "essai", {
                "action_id": essai["action_id"], "contexte_id": contexte_id, "scenario": essai["scenario"],
                "args_json": json.dumps(essai["args"], ensure_ascii=False, sort_keys=True),
                **{k: r.get(k) for k in (
                    "nb_requis_manquants", "nb_args_inconnus", "source_existe", "source_type", "dest_existe",
                    "parent_ecrivable", "disque_libre_octets", "code_retour", "exception", "delta_etat", "duree_ms")},
                "stderr": message, "issue": issue, "env_hash": env})
            if message:
                base.inserer(db, "journal", {"essai_id": essai_id, "source": "essai", "message": message,
                                             "gabarit": etiqueter.gabarit(message)})
        db.commit()
        total = sum(compte.values())
        part = compte["autre"] / total if total else 0
        print(f"{module} : {total} essais, {dict(compte)}, autre = {part:.1%}")
    return 0


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("usage : python3 -m collecte.bac_a_sable MODULE [...]  (ou « commandes »)")
    sys.exit(main(sys.argv[1:]))
