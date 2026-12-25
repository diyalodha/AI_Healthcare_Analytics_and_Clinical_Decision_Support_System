"""
Train and test the seven disease risk models, one file per disease.

Run from the project root (about 1 minute):
    .venv\\Scripts\\python.exe -m backend.ml.train_multi_disease_risk
or for one disease only:
    .venv\\Scripts\\python.exe -m backend.ml.train_multi_disease_risk stroke

Data: the CDC's original 2023 health survey (BRFSS), real answers from
433,323 US adults. No answers are invented, copied or rebalanced, and the
synthetic project database is not used. People who did not answer one of
the questions used here are left out, never filled in.

Each model estimates whether a person has, or was ever told by a health
professional that they have, the disease. It does not predict who will
develop a disease, and it is not for clinical use.

Inputs: age, sex, BMI, smoking, and the other six diseases. A patient
record in this project can supply all of them.

Together they are one version, multi_disease_risk_v1, which replaces the
older diabetes_risk_v1. An existing model is never overwritten.
"""

import argparse
import sys

from . import common  # first, because it limits the number of threads

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import (
    OneHotEncoder, SplineTransformer, StandardScaler,
)

from . import cdc_survey


NAME = "multi_disease_risk_v1"
# Survey question, answers that mean yes, answers that mean no. Any other
# answer (do not know, refused, not asked) is unknown. As in the CDC's own
# figures, a condition only during pregnancy and a borderline result count
# as no.
DISEASES = {
    "Hypertension": ("BPHIGH6", [1], [2, 3, 4]),
    "HeartDisease": ("_MICHD", [1], [2]),
    "Stroke": ("CVDSTRK3", [1], [2]),
    "Diabetes": ("DIABETE4", [1], [2, 3, 4]),
    "COPD": ("CHCCOPD3", [1], [2]),
    "Asthma": ("ASTHMA3", [1], [2]),
    "KidneyDisease": ("CHCKDNY2", [1], [2]),
}
# File names in models/trained/multi_disease_risk_v1/.
FILES = {
    "Hypertension": "hypertension", "HeartDisease": "heart_disease",
    "Stroke": "stroke", "Diabetes": "diabetes", "COPD": "copd",
    "Asthma": "asthma", "KidneyDisease": "kidney_disease",
}
PERSONAL = ["Age", "Sex", "BMI", "Smoking"]
# The risk curve bends at these BMI values and stays level outside them, so
# a few unlikely answers (BMI up to 99) cannot distort it.
BMI_POINTS = np.array([[18], [25], [30], [35], [45]])
# High: a higher estimated risk than 90% of the people in the training
# data. Medium: higher than 60%.
MEDIUM_SHARE, HIGH_SHARE = 0.60, 0.90


def load_data() -> tuple[pd.DataFrame, int]:
    """Return people with complete answers, and the number who took part."""
    raw = cdc_survey.read_columns(
        ["_AGEG5YR", "_SEX", "_BMI5", "_SMOKER3",
         *(question for question, _, _ in DISEASES.values())])
    data = pd.DataFrame({
        "Age": raw["_AGEG5YR"].where(raw["_AGEG5YR"] <= 13),
        "Sex": raw["_SEX"].map({1: 1, 2: 0}),
        "BMI": raw["_BMI5"] / 100,
        "Smoking": raw["_SMOKER3"].map(
            {1: "Current", 2: "Current", 3: "Former", 4: "Never"}),
    })
    for name, (question, yes, no) in DISEASES.items():
        data[name] = raw[question].map(
            {**dict.fromkeys(yes, 1), **dict.fromkeys(no, 0)})
    data = data.dropna().reset_index(drop=True)
    whole = ["Age", "Sex", *DISEASES]
    data[whole] = data[whole].astype("int8")
    return data, len(raw)


def inputs_for(disease: str) -> list[str]:
    """The disease itself must never be one of its own inputs."""
    return PERSONAL + [d for d in DISEASES if d != disease]


def logistic_regression(features: list[str]):
    """No class weights, so the probabilities keep the real rate."""
    others = [f for f in features if f not in ("Age", "BMI", "Smoking")]
    return make_pipeline(
        ColumnTransformer([
            # Risk does not rise in a straight line with age or BMI.
            ("groups", OneHotEncoder(sparse_output=False),
             ["Age", "Smoking"]),
            ("bmi", SplineTransformer(knots=BMI_POINTS), ["BMI"]),
            ("others", StandardScaler(), others),
        ]),
        LogisticRegression(max_iter=1000),
    )


def boosting_auc(x, y, train, validation) -> float:
    """The stronger but harder to explain model, for comparison only."""
    x = x.assign(Smoking=x["Smoking"].map(
        {"Never": 0, "Former": 1, "Current": 2}))
    model = common.gradient_boosting().fit(x.loc[train], y[train])
    return float(roc_auc_score(
        y[validation], model.predict_proba(x.loc[validation])[:, 1]))


def split(data: pd.DataFrame):
    """60% to train, 20% to choose the threshold, 20% for the final score.
    The same people are used for every disease."""
    train, rest = train_test_split(
        data.index, test_size=0.4, random_state=common.SEED)
    validation, test = train_test_split(
        rest, test_size=0.5, random_state=common.SEED)
    return train, validation, test


def model_name(disease: str) -> str:
    return f"{NAME}/{FILES[disease]}"


def load_models() -> tuple[dict, dict]:
    """Return the seven models and their details, one entry per disease."""
    loaded = {d: common.load(model_name(d)) for d in DISEASES}
    details = [part for _, part in loaded.values()]
    shared = {k: details[0][k] for k in (
        "trained_on", "seed", "packages", "target", "data", "input_range")}
    # Patients are prepared once for all models, so these must agree.
    for part in details:
        if any(part[k] != shared[k] for k in ("data", "input_range")):
            raise SystemExit("STOPPED: the disease models were not trained "
                             "on the same data.")
    shared["results"] = {d: part["results"]
                         for d, (_, part) in loaded.items()}
    shared["model_sha256"] = ", ".join(
        f"{FILES[d]} {part['model_sha256']}"
        for d, (_, part) in loaded.items())
    return {"name": NAME, "diseases": {
        d: bundle for d, (bundle, _) in loaded.items()}}, shared


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("disease", nargs="?", choices=FILES.values(),
                        help="train only this one (default: all seven)")
    only = parser.parse_args().disease
    diseases = [d for d in DISEASES if only in (None, FILES[d])]
    for disease in diseases:
        common.stop_if_saved(model_name(disease))
    print("Reading the survey...", flush=True)
    data, took_part = load_data()
    train, validation, test = split(data)
    print(f"{took_part:,} people took part, {len(data):,} with complete "
          f"answers: {len(train):,} train, {len(validation):,} validation, "
          f"{len(test):,} test\n")
    print(f"{'':15}{'has it':>7}{'AUC':>7}{'95% range':>16}{'boosting':>10}"
          f"{'recall':>8}{'precision':>11}{'Low':>8}{'Medium':>8}{'High':>7}")

    sex = data.loc[test, "Sex"].map({0: "Female", 1: "Male"})
    age = pd.cut(data.loc[test, "Age"], [0, 5, 9, 13],
                 labels=["18-44", "45-64", "65+"]).astype(str)
    results, bundles = {}, {}
    for disease in diseases:
        features = inputs_for(disease)
        x, y = data[features], data[disease].astype(int)
        model = logistic_regression(features).fit(x.loc[train], y[train])
        on_validation = model.predict_proba(x.loc[validation])[:, 1]
        threshold = common.choose_threshold(y[validation], on_validation)
        risk = model.predict_proba(x.loc[test])[:, 1]

        bundle = common.make_bundle(disease, model, x.loc[train], y[train])
        bundle["cutoffs"] = tuple(np.quantile(
            model.predict_proba(x.loc[train])[:, 1],
            [MEDIUM_SHARE, HIGH_SHARE]).tolist())
        bundles[disease] = bundle
        measured = common.measure(y[test], risk, threshold, test.to_numpy())
        results[disease] = {
            "features": features, "model_used": "logistic_regression",
            "validation_auc": {
                "logistic_regression": float(roc_auc_score(
                    y[validation], on_validation)),
                "gradient_boosting": boosting_auc(x, y, train, validation),
            },
            "threshold": threshold, "cutoffs": bundle["cutoffs"],
            "test": measured,
            "calibration": common.calibration(y[test], risk),
            "levels": common.by_level(y[test], risk, bundle),
            "groups": [row for labels in (sex, age) for row in
                       common.by_group(labels, y[test], risk, threshold)],
            "importance": common.overall_importance(bundle, x.loc[test]),
        }
        low, high = measured["auc_95_percent_range"]
        rates = [row["actual_rate"] for row in results[disease]["levels"]]
        boosted = results[disease]["validation_auc"]["gradient_boosting"]
        print(f"{disease:15}{measured['actual_rate']:7.1%}"
              f"{measured['auc']:7.3f}{f'{low:.3f} to {high:.3f}':>16}"
              f"{boosted:10.3f}{measured['recall']:8.1%}"
              f"{measured['precision']:11.1%}"
              f"{rates[0]:8.1%}{rates[1]:8.1%}{rates[2]:7.1%}", flush=True)

    print("\nLow, Medium and High show how many people at each level really "
          "have the disease.\n\nMost important inputs (SHAP)")
    for disease, result in results.items():
        top = list(result["importance"].items())[:4]
        print(f"  {disease:15}"
              + ", ".join(f"{name} {share:.0%}" for name, share in top))

    print()
    details = {
        "target": "Has, or was ever told of, the disease (self-reported)",
        "data": {
            "name": "CDC BRFSS 2023", "sha256": cdc_survey.DATA_SHA256,
            "url": "https://www.cdc.gov/brfss/annual_data/annual_2023.html",
            "file": cdc_survey.DATA_FILE.relative_to(
                common.PROJECT_ROOT).as_posix(),
            "rows": took_part, "rows_used": len(data), "train": len(train),
            "validation": len(validation), "test": len(test),
        },
        "input_range": {"BMI": [float(data["BMI"].min()),
                                float(data["BMI"].max())]},
    }
    for disease in diseases:
        common.save(model_name(disease), bundles[disease],
                    {**details, "results": results[disease]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
