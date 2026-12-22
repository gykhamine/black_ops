"""Binaires x86 et bibliothèques .so, lus avec objdump (analyse statique, rien du binaire lu n'est lancé).

    python3 -m entrainement.datasets_binaires [--tout]     # --tout : toutes les commandes de /usr/bin

motifs      : des fonctions C sont compilées puis désassemblées (motif à reconnaître, et assembleur -> C).
commandes   : commande -> fonctions importées -> actions possibles, bibliothèques demandées et présentes.
bibliotheques : nom, dépendances, fonctions exportées, disponibilité.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SORTIE = Path(__file__).resolve().parents[1] / "socle" / "binaires"
DOSSIERS_LIB = ("/usr/lib64", "/lib64", "/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu")
ACTIONS = {
    "lit": {"read", "fread", "getline", "__getdelim", "fgets_unlocked", "fread_unlocked"},
    "ecrit": {"write", "fwrite", "fwrite_unlocked", "fputs_unlocked"},
    "supprime": {"unlink", "unlinkat", "rmdir", "remove"},
    "renomme": {"rename", "renameat", "renameat2"},
    "cree_dossier": {"mkdir", "mkdirat"},
    "droits": {"chmod", "fchmod", "fchmodat", "chown", "fchown", "fchownat", "lchown"},
    "liste": {"readdir", "readdir64"},
    "reseau": {"socket", "connect", "bind", "listen", "getaddrinfo"},
    "processus": {"fork", "execv", "execve", "execvp", "posix_spawn", "kill"},
}
COMMANDES = ("cat", "cp", "mv", "rm", "mkdir", "rmdir", "ls", "chmod", "chown", "head", "tail", "wc", "sort",
             "grep", "find", "tar", "gzip", "sed", "env", "kill", "touch", "du", "df", "ps")
BIBLIOTHEQUES = ("libc.so.6", "libm.so.6", "libz.so.1", "libcrypto.so.3", "libssl.so.3", "libsqlite3.so.0",
                 "libpcre2-8.so.0", "liblzma.so.5", "libexpat.so.1", "libffi.so.8", "libusb-1.0.so.0",
                 "libbluetooth.so.3", "libgtk-4.so.1")

# motif : variantes de f ; {t} = type entier, {k} = constante
MOTIFS = {
    "boucle": "{t} f({t} n){{ {t} s=0; for({t} i=0;i<n;i++) s+=i*{k}; return s; }}",
    "condition": "{t} f({t} a,{t} b){{ if(a>b) return a-b+{k}; if(a==b) return {k}; return b*a; }}",
    "aiguillage": "{t} g({t}); {t} f({t} x){{ switch(x){{case 0:return g({k});case 1:return g(x+7);case 2:return g(x*9)+1;"
                  "case 3:return 11;case 4:return g(2)-x;case 5:return g(x-{k});case 6:return 3*x;default:return 0;}} }}",
    "recursion": "{t} f({t} n){{ if(n<2) return n; return f(n-1)+f(n-2)+{k}; }}",
    "appel": "{t} g({t}); {t} h({t}); {t} f({t} a){{ {t} x=g(a+{k}); return h(x)+x; }}",
    "chaine": "{t} f(const char*s){{ {t} n=0; while(*s){{ if(*s=='a') n+={k}; s++; }} return n; }}",
    "tableau": "void f({t}*d,const {t}*s,{t} n){{ for({t} i=0;i<n;i++) d[i]=s[i]+{k}; }}",
    "bits": "{t} f(unsigned {t} x){{ {t} n=0; while(x){{ n+=x&1; x>>=1; }} return n*{k}; }}",
}
# formes écrites autrement, jamais utilisées à l'entraînement
INEDITS = {
    "boucle": "int f(int n){ int p=1; while(n>1){ p*=n; n--; } return p; }",
    "condition": "int f(int x){ return x<0 ? -x : x>100 ? 100 : x; }",
    "aiguillage": "int g(int); int f(int c){ switch(c){case 10:return g(1);case 11:return g(4);case 12:return 9;"
                  "case 13:return g(c);case 14:return g(c+c);case 15:return 2;default:return -1;} }",
    "recursion": "int f(int a,int b){ if(!b) return a; return f(b,a%b)+1; }",
    "appel": "void g(int); int h(void); int f(void){ g(h()); g(h()); return 0; }",
    "chaine": "int f(const char*s){ const char*p=s; while(*p) p++; return p-s; }",
    "tableau": "int f(const int*t,int n){ int m=t[0]; for(int i=1;i<n;i++) if(t[i]>m) m=t[i]; return m; }",
    "bits": "int f(unsigned x){ int n=0; for(;x;x&=x-1) n++; return n; }",
}


def lancer(*commande: str) -> str:
    return subprocess.run(commande, capture_output=True, text=True, timeout=60, env={"LC_ALL": "C",
                          "PATH": "/usr/bin:/bin"}).stdout


def instructions(texte: str) -> list[str]:
    """Lignes « mnémonique opérandes », sans adresses ni octets."""
    lignes = []
    for l in texte.splitlines():
        if m := re.match(r"\s+[0-9a-f]+:\t(.+)$", l):
            lignes.append(re.sub(r"\s+", " ", m[1].split("#")[0]).strip())
    return lignes


def compiler(source: str, niveau: str) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        c, o = Path(tmp) / "f.c", Path(tmp) / "f.o"
        c.write_text(source)
        subprocess.run(["gcc", niveau, "-fno-asynchronous-unwind-tables", "-fcf-protection=none", "-c", str(c),
                        "-o", str(o)], check=True, capture_output=True)
        return instructions(lancer("objdump", "-d", "--no-show-raw-insn", "-r", str(o)))


def dynamique(chemin: str) -> dict:
    """Dépendances, nom et symboles dynamiques d'un ELF."""
    entete = lancer("objdump", "-p", chemin)
    importes, exportes = set(), set()
    for l in lancer("objdump", "-T", chemin).splitlines():
        champs = l.split()
        if len(champs) >= 5 and re.match(r"[0-9a-f]{8,}$", champs[0]):
            nom = champs[-1]
            if "*UND*" in champs:
                importes.add(nom)
            elif "DF" in champs and ".text" in champs:
                exportes.add(nom)
    soname = re.search(r"SONAME\s+(\S+)", entete)
    return {"soname": soname[1] if soname else None, "besoins": re.findall(r"NEEDED\s+(\S+)", entete),
            "importes": sorted(importes), "exportes": sorted(exportes)}


def trouver(nom: str) -> str | None:
    return next((f"{d}/{nom}" for d in DOSSIERS_LIB if Path(d, nom).exists()), None)


def actions(importes) -> list[str]:
    return sorted(a for a, noms in ACTIONS.items() if noms & set(importes))


def generer(tout: bool = False) -> dict[str, list]:
    lots: dict[str, list] = {}

    def ajouter(nom, source, **champs):
        ex = hashlib.sha256(json.dumps([nom, champs], sort_keys=True).encode()).hexdigest()[:12]
        lots.setdefault(nom, []).append({"ex": ex, "source": source, "verifie": True, **champs})

    for motif, modele in MOTIFS.items():
        for t in ("int", "long", "short"):
            for k in (1, 3, 17):
                for niveau in ("-O0", "-O1", "-O2", "-Os"):
                    code = modele.format(t=t, k=k)
                    ajouter("motifs", f"gcc{niveau}", tache="assembleur", motif=motif, c=code,
                            assembleur=compiler(code, niveau))
        for niveau in ("-O0", "-O1", "-O2", "-Os"):
            ajouter("eval/motifs", f"gcc{niveau}", tache="assembleur", motif=motif, c=INEDITS[motif],
                    assembleur=compiler(INEDITS[motif], niveau))

    noms = sorted(p.name for p in Path("/usr/bin").iterdir()) if tout else COMMANDES
    for nom in noms:
        chemin = Path("/usr/bin", nom)
        if not chemin.is_file() or chemin.open("rb").read(4) != b"\x7fELF":
            continue
        d = dynamique(str(chemin))
        ajouter("commandes", str(chemin), tache="commande_actions", commande=nom, importes=d["importes"],
                actions_possibles=actions(d["importes"]),
                bibliotheques={b: bool(trouver(b)) for b in d["besoins"]})
    for nom in BIBLIOTHEQUES:
        chemin = trouver(nom)
        d = dynamique(chemin) if chemin else {"soname": None, "besoins": [], "exportes": []}
        ajouter("bibliotheques", nom, tache="disponibilite", bibliotheque=nom, disponible=bool(chemin),
                soname=d["soname"], besoins=d["besoins"], nb_exportes=len(d["exportes"]),
                exportes=d["exportes"][:60])
        for f in [s for s in d["exportes"] if re.fullmatch(r"[a-z]\w{3,}", s)][:5]:
            asm = instructions(lancer("objdump", "-d", "--no-show-raw-insn", f"--disassemble={f}", chemin))
            if asm:
                ajouter("fonctions", nom, tache="lire_fonction", bibliotheque=nom, fonction=f, assembleur=asm[:200])
    return lots


def verifier() -> tuple[int, int]:
    total = erreurs = 0
    for f in sorted(SORTIE.rglob("*.jsonl")):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            x = json.loads(ligne)
            if x["tache"] == "commande_actions":
                ok = x["actions_possibles"] == actions(x["importes"])
            elif x["tache"] == "disponibilite":
                ok = x["disponible"] or not x["exportes"]
            else:
                ok = bool(x["assembleur"])
            total += 1
            erreurs += not ok
    return total, erreurs


def main() -> None:
    for nom, lignes in sorted(generer("--tout" in sys.argv).items()):
        chemin = SORTIE / f"{nom}.jsonl"
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes), encoding="utf-8")
        print(f"{nom} : {len(lignes)}")
    print("vérification (total, erreurs) :", verifier())


if __name__ == "__main__":
    main()
