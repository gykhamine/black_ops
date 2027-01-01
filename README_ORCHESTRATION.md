# Les experts travaillent ensemble

    demande -> plan -> routeur -> expert -> essai dans le bac -> code rendu
                                    ^------- reprise si refus ou échec

| Pièce | Fichiers | Ce qu'elle fait |
|---|---|---|
| Vocabulaire et socle communs | `moteur/vocabulaire.py`, `entrainement/socle_commun.py`, `entrainement/socle_modele.py` | BPE de 4 096 jetons et préentraînement JAX (`socle.gy`) |
| Routeur | `moteur/routeur.py` (`classer`), `cles/experts.json` | Classe les experts par ressemblance avec leurs exemples |
| Plan | `orchestrateur/chantier.py` (`decouper`), `orchestrateur/chef.py` | Une tâche par action ; les voisines d'un même expert restent ensemble |
| Vérification | `orchestrateur/verification.py`, `collecte/essai_code.py` | Exécute dans `bwrap` ou `unshare`, contrôle l'état obtenu |

## À lancer chez vous

    python3 -m unittest -v tests.test_chantier
    python3 -m entrainement.socle_commun
    python3 -m entrainement.socle_modele --pas 200        # court essai, puis 2000
    python3 -m orchestrateur.chef "creer_pdf(titre='Essai', images=['a.png'], sortie='essai.pdf')"

Dans le service : `BLACKOPS_CHANTIER=1`. Sans cette variable, l'API se comporte comme avant.

## Ce qu'il faut savoir

- **Aucun expert ne génère encore de code librement.** Les trois experts sont `actions`
  (catalogue), `creer_pdf` (gabarit) et `lecture` (commandes en lecture seule).
- `actions` demande toujours un modèle de demande actif (`demande_actif.gy` ou `langage_actif.gy`).
  Sans lui, une demande en français est refusée.
- `socle.gy` et le vocabulaire ne sont lus par aucun expert pour l'instant : ils serviront de
  point de départ au premier générateur.
- « verifie » veut dire : le code s'exécute sur des fichiers factices et produit l'état prévu par le
  plan. Cela ne prouve pas que la demande a été bien comprise.
- « non_verifiable » (bac absent, commande shell, module absent du Python système) : le code est
  rendu et marqué comme tel. `--preuve` le refuse. Avec `BLACKOPS_CHANTIER=1`, l'API le rend.
- Le routeur n'apprend pas seul : ajoutez des exemples dans `cles/experts.json`.
- `donnees/chantiers.jsonl` note chaque essai ; rien ne le relit automatiquement.
