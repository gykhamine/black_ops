# Suivre les erreurs d'exécution

    python3 -m entrainement.datasets_erreurs     # régénère socle/erreurs/
    python3 -m unittest -v tests.test_erreurs
    python3 blackops.py verifier

| Jeu | Ce que le modèle apprend |
|---|---|
| traceback | chaîne d'appels, exceptions enchaînées, ligne du projet à corriger |
| systeme | errno, code de retour, délai, commande en cause |
| ontologie | modules, fonctions, imports, appels, commandes exécutées |
| evolution | un travail pas à pas : effet (résolu, régression...) et origine (code, environnement) |

`eval/` contient le domaine « capteurs », absent de l'entraînement. Les scénarios sont construits (projets à
trois fichiers), mais les sorties d'erreur viennent d'exécutions réelles. Limites : variété faible
(les domaines ne changent que les noms), pas de refus SELinux/Polkit, pas d'ExceptionGroup ni de SyntaxError.
**Aucun modèle n'est encore entraîné sur ces jeux.**

## Entraînement

    python3 -m entrainement.erreurs_modeles

| Modèle | Référence (inédit) | Meilleur (inédit) | Domaine réservé |
|---|---|---|---|
| point : ligne à corriger | dernier cadre : 50 % | boosting : 90 % | 100 % |
| issue : exception prévue d'après le code | majorité : 20 % | 40 % (les trois) | 83 % |

« Inédit » : 60 exécutions de 10 formes de code absentes de l'entraînement (6 domaines par forme, soit
10 cas réellement différents). Le meilleur est choisi sur ce même essai : chiffre optimiste. La règle
`erreurs.suivre` donne les étiquettes et reste la référence à utiliser. Modèles non branchés à la chaîne.
Modèles : `donnees/modeles/erreurs_*.gy` ; mesures : `donnees/rapport_erreurs.json`.

## ESP32

    python3 -m entrainement.datasets_esp32

`socle/esp32/` : série, TCP, UDP (puce simulée), couche en faute (hôte, liaison, puce), et MicroPython
(syntaxe seulement, jamais exécuté). Non couverts : BLE, MQTT, HTTP, flashage, vraie carte.
Le tableau d’entraînement inclut les exemples ESP32.

## Binaires x86 et .so

    python3 -m entrainement.datasets_binaires [--tout]   # à relancer sur la machine cible
    python3 -m entrainement.binaires_modeles

`socle/binaires/` : assembleur <-> C et motif, commandes (imports -> actions possibles, bibliothèques),
bibliothèques (disponibilité, exports), fonctions désassemblées. objdump désassemble, il ne décompile pas.
Motifs inédits : forêt 59 % (hasard 12,5 %), 8 formes seulement, meilleur choisi sur cet essai.
Les actions d'une commande sont déduites de ses imports : possibles, pas prouvées.

## Administration : paquets RPM

    python3 -m entrainement.datasets_rpm [--verifier-fichiers]
    python3 -m entrainement.datasets_rpm --chercher /usr/bin/ls
    python3 -m unittest -v tests.test_rpm

À lancer sur la machine Fedora. Testé seulement avec un faux rpm. Index complet des fichiers dans
`donnees/rpm.sqlite3` ; exemples (20 fichiers au plus par paquet) dans `donnees/socle_rpm/`.
Aucun modèle d'administration n'est entraîné ; services, réseau, journaux restent dans `collecte/`.
