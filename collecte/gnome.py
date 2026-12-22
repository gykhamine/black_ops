"""Introspection de l'environnement GNOME (lecture seule) : réglages, API GTK, extensions, D-Bus, applications.

    python3 -m collecte.gnome

Lancé en root, il relève depuis la session de l'utilisateur connecté : le bus de session refuse root.
"""
from __future__ import annotations

import json
import os
import pwd
import subprocess
import sys
from pathlib import Path

from moteur.masquage import masquer_secrets

from . import base

RACINE = Path(__file__).resolve().parent.parent
API = (("Gtk", "4.0"), ("Adw", "1"), ("Gdk", "4.0"), ("Gio", "2.0"))


class PasDeSession(RuntimeError):
    pass


def session(uid: int | None = None) -> dict:
    """Arguments de subprocess pour agir dans la session graphique."""
    if os.geteuid() != 0:
        return {}
    if uid is None:
        uid = next((int(d.name) for d in sorted(Path("/run/user").glob("[0-9]*"))
                    if int(d.name) >= 1000 and (d / "bus").exists()), None)
    if uid is None:
        raise PasDeSession("aucune session graphique ouverte")
    u = pwd.getpwuid(uid)
    env = {**os.environ, "HOME": u.pw_dir, "USER": u.pw_name, "XDG_RUNTIME_DIR": f"/run/user/{uid}",
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}
    return {"user": uid, "group": u.pw_gid, "extra_groups": os.getgrouplist(u.pw_name, u.pw_gid), "env": env}


def reglages():
    from gi.repository import Gio
    source = Gio.SettingsSchemaSource.get_default()
    if not source:
        return
    for nom in source.list_schemas(True)[0]:
        schema = source.lookup(nom, True)
        reglage = Gio.Settings.new(nom)
        for cle in schema.list_keys():
            k = schema.get_key(cle)
            genre, borne = k.get_range().unpack()
            detail = {"type": k.get_value_type().dup_string(), "genre": genre,
                      "choix": list(borne) if genre == "enum" else None,
                      "valeur": masquer_secrets(reglage.get_value(cle).print_(True))[:200]}
            yield "reglage", nom, cle, json.dumps(detail), k.get_summary() or "", k.get_description() or ""


def api(espaces=API):
    import importlib

    import gi
    from gi.repository import GObject
    for espace, version in espaces:
        try:
            gi.require_version(espace, version)
            module = importlib.import_module(f"gi.repository.{espace}")
        except (ValueError, ImportError):
            continue
        for nom in dir(module):
            try:
                cls = getattr(module, nom)
                if not (isinstance(cls, type) and hasattr(cls, "__gtype__")):
                    continue
                cible = f"{espace}.{nom}"
                herite = set().union(*(dir(b) for b in cls.__bases__))
                for m in sorted(set(dir(cls)) - herite):
                    if not m.startswith("_") and callable(getattr(cls, m, None)):
                        doc = (getattr(getattr(cls, m), "__doc__", "") or "")[:300]
                        yield "methode", cible, m, doc, "", ""
                for p in GObject.list_properties(cls):
                    if p.owner_type == cls.__gtype__:
                        yield "propriete", cible, p.name, p.value_type.name, p.nick or "", p.blurb or ""
                for s in GObject.signal_list_names(cls):
                    yield "signal", cible, s, "", "", ""
            except (TypeError, AttributeError, RuntimeError, NotImplementedError):
                continue


def _appel(bus, nom, chemin, interface, methode, args=None):
    from gi.repository import Gio
    return bus.call_sync(nom, chemin, interface, methode, args, None, Gio.DBusCallFlags.NO_AUTO_START,
                         2000, None).unpack()


def bus_session():
    """Extensions, puis méthodes exposées par les services GNOME."""
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        noms = _appel(bus, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")[0]
    except GLib.Error:
        return
    if "org.gnome.Shell" in noms:
        try:
            liste = _appel(bus, "org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell.Extensions",
                           "ListExtensions")[0]
            for uuid, e in liste.items():
                yield ("extension", uuid, str(e.get("name", uuid)), json.dumps({"etat": e.get("state")}),
                       str(e.get("name", "")), str(e.get("description", "")))
        except GLib.Error:
            pass
    for nom in sorted(n for n in noms if n.startswith(("org.gnome.", "org.freedesktop.", "org.gtk."))):
        a_voir = ["/" + nom.replace(".", "/").replace("-", "_")]
        for chemin in a_voir:  # la liste grandit avec les objets enfants
            if len(a_voir) > 200:
                break
            try:
                xml = _appel(bus, nom, chemin, "org.freedesktop.DBus.Introspectable", "Introspect")[0]
                noeud = Gio.DBusNodeInfo.new_for_xml(xml)
            except GLib.Error:
                continue
            a_voir += [f"{chemin}/{n.path}" for n in noeud.nodes if n.path]
            for i in noeud.interfaces:
                if not i.name.startswith("org.freedesktop.DBus."):
                    for m in i.methods:
                        signature = "".join(a.signature for a in m.in_args)
                        yield "dbus", f"{nom} {chemin} {i.name}", m.name, signature, "", ""


def applications():
    from gi.repository import Gio
    for a in Gio.AppInfo.get_all():
        if a.get_id():
            yield "application", a.get_id(), a.get_name(), "", a.get_name(), a.get_description() or ""


def tout():
    for source in (reglages, api, bus_session, applications):
        yield from source()


def relever(db) -> int:
    r = subprocess.run([sys.executable, "-m", "collecte.gnome", "--json"], cwd=RACINE, capture_output=True,
                       text=True, timeout=600, **session())
    if r.returncode:
        raise PasDeSession((r.stderr.strip().splitlines() or ["introspection impossible"])[-1])
    lignes = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("[")]
    db.execute("DELETE FROM element_gnome")
    db.executemany("INSERT OR REPLACE INTO element_gnome VALUES (?,?,?,?,?,?)", lignes)
    db.commit()
    return len(lignes)


def resume(db) -> str:
    comptes = db.execute("SELECT genre, count(*) FROM element_gnome GROUP BY genre ORDER BY genre").fetchall()
    return "GNOME : " + (", ".join(f"{n} {g}" for g, n in comptes) or "rien")


if __name__ == "__main__":
    if "--json" in sys.argv:
        for ligne in tout():
            print(json.dumps(ligne, ensure_ascii=False))
    else:
        db = base.ouvrir()
        relever(db)
        print(resume(db))
