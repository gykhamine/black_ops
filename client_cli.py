# client_cli.py
#!/usr/bin/env python3
"""
client_blackops.py — Client Python pour l'API Black Ops.

Usage :
    # En tant que bibliothèque
    from client_blackops import BlackOpsClient
    client = BlackOpsClient(base_url="http://127.0.0.1:8000", jeton="mon-jeton")
    print(client.sante())

    # En tant que CLI
    python3 client_blackops.py sante
    python3 client_blackops.py modeles
    python3 client_blackops.py competences
    python3 client_blackops.py chat "Crée un PDF avec image.png"
    python3 client_blackops.py admin-competences --jeton-admin jeton-admin-de-dev
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

# --------------------------------------------------------------------------- #
# Couche HTTP : requests si disponible, sinon urllib
# --------------------------------------------------------------------------- #

try:
    import requests as _requests
    _HAS_REQUESTS = True
except ImportError:
    _requests = None
    _HAS_REQUESTS = False
    import urllib.request
    import urllib.error


class HTTPError(Exception):
    """Erreur HTTP avec code et corps."""
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status
        self.body = body


def _requete_http(
    methode: str,
    url: str,
    headers: dict | None = None,
    json_body: Any = None,
    timeout: int = 30,
) -> dict:
    """Effectue une requête HTTP et retourne le JSON parsé."""
    headers = headers or {}
    if json_body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
    else:
        data = None

    if _HAS_REQUESTS:
        r = _requests.request(
            methode, url, headers=headers, data=data, timeout=timeout
        )
        try:
            corps = r.json()
        except ValueError:
            corps = {"_brut": r.text}
        if r.status_code >= 400:
            raise HTTPError(r.status_code, json.dumps(corps, ensure_ascii=False))
        return corps

    # Fallback urllib
    req = urllib.request.Request(url, data=data, headers=headers, method=methode)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            texte = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        texte = e.read().decode("utf-8", errors="replace")
        raise HTTPError(e.code, texte) from e
    except urllib.error.URLError as e:
        raise ConnectionError(f"Connexion impossible : {e.reason}") from e

    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        return {"_brut": texte}


# --------------------------------------------------------------------------- #
# Client principal
# --------------------------------------------------------------------------- #

class BlackOpsClient:
    """Client pour l'API Black Ops.

    Exemple :
        >>> client = BlackOpsClient()
        >>> client.sante()
        {'ok': True, 'modeles_charges': [], ...}
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        jeton: str | None = None,
        jeton_admin: str | None = None,
        timeout: int = 30,
    ):
        self.base_url = base_url.rstrip("/")
        self.jeton = jeton
        self.jeton_admin = jeton_admin
        self.timeout = timeout

    def _url(self, chemin: str) -> str:
        return f"{self.base_url}{chemin}"

    def _headers(self, admin: bool = False) -> dict:
        h = {"Accept": "application/json"}
        jeton = self.jeton_admin if admin else self.jeton
        if jeton:
            h["Authorization"] = f"Bearer {jeton}"
        return h

    def _get(self, chemin: str, admin: bool = False) -> dict:
        return _requete_http(
            "GET", self._url(chemin),
            headers=self._headers(admin=admin),
            timeout=self.timeout,
        )

    def _post(self, chemin: str, corps: dict | None = None, admin: bool = False) -> dict:
        return _requete_http(
            "POST", self._url(chemin),
            headers=self._headers(admin=admin),
            json_body=corps or {},
            timeout=self.timeout,
        )

    def _delete(self, chemin: str, admin: bool = False) -> dict:
        return _requete_http(
            "DELETE", self._url(chemin),
            headers=self._headers(admin=admin),
            timeout=self.timeout,
        )

    # ------------------------------------------------------------------ #
    # Façade publique
    # ------------------------------------------------------------------ #

    def sante(self) -> dict:
        """GET /v1/health — État du serveur."""
        return self._get("/v1/health")

    def lister_modeles(self) -> dict:
        """GET /v1/models — Liste des modèles disponibles."""
        return self._get("/v1/models")

    def lister_competences(self) -> dict:
        """GET /v1/competences — Liste des compétences actives."""
        return self._get("/v1/competences")

    def chat(
        self,
        message: str,
        role: str = "user",
        historique: list[dict] | None = None,
    ) -> dict:
        """POST /v1/chat/completions — Envoie un message au modèle.

        Args:
            message: Le message utilisateur.
            role: Rôle du message (défaut: "user").
            historique: Liste optionnelle de messages précédents.
        """
        messages = list(historique or [])
        messages.append({"role": role, "content": message})
        return self._post("/v1/chat/completions", {"messages": messages})

    def chat_brut(self, payload: dict) -> dict:
        """POST /v1/chat/completions — Envoie un payload complet."""
        return self._post("/v1/chat/completions", payload)

    # ------------------------------------------------------------------ #
    # Administration (nécessite jeton_admin)
    # ------------------------------------------------------------------ #

    def admin_lister_competences(self) -> dict:
        """GET /v1/admin/competences"""
        return self._get("/v1/admin/competences", admin=True)

    def admin_installer(self, chemin_gy: str) -> dict:
        """POST /v1/admin/competences/installer"""
        return self._post(
            "/v1/admin/competences/installer",
            {"chemin": chemin_gy},
            admin=True,
        )

    def admin_entrainer(self, slug: str, parametres: dict | None = None) -> dict:
        """POST /v1/admin/competences/<slug>/entrainer"""
        return self._post(
            f"/v1/admin/competences/{slug}/entrainer",
            parametres or {},
            admin=True,
        )

    def admin_affiner(self, slug: str, parametres: dict | None = None) -> dict:
        """POST /v1/admin/competences/<slug>/affiner"""
        return self._post(
            f"/v1/admin/competences/{slug}/affiner",
            parametres or {},
            admin=True,
        )

    def admin_activer(self, slug: str) -> dict:
        """POST /v1/admin/competences/<slug>/activer"""
        return self._post(f"/v1/admin/competences/{slug}/activer", admin=True)

    def admin_retour(self, slug: str) -> dict:
        """POST /v1/admin/competences/<slug>/retour"""
        return self._post(f"/v1/admin/competences/{slug}/retour", admin=True)

    def admin_supprimer(self, slug: str) -> dict:
        """DELETE /v1/admin/competences/<slug>"""
        return self._delete(f"/v1/admin/competences/{slug}", admin=True)

    def admin_entrainement(self, pk: int) -> dict:
        """GET /v1/admin/entrainements/<pk>"""
        return self._get(f"/v1/admin/entrainements/{pk}", admin=True)


# --------------------------------------------------------------------------- #
# Affichage
# --------------------------------------------------------------------------- #

def afficher(obj: Any) -> None:
    """Affiche un objet JSON de façon lisible."""
    print(json.dumps(obj, ensure_ascii=False, indent=2))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cli() -> int:
    parser = argparse.ArgumentParser(
        description="Client CLI pour l'API Black Ops",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples :
  %(prog)s sante
  %(prog)s modeles
  %(prog)s competences
  %(prog)s chat "Crée un PDF avec image.png"
  %(prog)s admin-competences --jeton-admin jeton-admin-de-dev
  %(prog)s admin-entrainer creer_pdf --jeton-admin jeton-admin-de-dev
        """,
    )
    parser.add_argument(
        "commande",
        choices=[
            "sante", "modeles", "competences", "chat",
            "admin-competences", "admin-installer",
            "admin-entrainer", "admin-affiner", "admin-activer",
            "admin-retour", "admin-supprimer", "admin-entrainement",
        ],
        help="Commande à exécuter",
    )
    parser.add_argument("args", nargs="*", help="Arguments de la commande")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="URL de base")
    parser.add_argument("--jeton", default=None, help="Jeton client (Bearer)")
    parser.add_argument("--jeton-admin", default=None, help="Jeton admin")
    parser.add_argument("--slug", help="Slug de la compétence (pour admin-*)")
    parser.add_argument("--pk", type=int, help="ID de l'entraînement (admin-entrainement)")

    args = parser.parse_args()
    client = BlackOpsClient(
        base_url=args.url,
        jeton=args.jeton,
        jeton_admin=args.jeton_admin,
    )

    try:
        cmd = args.commande
        if cmd == "sante":
            resultat = client.sante()
        elif cmd == "modeles":
            resultat = client.lister_modeles()
        elif cmd == "competences":
            resultat = client.lister_competences()
        elif cmd == "chat":
            if not args.args:
                print("ERREUR : message requis pour 'chat'", file=sys.stderr)
                return 2
            message = " ".join(args.args)
            resultat = client.chat(message)
        elif cmd == "admin-competences":
            resultat = client.admin_lister_competences()
        elif cmd == "admin-installer":
            if not args.args:
                print("ERREUR : chemin du .gy requis", file=sys.stderr)
                return 2
            resultat = client.admin_installer(args.args[0])
        elif cmd == "admin-entrainer":
            slug = args.slug or (args.args[0] if args.args else None)
            if not slug:
                print("ERREUR : --slug ou argument requis", file=sys.stderr)
                return 2
            resultat = client.admin_entrainer(slug)
        elif cmd == "admin-affiner":
            slug = args.slug or (args.args[0] if args.args else None)
            if not slug:
                print("ERREUR : --slug ou argument requis", file=sys.stderr)
                return 2
            resultat = client.admin_affiner(slug)
        elif cmd == "admin-activer":
            slug = args.slug or (args.args[0] if args.args else None)
            if not slug:
                print("ERREUR : --slug ou argument requis", file=sys.stderr)
                return 2
            resultat = client.admin_activer(slug)
        elif cmd == "admin-retour":
            slug = args.slug or (args.args[0] if args.args else None)
            if not slug:
                print("ERREUR : --slug ou argument requis", file=sys.stderr)
                return 2
            resultat = client.admin_retour(slug)
        elif cmd == "admin-supprimer":
            slug = args.slug or (args.args[0] if args.args else None)
            if not slug:
                print("ERREUR : --slug ou argument requis", file=sys.stderr)
                return 2
            resultat = client.admin_supprimer(slug)
        elif cmd == "admin-entrainement":
            if args.pk is None:
                print("ERREUR : --pk requis", file=sys.stderr)
                return 2
            resultat = client.admin_entrainement(args.pk)
        else:
            print(f"Commande inconnue : {cmd}", file=sys.stderr)
            return 2

        afficher(resultat)
        return 0

    except HTTPError as e:
        print(f"❌ Erreur HTTP {e.status}", file=sys.stderr)
        try:
            afficher(json.loads(e.body))
        except json.JSONDecodeError:
            print(e.body, file=sys.stderr)
        return 1
    except ConnectionError as e:
        print(f"❌ {e}", file=sys.stderr)
        print("   → Le serveur Django est-il démarré ? (python manage.py runserver)", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"❌ {type(e).__name__}: {e}", file=sys.stderr)
        return 1


# --------------------------------------------------------------------------- #
# Démonstration
# --------------------------------------------------------------------------- #

def demo() -> None:
    """Exécute une démonstration complète de l'API."""
    print("=" * 60)
    print("  DÉMONSTRATION — Client Black Ops")
    print("=" * 60)

    client = BlackOpsClient()

    print("\n🔍 1. Santé du serveur")
    afficher(client.sante())

    print("\n📦 2. Modèles disponibles")
    afficher(client.lister_modeles())

    print("\n🧠 3. Compétences actives")
    afficher(client.lister_competences())

    print("\n💬 4. Envoi d'un message (réponse factice pour l'instant)")
    try:
        reponse = client.chat("Crée un PDF avec image.png")
        afficher(reponse)
    except HTTPError as e:
        print(f"   ⚠️  Réponse HTTP {e.status} (authentification non implémentée)")
        print(f"   → C'est normal : la vue chat_completions est encore un TODO")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        demo()
    else:
        sys.exit(cli())