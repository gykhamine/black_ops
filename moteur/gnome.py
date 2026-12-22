"""Piloter GNOME en Python. Chaque changement rend l'ancienne valeur, pour revenir en arrière.

    python3 -m moteur.gnome lire SCHEMA CLE
    python3 -m moteur.gnome regler SCHEMA CLE VALEUR         valeur au format GVariant : true, 'prefer-dark', 1.25
    python3 -m moteur.gnome activer UUID | desactiver UUID
    python3 -m moteur.gnome creer_extension UUID NOM
    python3 -m moteur.gnome lancer APPLICATION.desktop
    python3 -m moteur.gnome appeler NOM CHEMIN INTERFACE METHODE [ARGUMENTS_GVARIANT]

En root, la commande est relancée dans la session de l'utilisateur connecté.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from collecte import gnome as collecte

UUID = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+$")


def _cle(schema: str, cle: str):
    from gi.repository import Gio
    s = Gio.SettingsSchemaSource.get_default().lookup(schema, True)
    if not s or not s.has_key(cle) or not s.get_path():
        raise ValueError(f"réglage inconnu : {schema} {cle}")
    return Gio.Settings.new(schema), s.get_key(cle)


def lire(schema: str, cle: str) -> str:
    return _cle(schema, cle)[0].get_value(cle).print_(True)


def regler(schema: str, cle: str, valeur: str) -> str:
    """Retourne l'ancienne valeur. Une valeur hors limites est refusée."""
    from gi.repository import Gio, GLib
    reglage, k = _cle(schema, cle)
    v = GLib.Variant.parse(k.get_value_type(), valeur, None, None)
    if not k.range_check(v):
        raise ValueError(f"valeur refusée : {valeur}")
    ancienne = reglage.get_value(cle).print_(True)
    if not reglage.set_value(cle, v):
        raise ValueError("réglage verrouillé")
    Gio.Settings.sync()
    return ancienne


def appeler(nom: str, chemin: str, interface: str, methode: str, arguments: str | None = None):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    args = GLib.Variant.parse(None, arguments, None, None) if arguments else None
    return bus.call_sync(nom, chemin, interface, methode, args, None, Gio.DBusCallFlags.NONE, 25000, None).unpack()


def extension(uuid: str, activer: bool) -> bool:
    if not UUID.match(uuid):
        raise ValueError("uuid invalide")
    return appeler("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell.Extensions",
                   "EnableExtension" if activer else "DisableExtension", f"('{uuid}',)")[0]


def creer_extension(uuid: str, nom: str, version: str = "50") -> Path:
    """Squelette d'extension (GNOME l'exige en JavaScript), écrit par Python. N'écrase rien.

    Sous Wayland, GNOME Shell ne la voit qu'après une reconnexion.
    """
    if not UUID.match(uuid):
        raise ValueError("uuid invalide")
    dossier = Path.home() / ".local" / "share" / "gnome-shell" / "extensions" / uuid
    dossier.mkdir(parents=True, exist_ok=False)
    (dossier / "metadata.json").write_text(json.dumps(
        {"uuid": uuid, "name": nom, "description": nom, "shell-version": [version]}, ensure_ascii=False),
        encoding="utf-8")
    (dossier / "extension.js").write_text(
        "import St from 'gi://St';\n"
        "import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';\n"
        "import * as Main from 'resource:///org/gnome/shell/ui/main.js';\n"
        "import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';\n\n"
        "export default class extends Extension {\n"
        "    enable() {\n"
        f"        this._bouton = new PanelMenu.Button(0.0, {json.dumps(nom)});\n"
        "        this._bouton.add_child(new St.Icon({icon_name: 'system-run-symbolic', style_class: 'system-status-icon'}));\n"
        "        Main.panel.addToStatusArea(this.uuid, this._bouton);\n"
        "    }\n\n"
        "    disable() {\n"
        "        this._bouton?.destroy();\n"
        "        this._bouton = null;\n"
        "    }\n"
        "}\n", encoding="utf-8")
    return dossier


def lancer(application: str) -> None:
    from gi.repository import Gio
    info = next((a for a in Gio.AppInfo.get_all() if a.get_id() == application), None)
    if not info:
        raise ValueError(f"application inconnue : {application}")
    info.launch([], None)


def main(argv: list[str]) -> int:
    if os.geteuid() == 0:
        return subprocess.run([sys.executable, "-m", "moteur.gnome", *argv], cwd=collecte.RACINE,
                              timeout=120, **collecte.session()).returncode
    match argv:
        case ["lire", s, c]:
            print(lire(s, c))
        case ["regler", s, c, v]:
            print("ancienne valeur :", regler(s, c, v))
        case ["activer" | "desactiver" as verbe, uuid]:
            return 0 if extension(uuid, verbe == "activer") else 1
        case ["creer_extension", uuid, nom]:
            print(creer_extension(uuid, nom))
        case ["lancer", app]:
            lancer(app)
        case ["appeler", *args] if len(args) in (4, 5):
            print(appeler(*args))
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, FileExistsError, collecte.PasDeSession) as e:
        sys.exit(str(e))
