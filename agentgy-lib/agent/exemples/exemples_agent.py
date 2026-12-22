"""Exemples officiels de l'agent (engine/inference.py), copiés tels quels."""
from engine.i18n import t, tf, tl

EXEMPLE_SCRIPT_PYTHON = tl("engine/inference.py:g:294:25")

EXEMPLE_SCRIPT_DOCUMENT = tl("engine/inference.py:g:428:27")

EXEMPLE_FORMULE_COLONNE = (
    "def formule(cible):\n"
    "    import pandas as pd\n"
    "    serie = pd.to_numeric(pd.Series(cible), errors='coerce').dropna()\n"
    "    if serie.empty:\n"
    "        return None\n"
    "    return float(serie.mean())\n"
)

EXEMPLE_FORMULE_TABLE = (
    "def formule(cible):\n"
    "    import pandas as pd\n"
    "    df = pd.DataFrame(cible)\n"
    "    colonnes_num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]\n"
    "    if not colonnes_num:\n"
    "        return None\n"
    "    return {c: float(pd.to_numeric(df[c], errors='coerce').sum()) for c in colonnes_num}\n"
)

EXEMPLE_GRAPHIQUE_BI_COLONNE = (
    tl("engine/inference.py:g:552:5")
)

EXEMPLE_GRAPHIQUE_BI_MULTIPLES = (
    "def dessiner(dataframe, colonnes):\n"
    "    import matplotlib\n"
    "    matplotlib.use(\"Agg\")\n"
    "    import matplotlib.pyplot as plt\n"
    "    import pandas as pd\n"
    "    if len(colonnes) < 2:\n"
    "        fig, ax = plt.subplots(figsize=(6, 4))\n"
    "        ax.text(0.5, 0.5, \"Choisir une colonne de catégories puis une colonne de valeurs\", ha=\"center\")\n"
    "        ax.axis(\"off\")\n"
    "        return fig\n"
    "    cat_col, val_col = colonnes[0], colonnes[1]\n"
    "    df = dataframe[[cat_col, val_col]].copy()\n"
    "    df[val_col] = pd.to_numeric(df[val_col], errors=\"coerce\")\n"
    "    df = df.dropna()\n"
    "    fig, ax = plt.subplots(figsize=(6, 4))\n"
    "    ax.bar(df[cat_col].astype(str), df[val_col], color=\"#4C72B0\")\n"
    "    ax.set_xlabel(cat_col); ax.set_ylabel(val_col)\n"
    "    ax.tick_params(axis=\"x\", rotation=45)\n"
    "    fig.tight_layout()\n"
    "    return fig\n"
)

EXEMPLE_COUCHE_ONTOLOGIE = (
    tl("engine/inference.py:g:585:5")
)

EXEMPLE_MODELE_IA = """import numpy
from sklearn.linear_model import LogisticRegression, Ridge

NOM = "sklearn_lineaire"


def _ajuster(Z, y, classification, C):
    # Entraine l'estimateur scikit-learn et en extrait ce qui permettra de le reconstruire : ses attributs appris.
    if classification:
        m = LogisticRegression(C=C, max_iter=500).fit(Z, y.astype(int))
        return {"coef": m.coef_, "intercept": m.intercept_, "classes": m.classes_.astype(float)}
    m = Ridge(alpha=1.0 / C).fit(Z, y)
    return {"coef": numpy.atleast_2d(m.coef_), "intercept": numpy.atleast_1d(m.intercept_).astype(float)}


def _construire(weights, config):
    # Reconstruit l'estimateur ENTRAINE a partir des seuls poids et de la config (rien d'autre n'est relu a l'inference).
    if config["classification"]:
        m = LogisticRegression(C=config["C"])
        m.classes_ = weights["classes"].astype(int)
        m.coef_, m.intercept_ = weights["coef"], weights["intercept"]
    else:
        m = Ridge(alpha=1.0 / config["C"])
        m.coef_, m.intercept_ = weights["coef"].reshape(-1), float(weights["intercept"][0])
    return m


def predire(weights, config, X):
    X = numpy.asarray(X, dtype=float).reshape(len(X), -1)
    sortie = _construire(weights, config).predict((X - weights["mu"]) / weights["sd"])
    return sortie.astype(int) if config["classification"] else sortie


def entrainer(X, y, C=1.0, seed=42, on_epoch=None):
    # X : lignes x colonnes numeriques ; y : une valeur par ligne (indice de classe ou nombre, selon la cible choisie).
    X = numpy.asarray(X, dtype=float).reshape(len(X), -1)
    y = numpy.asarray(y).reshape(-1)
    classification = bool(numpy.all(y == numpy.round(y)))
    C = float(max(C, 1e-9))
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    Z = (X - mu) / sd
    # 20 % des lignes sont mises de cote pour mesurer la qualite du modele.
    ordre = numpy.random.default_rng(seed).permutation(len(Z))
    n_test = max(1, len(Z) // 5)
    test, appr = ordre[:n_test], ordre[n_test:]
    config = {"C": C, "classification": classification, "n_features": int(Z.shape[1])}
    # La qualite est mesuree avec predire() : exactement le chemin qu'empruntera l'inference sur le modele enregistre.
    poids = {**_ajuster(Z[appr], y[appr], classification, C), "mu": mu, "sd": sd}
    pred = predire(poids, config, X[test])
    if classification:
        score = float(numpy.mean(pred == y[test]))
        perte = 1.0 - score
    else:
        perte = float(numpy.mean((pred - y[test]) ** 2))
        score = max(0.0, 1.0 - perte / (float(numpy.var(y[test])) + 1e-9))
    if on_epoch:
        on_epoch(0, {"loss": perte, "accuracy": score})
    # Le modele final est ajuste sur toutes les lignes.
    poids = {**_ajuster(Z, y, classification, C), "mu": mu, "sd": sd}
    return {"weights": poids, "config": config, "accuracy": score * 100.0}   # pourcentage (0-100) : le Trainer le ramene a une fraction
"""

EXEMPLE_MODELE_IA_FLAX = """import numpy
import jax
import jax.numpy as jnp
import optax
import flax.linen as nn

NOM = "flax_perceptron"


def _reseau(config):
    # Meme architecture a l'entrainement et a l'inference : la config la decrit (pas de class dans le bac a sable).
    couches = []
    for h in config["hidden_sizes"]:
        couches += [nn.Dense(int(h)), nn.relu]
    couches.append(nn.Dense(int(config["n_out"])))
    return nn.Sequential(couches)


def _squelette(config):
    # Structure (arbre) des parametres du reseau, avec des valeurs sans importance : seules les cles comptent.
    modele = _reseau(config)
    return modele, modele.init(jax.random.PRNGKey(0), jnp.zeros((1, int(config["n_features"])), dtype=jnp.float32))


def _en_poids(params):
    # Parametres Flax -> poids numpy a plat (p0, p1, ...), stockables dans le .gy.
    feuilles = jax.tree_util.tree_flatten(params)[0]
    return {"p" + str(i): numpy.asarray(f, dtype=float) for i, f in enumerate(feuilles)}


def _en_params(weights, config):
    # Poids numpy -> parametres Flax : meme arbre que a l'entrainement, rempli avec les poids appris.
    modele, squelette = _squelette(config)
    feuilles, arbre = jax.tree_util.tree_flatten(squelette)
    neufs = [jnp.asarray(weights["p" + str(i)], dtype=jnp.float32) for i in range(len(feuilles))]
    return modele, jax.tree_util.tree_unflatten(arbre, neufs)


def _qualite(pred, y, classification):
    # Fraction de 0 a 1 : exactitude (classes) ou part de variance expliquee (valeurs continues).
    if classification:
        return float(numpy.mean(pred == y))
    return max(0.0, 1.0 - float(numpy.mean((pred - y) ** 2)) / (float(numpy.var(y)) + 1e-9))


def predire(weights, config, X):
    X = numpy.asarray(X, dtype=float).reshape(len(X), -1)
    modele, params = _en_params(weights, config)
    Z = jnp.asarray((X - weights["mu"]) / weights["sd"], dtype=jnp.float32)
    sortie = numpy.asarray(modele.apply(params, Z), dtype=float)
    if config["classification"]:
        return sortie.argmax(axis=1).astype(int)
    return sortie[:, 0] * float(weights["ys"][0]) + float(weights["ym"][0])


def entrainer(X, y, lr=0.01, epochs=200, hidden=16, seed=42, on_epoch=None):
    # X : lignes x colonnes numeriques ; y : une valeur par ligne (indice de classe ou nombre, selon la cible choisie).
    X = numpy.asarray(X, dtype=float).reshape(len(X), -1)
    y = numpy.asarray(y, dtype=float).reshape(-1)
    classification = bool(numpy.all(y == numpy.round(y)))
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    ym, ys = (0.0, 1.0) if classification else (float(y.mean()), float(y.std()) + 1e-9)
    cible = y.astype(int) if classification else (y - ym) / ys
    # 20 % des lignes sont mises de cote pour mesurer la qualite du modele.
    ordre = numpy.random.default_rng(seed).permutation(len(X))
    n_test = max(1, len(X) // 5)
    test, appr = ordre[:n_test], ordre[n_test:]
    config = {"hidden_sizes": [int(hidden)], "n_out": int(y.max()) + 1 if classification else 1,
              "n_features": int(X.shape[1]), "classification": classification}
    base = {"mu": mu, "sd": sd, "ym": numpy.array([ym]), "ys": numpy.array([ys])}
    modele, params = _squelette(config)
    Za = jnp.asarray((X[appr] - mu) / sd, dtype=jnp.float32)
    ca = jnp.asarray(cible[appr])

    def perte(p):
        sortie = modele.apply(p, Za)
        if classification:
            return optax.softmax_cross_entropy_with_integer_labels(sortie, ca).mean()
        return ((sortie[:, 0] - ca) ** 2).mean()

    pas = jax.jit(jax.value_and_grad(perte))
    optimiseur = optax.adam(float(lr))
    etat = optimiseur.init(params)
    for epoch in range(int(epochs)):
        valeur, grads = pas(params)
        maj, etat = optimiseur.update(grads, etat, params)
        params = optax.apply_updates(params, maj)
        # La qualite est mesuree avec predire() : exactement le chemin qu'empruntera l'inference sur le modele enregistre.
        if on_epoch and on_epoch(epoch, {"loss": float(valeur), "accuracy": _qualite(predire({**base, **_en_poids(params)}, config, X[test]), y[test], classification)}):
            break
    poids = {**base, **_en_poids(params)}
    score = _qualite(predire(poids, config, X[test]), y[test], classification)
    return {"weights": poids, "config": config, "accuracy": score * 100.0}   # pourcentage (0-100) : le Trainer le ramene a une fraction
"""

EXEMPLE_TACHE = tl("engine/inference.py:g:736:17")
