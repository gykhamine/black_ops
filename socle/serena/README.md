# Datasets Serena

Régénérer : python3 -m entrainement.datasets_blocs /chemin/gscode
Vérifier  : python3 blackops.py verifier

- projets/     : un fichier par type de projet ; chaque exemple est le bloc suivant à écrire.
- interfaces/  : les mêmes blocs rangés par type de bloc, avec le rôle réel du Gestionnaire de Prompts.
- canaux/      : un fichier par canal ; prompts de Serena, réponses relues par ses nettoyeurs.
- contrats/    : manifestes et fichiers des plugins et extensions, méthodes de ExtensionAPI.
- eval/        : cas mis de côté (séparation par fichier source).

Hors périmètre (texte libre, Black Ops ne parle pas) : explain, log_analysis, business_process, chat, traduction.
Manques : aucun exemple c_block, cpp_optimize ni django_form ; template seulement en eval ;
très peu de javascript, css, shell et terminal_gen.
La plupart des demandes sont construites sur le nom du bloc, faute de docstring.
