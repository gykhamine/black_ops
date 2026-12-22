"""Demandes en français par action (README_PLAN.md, étape 5).

X et Y marquent les valeurs, dans l'ordre des paramètres requis.
ENTRAINEMENT et EVALUATION ne partagent aucune formulation.
"""

ENTRAINEMENT = {
    "py:shutil.copy": ["copie X vers Y", "copier le fichier X dans Y", "fais une copie de X sous Y",
                       "duplique le fichier X en Y", "je veux une copie de X à Y", "copie-moi X sur Y",
                       "recopie le document X vers Y", "crée un double de X nommé Y"],
    "py:shutil.copytree": ["copie le dossier X vers Y", "copier tout le répertoire X dans Y",
                           "duplique l'arborescence X en Y", "fais une copie du dossier X sous Y",
                           "recopie le répertoire X avec son contenu vers Y", "clone le dossier X en Y"],
    "py:shutil.move": ["déplace X vers Y", "déplacer le fichier X dans Y", "bouge X sur Y", "mets X dans Y",
                       "transfère X vers Y", "range le fichier X dans Y", "envoie X à l'emplacement Y"],
    "py:shutil.rmtree": ["supprime le dossier X", "efface le répertoire X et son contenu",
                         "détruis l'arborescence X", "enlève tout le dossier X", "vire le répertoire X",
                         "supprimer récursivement le dossier X"],
    "py:os.remove": ["supprime le fichier X", "efface le fichier X", "détruis le document X",
                     "enlève le fichier X", "supprimer X, ce fichier ne sert plus", "vire le fichier X"],
    "py:os.mkdir": ["crée le dossier X", "créer un répertoire nommé X", "fais un nouveau dossier X",
                    "ajoute un répertoire X", "il me faut un dossier X", "prépare un dossier vide X"],
    "py:os.listdir": ["liste le dossier X", "affiche le contenu du répertoire X", "que contient X",
                      "montre les fichiers de X", "donne la liste de ce qu'il y a dans X", "qu'y a-t-il dans X"],
    "py:shutil.disk_usage": ["espace disque de X", "combien de place reste sur X", "occupation du disque X",
                             "quel est l'espace libre sur X", "donne l'usage du disque pour X",
                             "le disque de X est-il plein"],
    "py:shutil.which": ["où est la commande X", "trouve le programme X", "quel est le chemin de l'exécutable X",
                        "la commande X est-elle installée", "localise le binaire X", "où se trouve le programme X"],
    "py:shutil.unpack_archive": ["décompresse X dans Y", "extrais l'archive X vers Y", "dézippe X dans Y",
                                 "ouvre l'archive X dans le dossier Y", "déballe X sous Y",
                                 "extraire le contenu de l'archive X en Y"],
    "hors_liste": ["fais un pdf avec ces images", "crée un document pdf titré X", "quelle heure est-il",
                   "raconte-moi une histoire", "envoie un mail à X", "entraîne un modèle sur X",
                   "trace un graphique de X", "bonjour", "installe le paquet X", "redémarre le serveur"],
}

EVALUATION = {
    "py:shutil.copy": ["peux-tu copier X en Y", "il me faut un double du fichier X dans Y"],
    "py:shutil.copytree": ["peux-tu dupliquer le répertoire X vers Y", "copie intégralement le dossier X en Y"],
    "py:shutil.move": ["peux-tu déplacer X dans Y", "transfère le document X sur Y"],
    "py:shutil.rmtree": ["peux-tu effacer le dossier X", "supprime entièrement le répertoire X"],
    "py:os.remove": ["peux-tu supprimer le fichier X", "détruis ce fichier X"],
    "py:os.mkdir": ["peux-tu créer un dossier appelé X", "fabrique le répertoire X"],
    "py:os.listdir": ["peux-tu lister X", "affiche ce que contient le dossier X"],
    "py:shutil.disk_usage": ["combien d'espace libre sur le disque X", "vérifie la place disque de X"],
    "py:shutil.which": ["dis-moi où est installé le programme X", "cherche la commande X"],
    "py:shutil.unpack_archive": ["peux-tu décompresser l'archive X en Y", "extrais X dans le dossier Y"],
    "hors_liste": ["génère un pdf de mon rapport", "salut, comment vas-tu"],
}
