
# ── Example of a valid Python script (provided for guidance) ──────────────
# This script illustrates EXACTLY the expected 10-key structure, in order.
# The model must take inspiration from it for the form, replacing the content with
# a real analysis computed on the actual data received.
#
# KEY RULE: pourquoi / explication / analyse_predictive / conclusion /
# recommendations are NEVER fixed sentences written in advance.
# Each one MUST derive from a condition (if/else) evaluated on values
# actually computed (statistics, KPIs, thresholds). No improvised text.

def executer(dataframe):
    import pandas as pd
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cols_num = dataframe.select_dtypes(include="number").columns
    n = len(dataframe)

    # 1. Table statistics (column name -> value)
    table_statistiques = {}
    for col in cols_num:
        table_statistiques[f"{col}_moyenne"] = round(float(dataframe[col].mean()), 2)
        table_statistiques[f"{col}_total"] = round(float(dataframe[col].sum()), 2)
        table_statistiques[f"{col}_ecart_type"] = round(float(dataframe[col].std()) if pd.notna(dataframe[col].std()) else 0.0, 2)
    table_statistiques["nb_lignes"] = n
    table_statistiques["nb_colonnes"] = len(dataframe.columns)

    # 2. Decision KPIs — condition per column: completeness + variability
    kpi = {}
    colonnes_incompletes = []   # < 90% completeness
    colonnes_instables = []     # coefficient of variation > 0.5
    for col in cols_num:
        nb_na = int(dataframe[col].isna().sum())
        taux_completude = round(100 * (1 - nb_na / max(n, 1)), 1)
        kpi[f"{col}_taux_completude_pct"] = taux_completude
        if taux_completude < 90:
            colonnes_incompletes.append(col)
        moyenne = dataframe[col].mean()
        ecart = dataframe[col].std()
        if moyenne and not pd.isna(moyenne) and moyenne != 0 and ecart and not pd.isna(ecart):
            if abs(ecart / moyenne) > 0.5:
                colonnes_instables.append(col)
    kpi["nb_colonnes_incompletes"] = len(colonnes_incompletes)
    kpi["nb_colonnes_instables"] = len(colonnes_instables)

    # 3. Figures
    figures = []
    if len(cols_num) > 0:
        col = cols_num[0]
        figures.append({
            "type": "hist",
            "y": [float(v) for v in dataframe[col].dropna().tolist()],
            "bins": 20,
            "titre": f"Distribution of {col}",
        })

    # 4. Texts — EVERY sentence derives from a condition on the values
    #    computed above (kpi / table_statistiques), never fixed text.
    titre = f"Decision analysis — {n} record(s)"

    if colonnes_incompletes or colonnes_instables:
        pourquoi = (
            f"This analysis is relevant because {len(colonnes_incompletes)} column(s) below 90% "
            f"completeness and {len(colonnes_instables)} column(s) with high variability were detected: "
            "monitoring is needed before any decision."
        )
    else:
        pourquoi = (
            f"This analysis confirms the reliability of the dataset ({n} row(s), all numeric "
            "columns complete and stable) to support an immediate decision."
        )

    comment = (
        f"Computation of descriptive statistics and completeness rate on the {len(cols_num)} "
        "numeric column(s), then detection of the columns below the 90% completeness threshold "
        "and of those whose coefficient of variation exceeds 0.5."
    )

    if colonnes_incompletes:
        explication = (
            f"Over {table_statistiques['nb_lignes']} row(s) and {table_statistiques['nb_colonnes']} "
            f"column(s), the following columns are incomplete (< 90%): {', '.join(colonnes_incompletes)}."
        )
    else:
        explication = (
            f"Over {table_statistiques['nb_lignes']} row(s) and {table_statistiques['nb_colonnes']} "
            "column(s), no numeric column falls below the 90% completeness threshold."
        )

    if colonnes_instables:
        analyse_predictive = (
            f"The high variability observed on {', '.join(colonnes_instables)} indicates a risk of "
            "increasing dispersion if no action is taken over the coming periods."
        )
    else:
        analyse_predictive = (
            "The absence of any high-variability column (coefficient of variation ≤ 0.5) suggests a "
            "stable trend, with no warning signal over the coming periods."
        )

    if not colonnes_incompletes and not colonnes_instables:
        conclusion = "The computed indicators are all within the expected thresholds: no urgent corrective action."
    elif colonnes_incompletes and colonnes_instables:
        conclusion = "Completeness gaps AND high variability coexist: a priority review is recommended."
    else:
        conclusion = "One of the two thresholds (completeness or stability) is exceeded: a targeted check is recommended."

    recommandations = []
    if colonnes_incompletes:
        recommandations.append(f"Fill in the missing values on: {', '.join(colonnes_incompletes)}.")
    if colonnes_instables:
        recommandations.append(f"Investigate the abnormal dispersion on: {', '.join(colonnes_instables)}.")
    if not recommandations:
        recommandations.append("Maintain the current collection: no completeness or stability threshold is exceeded.")

    return {
        "titre": titre,
        "pourquoi": pourquoi,
        "comment": comment,
        "table_statistiques": table_statistiques,
        "figures": figures,
        "explication": explication,
        "analyse_predictive": analyse_predictive,
        "kpi": kpi,
        "conclusion": conclusion,
        "recommandations": recommandations,
    }
