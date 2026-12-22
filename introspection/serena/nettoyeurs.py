"""Nettoyeurs copiés tels quels de Serena (ai_engine). Généré : ne pas modifier à la main."""
import re
from pathlib import Path


def t(cle):
    return "ERREUR_FORMAT:" + cle


def tf(cle, *a):
    return ""


class Moteur:
    def _clean_code_output(self, text, block_type):
        """
        Extrait STRICTEMENT le code entre les backticks.
        Si pas de backticks -> Réponse non admise.
        """
        if not text: return ""
        
        # Recherche du bloc ```lang ... ```
        match = re.search(r'```[a-zA-Z]*\s*([\s\S]*?)\s*```', text)
        
        if match:
            return match.group(1).strip()
        
        # Si on arrive ici, c'est qu'il n'y a pas de backticks
        return t("ui3.fmt") + " : " + t("ui3.fmt_1")

    def _dedupe_consecutive_lines(self, text: str) -> str:
        """Retire les lignes consécutives strictement identiques (répétition
        d'une même commande à l'intérieur d'un seul bloc ```)."""
        lines = text.split("\n")
        out = []
        for ln in lines:
            if out and ln.strip() and ln.strip() == out[-1].strip():
                continue
            out.append(ln)
        return "\n".join(out)

    def _dedupe_consecutive(self, items: list) -> list:
        """Retire les éléments consécutifs strictement identiques d'une liste
        (répétition d'un même bloc ``` entier plusieurs fois d'affilée)."""
        out = []
        for it in items:
            if out and it.strip() == out[-1].strip():
                continue
            out.append(it)
        return out

    def _extract_shell_commands(self, text: str) -> str:
        """
        Dédiée au mode `terminal_gen` (Générateur de commandes) : contrairement
        à _clean_code_output (volontairement limitée au PREMIER bloc, pour ne
        jamais fusionner du code incompatible lors de l'édition d'un bloc),
        ici on veut au contraire récupérer TOUTES les commandes que l'IA a pu
        proposer, même quand elles sont séparées par des paragraphes
        d'explication — un modèle local suit rarement à la lettre la consigne
        "pas d'explication".

        Stratégie :
          1. On récupère tous les blocs ``` (peu importe l'étiquette de
             langage, sauf si elle indique clairement un langage non-shell
             comme python/json/javascript — auquel cas on l'ignore).
          2. On les concatène dans l'ordre, une commande par ligne : c'est le
             format que _on_execute sait déjà découper en étapes (\\n, &&, ;).
          3. Si aucun bloc ``` n'est trouvé, on tente les commandes en ligne
             entourées de backticks simples (`cmd`). On reste volontairement
             prudent : pas de devinette sur du texte libre non délimité, pour
             ne jamais risquer d'exécuter un bout de phrase.
        """
        if not text:
            return ""

        non_shell_langs = {"python", "py", "json", "javascript", "js", "html",
                            "css", "yaml", "yml", "sql", "xml", "c", "cpp", "c++"}

        commands = []
        for m in re.finditer(r'```([a-zA-Z0-9+]*)\s*\n?([\s\S]*?)```', text):
            lang = m.group(1).strip().lower()
            if lang in non_shell_langs:
                continue
            block = m.group(2).strip()
            if block:
                # Dédup ligne par ligne À L'INTÉRIEUR du bloc : un modèle
                # local qui boucle répète parfois la MÊME commande, ligne
                # après ligne, sans ligne vide entre elles — ce que
                # _collapse_repetitions (limité aux paragraphes séparés par
                # une ligne vide) ne peut pas détecter. On ne retire que
                # les répétitions consécutives EXACTES, jamais des lignes
                # différentes.
                commands.append(self._dedupe_consecutive_lines(block))

        # Dédup au niveau BLOC : si l'IA répète le bloc ``` entier plusieurs
        # fois d'affilée (même commande proposée 15 fois comme "étape").
        commands = self._dedupe_consecutive(commands)

        if commands:
            return "\n".join(commands)

        # Repli : commandes en ligne entre backticks simples (`cmd`), en
        # évitant de reprendre un mot isolé sans espace (probablement un nom
        # de fichier/variable cité, pas une commande).
        inline = [c.strip() for c in re.findall(r'`([^`\n]+)`', text) if " " in c.strip() or "/" in c.strip()]
        if inline:
            return "\n".join(inline)

        return t("ui3.fmt") + " : " + t("ui3.fmt_2")

    def _clean_cpp_output(self, text: str) -> str:
        """
        Extrait STRICTEMENT du code C/C++ pour le Compilateur : seuls les blocs
        balisés ```c, ```cpp, ```c++, ```cxx, ```cc, ```h, ```hpp ou ``` (sans
        langage précisé) sont acceptés. Un bloc explicitement étiqueté dans un
        autre langage (```python, ```bash, ```json, ```javascript, ...) est
        ignoré, pour que l'Optimiseur ne renvoie jamais autre chose que du
        C/C++ dans l'éditeur.
        """
        if not text:
            return ""

        cpp_tags = {"", "c", "cpp", "c++", "cxx", "cc", "h", "hpp"}
        for match in re.finditer(r'```([a-zA-Z0-9+]*)\s*\n?([\s\S]*?)```', text):
            lang = match.group(1).strip().lower()
            if lang in cpp_tags:
                code = match.group(2).strip()
                if code:
                    return code

        return t("ui3.fmt") + " : " + t("ui3.fmt_3")

    def _collapse_repetitions(self, text: str) -> str:
        """
        Filet de sécurité anti-boucle, appliqué à TOUS les modes (pas un filtre
        de format) : certains modèles locaux, avec une température basse et
        sans pénalité de répétition, se mettent à répéter le même bloc de
        texte mot pour mot jusqu'à épuiser max_tokens. Sans ce filet, tout ce
        contenu dupliqué est affiché tel quel (une bulle géante, ou plusieurs
        blocs identiques bout à bout). On ne touche à AUCUN contenu différent :
        on retire uniquement les répétitions consécutives *exactes*.

        Deux passes, du plus large au plus fin :
          1. Paragraphes séparés par une ligne vide (cas le plus courant).
          2. Repli : motif de N lignes qui se répète au moins 3 fois de suite
             SANS ligne vide entre les répétitions (sinon invisible pour la
             passe 1) — ex: toute la réponse "explication + commande" reprise
             identique plusieurs fois d'affilée.
        """
        if not text:
            return text

        # --- Passe 1 : paragraphes (ligne vide entre eux) ---
        blocks = re.split(r'\n\s*\n', text.strip())
        if len(blocks) >= 3:
            collapsed = [blocks[0]]
            dropped = 0
            for b in blocks[1:]:
                if b.strip() and b.strip() == collapsed[-1].strip():
                    dropped += 1
                    continue
                collapsed.append(b)
            if dropped > 0:
                note = tf("ai_engine/block_engine.py:v:257:23", dropped)
                return "\n\n".join(collapsed).strip() + note

        # --- Passe 2 : motif périodique de lignes, sans ligne vide ---
        lines = text.strip().split("\n")
        n = len(lines)
        best_k, best_repeats, best_dropped_lines = 0, 0, 0
        max_period = min(25, n // 3)  # motifs de 1 à 25 lignes
        for k in range(1, max_period + 1):
            period = lines[:k]
            if not any(l.strip() for l in period):
                continue  # motif vide (que des lignes blanches), ignorer
            repeats = 1
            pos = k
            while pos + k <= n and lines[pos:pos + k] == period:
                repeats += 1
                pos += k
            if repeats >= 3:
                dropped_lines = (repeats - 1) * k
                if dropped_lines > best_dropped_lines:
                    best_k, best_repeats, best_dropped_lines = k, repeats, dropped_lines

        if best_repeats >= 3:
            k = best_k
            period = lines[:k]
            remainder = lines[best_repeats * k:]
            dropped = best_repeats - 1
            note = tf("ai_engine/block_engine.py:v:284:19", dropped)
            return "\n".join(period + remainder).strip() + note

        return text

    def _strip_code_fences(self, text: str) -> str:
        """
        Retire uniquement les balises de bloc markdown (```json, ```, etc.)
        en gardant tout le contenu à l'intérieur intact. Utilisé pour les
        modes texte libre (log_analysis / business_process) où le rôle
        choisi peut demander du JSON : on ne veut plus voir les balises
        ```json ... ``` dans la bulle de chat, seulement le dictionnaire.
        Si le texte contient d'autres passages hors bloc, ils sont conservés
        tels quels — on ne supprime que les lignes de balise elles-mêmes.
        """
        if not text:
            return text
        # Ligne d'ouverture ```json / ```python / ``` seule sur sa ligne
        text = re.sub(r'^\s*```[a-zA-Z]*\s*\n', '', text)
        text = re.sub(r'\n\s*```\s*$', '', text)
        # Au cas où des balises resteraient ailleurs (plusieurs blocs) :
        text = re.sub(r'```[a-zA-Z]*\n?', '', text)
        return text.strip()


class Projet:
    _VALID_EXTENSIONS = {
        '.py', '.html', '.js', '.jsx', '.ts', '.tsx', '.css', '.scss',
        '.sh', '.bash', '.c', '.cpp', '.h', '.hpp', '.json', '.yaml',
        '.yml', '.txt', '.md', '.env', '.cfg', '.ini', '.sql',
        'Makefile', 'Dockerfile', '.gitignore', '.htaccess',
    }

    _FILENAME_PATTERNS = [
        re.compile(r'^#{1,3}\s+([^\s`*\n][^\n]*)$', re.MULTILINE),
        re.compile(
            r'^\*{1,2}([^*\n]+\.(?:py|html|js|jsx|ts|tsx|css|scss|sh|bash|c|cpp|h|hpp|json|yaml|yml|txt|md|env|cfg|ini|sql))\*{1,2}',
            re.MULTILINE | re.IGNORECASE,
        ),
        re.compile(
            r'^`([^`\n]+\.(?:py|html|js|jsx|ts|tsx|css|scss|sh|bash|c|cpp|h|hpp|json|yaml|yml|txt|md|env|cfg|ini|sql))`',
            re.MULTILINE | re.IGNORECASE,
        ),
        re.compile(r'^(?:Fichier|File|fichier|file)\s*:\s*([^\s\n][^\n]*)$', re.MULTILINE | re.IGNORECASE),
    ]

    def _parse_project_response(self, text: str) -> list:
        """
        Extrait tous les blocs de code de la réponse IA.
        - Les paths sont OPTIONNELS : si un en-tête de fichier précède un bloc,
          il est utilisé comme nom. Sinon, un nom est généré automatiquement
          depuis le langage du bloc (ex: fichier_1.py, fichier_2.js).
        - Tous les blocs ``` sont récupérés, avec ou sans en-tête.
        """
        results = []

        # Étape 1 : collecter tous les en-têtes de fichiers avec leur position
        header_map = {}  # pos_fin_header -> fname
        for pat in self._FILENAME_PATTERNS:
            for m in pat.finditer(text):
                raw_name = m.group(1).strip().strip('`*').strip()
                suffix = Path(raw_name).suffix.lower() or Path(raw_name).name
                if suffix not in self._VALID_EXTENSIONS and Path(raw_name).name not in self._VALID_EXTENSIONS:
                    continue
                if len(raw_name) > 200 or '\n' in raw_name:
                    continue
                header_map[m.end()] = (m.start(), raw_name)

        # Étape 2 : collecter tous les blocs de code ```lang\n...```
        lang_to_ext = {
            "python": ".py", "py": ".py",
            "javascript": ".js", "js": ".js",
            "typescript": ".ts", "ts": ".ts",
            "html": ".html", "css": ".css",
            "bash": ".sh", "sh": ".sh",
            "sql": ".sql", "json": ".json",
            "yaml": ".yaml", "yml": ".yaml",
            "c": ".c", "cpp": ".cpp", "rust": ".rs",
            "go": ".go", "java": ".java", "php": ".php",
            "ruby": ".rb", "lua": ".lua", "swift": ".swift",
        }
        lang_counters = {}

        for m in re.finditer(r'```([a-zA-Z0-9+\-]*)[ \t]*\n([\s\S]*?)```', text):
            lang = m.group(1).strip().lower()
            code = m.group(2).strip()
            if not code:
                continue

            block_start = m.start()

            # Chercher si un en-tête précède ce bloc (dans les 300 chars avant)
            fname = None
            best_dist = 300
            for hend, (hstart, hname) in header_map.items():
                if hend <= block_start:
                    dist = block_start - hend
                    if dist < best_dist:
                        best_dist = dist
                        fname = hname

            if fname is None:
                # Générer un nom automatique depuis le langage
                ext = lang_to_ext.get(lang, ".txt" if not lang else f".{lang}")
                lang_counters[ext] = lang_counters.get(ext, 0) + 1
                n = lang_counters[ext]
                fname = f"fichier_{n}{ext}"

            results.append({"path": fname.lstrip('/'), "code": code})

        return results
